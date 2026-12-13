from __future__ import annotations

from pathlib import Path
from typing import Any

from app.config import DEFAULT_DB_PATH
from app.db.connection import db_transaction, get_connection, utc_now_iso
from app.services.audit_service import record_audit_event


def list_fulfilments(
    *,
    distributor_id: str | None = None,
    status: str | None = None,
    dealer_code: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        where = ["1=1"]
        params: list[Any] = []
        if distributor_id:
            where.append("f.distributor_id = ?")
            params.append(distributor_id)
        if status:
            where.append("f.status = ?")
            params.append(status.upper())
        if dealer_code:
            where.append("o.dealer_code = ?")
            params.append(dealer_code)

        rows = conn.execute(
            f"""
            SELECT f.*, o.order_ref, o.dealer_code, o.dealer_name, o.status AS order_status,
                   w.name AS warehouse_name
            FROM fulfilments f
            JOIN orders o ON o.order_id = f.order_id
            JOIN warehouses w ON w.warehouse_code = f.warehouse_code
            WHERE {' AND '.join(where)}
            ORDER BY f.created_at DESC
            """,
            params,
        ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            fi = conn.execute(
                """
                SELECT fi.*, p.name AS product_name
                FROM fulfilment_items fi
                JOIN products p ON p.sku = fi.sku
                WHERE fi.fulfilment_id = ?
                """,
                (r["fulfilment_id"],),
            ).fetchall()
            item["items"] = [dict(x) for x in fi]
            out.append(item)
        return out
    finally:
        conn.close()


def advance_fulfilment(
    *,
    fulfilment_id: str,
    distributor_id: str,
    action: str,
    vehicle_ref: str | None,
    notes: str,
    actor_user_id: str,
    actor_role: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM fulfilments WHERE fulfilment_id = ? AND distributor_id = ?",
            (fulfilment_id, distributor_id),
        ).fetchone()
        if not row:
            raise ValueError(f"Fulfilment '{fulfilment_id}' not found for distributor '{distributor_id}'.")

        order = conn.execute("SELECT * FROM orders WHERE order_id = ?", (row["order_id"],)).fetchone()
        cur_status = row["status"]

        if action == "PREPARE_DISPATCH":
            if cur_status not in {"PENDING", "BACKORDERED"}:
                raise ValueError(f"Cannot prepare dispatch from status '{cur_status}'.")
            new_status = "DISPATCH_PREPARED"
        elif action == "MARK_IN_TRANSIT":
            if cur_status not in {"PENDING", "DISPATCH_PREPARED", "BACKORDERED"}:
                raise ValueError(f"Cannot mark in-transit from status '{cur_status}'.")
            new_status = "IN_TRANSIT"
        elif action == "CONFIRM_DELIVERY":
            if cur_status not in {"DISPATCH_PREPARED", "IN_TRANSIT", "PENDING"}:
                raise ValueError(f"Cannot confirm delivery from status '{cur_status}'.")
            fi_rows = conn.execute(
                "SELECT * FROM fulfilment_items WHERE fulfilment_id = ?",
                (fulfilment_id,),
            ).fetchall()
            has_backorder = any(float(x["backordered_qty"]) > 0 for x in fi_rows)
            new_status = "PARTIALLY_DELIVERED" if has_backorder else "DELIVERED"
            new_order_status = "PARTIALLY_FULFILLED" if has_backorder else "FULFILLED"

            # Convert reserved inventory into dispatched stock
            for fi in fi_rows:
                disp = float(fi["dispatched_qty"])
                if disp > 0:
                    conn.execute(
                        """
                        UPDATE inventory
                        SET reserved_qty = MAX(0, reserved_qty - ?), updated_at = ?
                        WHERE distributor_id = ? AND warehouse_code = ? AND sku = ?
                        """,
                        (disp, now, distributor_id, row["warehouse_code"], fi["sku"]),
                    )
            if order and order["status"] != new_order_status:
                conn.execute(
                    "UPDATE orders SET status = ?, updated_at = ? WHERE order_id = ?",
                    (new_order_status, now, order["order_id"]),
                )
                conn.execute(
                    "INSERT INTO order_status_history (order_id, from_status, to_status, changed_by, reason, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (order["order_id"], order["status"], new_order_status, actor_user_id, notes or "Fulfilment delivery confirmed", now),
                )
        elif action == "CANCEL":
            if cur_status in {"DELIVERED", "CANCELLED"}:
                raise ValueError(f"Cannot cancel fulfilment in status '{cur_status}'.")
            new_status = "CANCELLED"
        else:
            raise ValueError(f"Unsupported fulfilment action '{action}'.")

        conn.execute(
            """
            UPDATE fulfilments
            SET status = ?, vehicle_ref = COALESCE(?, vehicle_ref), notes = ?, updated_at = ?
            WHERE fulfilment_id = ?
            """,
            (new_status, vehicle_ref, notes or row["notes"], now, fulfilment_id),
        )
        record_audit_event(
            conn,
            action=f"FULFILMENT_{action}",
            entity_type="FULFILMENT",
            entity_id=fulfilment_id,
            status=new_status,
            distributor_id=distributor_id,
            order_id=row["order_id"],
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            details={"from_status": cur_status, "to_status": new_status, "vehicle_ref": vehicle_ref, "notes": notes},
            provenance="USER_ENTERED",
        )
    return list_fulfilments(distributor_id=distributor_id, db_path=db_path)[0]
