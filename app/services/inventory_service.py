from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from app.config import DEFAULT_DB_PATH
from app.db.connection import db_transaction, get_connection, new_id, utc_now_iso
from app.services.audit_service import record_audit_event


def list_warehouses(
    *,
    distributor_id: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        if distributor_id:
            rows = conn.execute(
                "SELECT * FROM warehouses WHERE distributor_id = ? AND is_active = 1 ORDER BY warehouse_code",
                (distributor_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM warehouses WHERE is_active = 1 ORDER BY warehouse_code").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_inventory(
    *,
    distributor_id: str | None = None,
    warehouse_code: str | None = None,
    low_stock_only: bool = False,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        where = ["1=1"]
        params: list[Any] = []
        if distributor_id:
            where.append("i.distributor_id = ?")
            params.append(distributor_id)
        if warehouse_code:
            where.append("i.warehouse_code = ?")
            params.append(warehouse_code)

        rows = conn.execute(
            f"""
            SELECT i.*, p.name AS product_name, p.category, p.brand,
                   w.name AS warehouse_name, w.state_code
            FROM inventory i
            JOIN products p ON p.sku = i.sku
            JOIN warehouses w ON w.warehouse_code = i.warehouse_code
            WHERE {' AND '.join(where)}
            ORDER BY p.category, i.sku, i.warehouse_code
            """,
            params,
        ).fetchall()
        out = []
        for r in rows:
            avail = float(r["available_qty"])
            threshold = float(r["reorder_threshold"])
            is_low = avail <= threshold
            if low_stock_only and not is_low:
                continue
            item = dict(r)
            item["available_qty"] = avail
            item["reserved_qty"] = float(r["reserved_qty"])
            item["damaged_qty"] = float(r["damaged_qty"])
            item["reorder_threshold"] = threshold
            item["on_hand_qty"] = round(avail + float(r["reserved_qty"]), 2)
            item["low_stock"] = is_low
            item["is_synthetic"] = bool(r["is_synthetic"])
            out.append(item)
        return out
    finally:
        conn.close()


def list_inventory_movements(
    *,
    distributor_id: str | None = None,
    sku: str | None = None,
    limit: int = 100,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        where = ["1=1"]
        params: list[Any] = []
        if distributor_id:
            where.append("distributor_id = ?")
            params.append(distributor_id)
        if sku:
            where.append("sku = ?")
            params.append(sku.upper())
        rows = conn.execute(
            f"SELECT * FROM inventory_movements WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?",
            [*params, limit],
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def check_stock_for_distributor(
    *,
    distributor_id: str,
    sku: str,
    requested_qty: float,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Read-only availability check supporting full, partial, or zero availability."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT i.*, w.name AS warehouse_name, p.name AS product_name
            FROM inventory i
            JOIN warehouses w ON w.warehouse_code = i.warehouse_code
            JOIN products p ON p.sku = i.sku
            WHERE i.distributor_id = ? AND i.sku = ?
            ORDER BY i.available_qty DESC
            """,
            (distributor_id, sku.upper()),
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return {
            "status": "OUT_OF_STOCK",
            "sku": sku.upper(),
            "requested_qty": requested_qty,
            "available_qty": 0.0,
            "reserved_qty": 0.0,
            "allocatable_qty": 0.0,
            "shortage_qty": requested_qty,
            "warehouse_code": None,
            "message": f"No warehouse stock found for {sku.upper()} in distributor {distributor_id}.",
        }

    total_avail = round(sum(float(r["available_qty"]) for r in rows), 2)
    total_reserved = round(sum(float(r["reserved_qty"]) for r in rows), 2)
    primary = rows[0]

    if total_avail >= requested_qty:
        return {
            "status": "IN_STOCK",
            "sku": sku.upper(),
            "product_name": primary["product_name"],
            "requested_qty": requested_qty,
            "available_qty": total_avail,
            "reserved_qty": total_reserved,
            "allocatable_qty": requested_qty,
            "shortage_qty": 0.0,
            "warehouse_code": primary["warehouse_code"],
            "warehouse_name": primary["warehouse_name"],
            "unit": primary["unit"],
            "message": f"{total_avail:g} {primary['unit']} available at {primary['warehouse_name']}.",
        }
    if total_avail > 0:
        shortage = round(requested_qty - total_avail, 2)
        return {
            "status": "PARTIAL_STOCK",
            "sku": sku.upper(),
            "product_name": primary["product_name"],
            "requested_qty": requested_qty,
            "available_qty": total_avail,
            "reserved_qty": total_reserved,
            "allocatable_qty": total_avail,
            "shortage_qty": shortage,
            "warehouse_code": primary["warehouse_code"],
            "warehouse_name": primary["warehouse_name"],
            "unit": primary["unit"],
            "message": (
                f"Partial stock for {primary['product_name']} ({sku.upper()}): requested {requested_qty:g} {primary['unit']}, "
                f"only {total_avail:g} {primary['unit']} available ({shortage:g} short)."
            ),
        }
    return {
        "status": "OUT_OF_STOCK",
        "sku": sku.upper(),
        "product_name": primary["product_name"],
        "requested_qty": requested_qty,
        "available_qty": 0.0,
        "reserved_qty": total_reserved,
        "allocatable_qty": 0.0,
        "shortage_qty": requested_qty,
        "warehouse_code": primary["warehouse_code"],
        "warehouse_name": primary["warehouse_name"],
        "unit": primary["unit"],
        "message": f"{primary['product_name']} ({sku.upper()}) is out of stock (0 {primary['unit']} available).",
    }


def reserve_stock_in_tx(
    conn: sqlite3.Connection,
    *,
    distributor_id: str,
    sku: str,
    qty: float,
    order_id: str,
    actor_user_id: str,
) -> str:
    """Atomically reserve available stock inside an open BEGIN IMMEDIATE transaction."""
    if qty <= 0:
        raise ValueError("Reservation quantity must be positive.")
    rows = conn.execute(
        """
        SELECT * FROM inventory
        WHERE distributor_id = ? AND sku = ? AND available_qty > 0
        ORDER BY available_qty DESC
        """,
        (distributor_id, sku.upper()),
    ).fetchall()
    total_avail = sum(float(r["available_qty"]) for r in rows)
    if total_avail < qty:
        raise ValueError(
            f"Insufficient available stock for {sku.upper()}: requested {qty:g}, available {total_avail:g}."
        )

    remaining = qty
    now = utc_now_iso()
    primary_wh = rows[0]["warehouse_code"]
    for row in rows:
        if remaining <= 0:
            break
        row_avail = float(row["available_qty"])
        take = min(row_avail, remaining)
        conn.execute(
            """
            UPDATE inventory
            SET available_qty = available_qty - ?, reserved_qty = reserved_qty + ?, updated_at = ?
            WHERE id = ? AND available_qty >= ?
            """,
            (take, take, now, row["id"], take),
        )
        conn.execute(
            """
            INSERT INTO inventory_movements (
                movement_id, inventory_id, sku, warehouse_code, distributor_id,
                movement_type, quantity_delta, reference_type, reference_id, actor_user_id, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, 'RESERVE', ?, 'ORDER', ?, ?, ?, ?)
            """,
            (new_id("MOV"), row["id"], sku.upper(), row["warehouse_code"], distributor_id, -take, order_id, actor_user_id, f"Reserved {take:g} for {order_id}", now),
        )
        remaining = round(remaining - take, 4)

    return primary_wh


def release_stock_in_tx(
    conn: sqlite3.Connection,
    *,
    distributor_id: str,
    sku: str,
    qty: float,
    order_id: str,
    actor_user_id: str,
    reason: str = "Order cancelled/rejected",
) -> None:
    if qty <= 0:
        return
    rows = conn.execute(
        """
        SELECT * FROM inventory
        WHERE distributor_id = ? AND sku = ? AND reserved_qty > 0
        ORDER BY reserved_qty DESC
        """,
        (distributor_id, sku.upper()),
    ).fetchall()
    remaining = qty
    now = utc_now_iso()
    for row in rows:
        if remaining <= 0:
            break
        take = min(float(row["reserved_qty"]), remaining)
        conn.execute(
            """
            UPDATE inventory
            SET available_qty = available_qty + ?, reserved_qty = reserved_qty - ?, updated_at = ?
            WHERE id = ? AND reserved_qty >= ?
            """,
            (take, take, now, row["id"], take),
        )
        conn.execute(
            """
            INSERT INTO inventory_movements (
                movement_id, inventory_id, sku, warehouse_code, distributor_id,
                movement_type, quantity_delta, reference_type, reference_id, actor_user_id, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, 'RELEASE', ?, 'ORDER', ?, ?, ?, ?)
            """,
            (new_id("MOV"), row["id"], sku.upper(), row["warehouse_code"], distributor_id, take, order_id, actor_user_id, reason, now),
        )
        remaining = round(remaining - take, 4)


def record_inventory_movement(
    *,
    distributor_id: str,
    sku: str,
    warehouse_code: str,
    movement_type: str,
    quantity: float,
    batch_no: str,
    notes: str,
    actor_user_id: str,
    actor_role: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        wh = conn.execute(
            "SELECT * FROM warehouses WHERE warehouse_code = ? AND distributor_id = ?",
            (warehouse_code, distributor_id),
        ).fetchone()
        if not wh:
            raise ValueError(f"Warehouse '{warehouse_code}' not found for distributor '{distributor_id}'.")
        prod = conn.execute("SELECT * FROM products WHERE sku = ?", (sku.upper(),)).fetchone()
        if not prod:
            raise ValueError(f"SKU '{sku}' not found.")

        inv = conn.execute(
            "SELECT * FROM inventory WHERE sku = ? AND warehouse_code = ? AND batch_no = ?",
            (sku.upper(), warehouse_code, batch_no),
        ).fetchone()
        if not inv:
            if movement_type != "GOODS_RECEIVED":
                raise ValueError(f"No inventory batch '{batch_no}' found for {sku} at {warehouse_code}.")
            cur = conn.execute(
                """
                INSERT INTO inventory (sku, warehouse_code, distributor_id, batch_no, available_qty, reserved_qty, damaged_qty, reorder_threshold, unit, updated_at, provenance, is_synthetic)
                VALUES (?, ?, ?, ?, 0.0, 0.0, 0.0, 25.0, ?, ?, 'USER_ENTERED', 0)
                """,
                (sku.upper(), warehouse_code, distributor_id, batch_no, prod["unit"], now),
            )
            inv = conn.execute("SELECT * FROM inventory WHERE id = ?", (cur.lastrowid,)).fetchone()

        delta = quantity
        if movement_type == "GOODS_RECEIVED":
            conn.execute(
                "UPDATE inventory SET available_qty = available_qty + ?, updated_at = ? WHERE id = ?",
                (quantity, now, inv["id"]),
            )
        elif movement_type == "DAMAGED":
            if float(inv["available_qty"]) < quantity:
                raise ValueError(f"Cannot mark {quantity} damaged; only {inv['available_qty']} available.")
            conn.execute(
                "UPDATE inventory SET available_qty = available_qty - ?, damaged_qty = damaged_qty + ?, updated_at = ? WHERE id = ?",
                (quantity, quantity, now, inv["id"]),
            )
            delta = -quantity
        elif movement_type == "ADJUSTMENT":
            conn.execute(
                "UPDATE inventory SET available_qty = available_qty + ?, updated_at = ? WHERE id = ?",
                (quantity, now, inv["id"]),
            )

        mov_id = new_id("MOV")
        conn.execute(
            """
            INSERT INTO inventory_movements (
                movement_id, inventory_id, sku, warehouse_code, distributor_id,
                movement_type, quantity_delta, reference_type, reference_id, actor_user_id, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'MANUAL', ?, ?, ?, ?)
            """,
            (mov_id, inv["id"], sku.upper(), warehouse_code, distributor_id, movement_type, delta, mov_id, actor_user_id, notes, now),
        )
        record_audit_event(
            conn,
            action=f"INVENTORY_{movement_type}",
            entity_type="INVENTORY",
            entity_id=f"{warehouse_code}:{sku.upper()}",
            status="SUCCESS",
            distributor_id=distributor_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            details={"sku": sku.upper(), "warehouse_code": warehouse_code, "quantity": quantity, "batch_no": batch_no, "notes": notes},
            provenance="USER_ENTERED",
        )
        updated = conn.execute("SELECT * FROM inventory WHERE id = ?", (inv["id"],)).fetchone()
        return dict(updated)
