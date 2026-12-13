from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

from app.config import DEFAULT_DB_PATH
from app.db.connection import db_transaction, get_connection, new_id, utc_now_iso
from app.services.audit_service import record_audit_event


def _format_dealer(row: Any) -> dict[str, Any]:
    limit = Decimal(str(row["credit_limit_inr"]))
    used = Decimal(str(row["credit_used_inr"]))
    return {
        "dealer_code": row["dealer_code"],
        "distributor_id": row["distributor_id"],
        "business_name": row["business_name"],
        "owner_name": row["owner_name"],
        "phone": row["phone"],
        "email": row["email"],
        "district": row["district"],
        "state": row["state"],
        "state_code": row["state_code"],
        "preferred_language": row["preferred_language"],
        "delivery_hub": row["delivery_hub"],
        "tier": row["tier"],
        "payment_terms": row["payment_terms"],
        "credit_limit_inr": str(limit.quantize(Decimal("0.01"))),
        "credit_used_inr": str(used.quantize(Decimal("0.01"))),
        "available_credit_inr": str((limit - used).quantize(Decimal("0.01"))),
        "gstin": row["gstin"],
        "status": row["status"],
        "provenance": row["provenance"],
        "is_synthetic": bool(row["is_synthetic"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_dealers(
    *,
    distributor_id: str | None = None,
    state_code: str | None = None,
    status: str | None = None,
    search: str | None = None,
    dealer_code_only: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        where = ["deleted_at IS NULL"]
        params: list[Any] = []
        if distributor_id:
            where.append("distributor_id = ?")
            params.append(distributor_id)
        if dealer_code_only:
            where.append("dealer_code = ?")
            params.append(dealer_code_only)
        if state_code:
            where.append("state_code = ?")
            params.append(state_code.upper())
        if status:
            where.append("status = ?")
            params.append(status.upper())
        if search:
            like = f"%{search.strip().lower()}%"
            where.append("(LOWER(dealer_code) LIKE ? OR LOWER(business_name) LIKE ? OR LOWER(owner_name) LIKE ? OR LOWER(district) LIKE ?)")
            params.extend([like, like, like, like])
        rows = conn.execute(
            f"SELECT * FROM dealers WHERE {' AND '.join(where)} ORDER BY dealer_code",
            params,
        ).fetchall()
        return [_format_dealer(r) for r in rows]
    finally:
        conn.close()


def identify_dealer(
    query: str,
    *,
    distributor_id: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    cleaned = (query or "").strip()
    if not cleaned:
        return {
            "status": "NEEDS_CLARIFICATION",
            "message": "Please provide a dealer code, business name, owner name, phone, or district.",
            "candidates": [],
        }

    q_lower = cleaned.lower()
    conn = get_connection(db_path)
    try:
        if distributor_id:
            rows = conn.execute(
                "SELECT * FROM dealers WHERE deleted_at IS NULL AND distributor_id = ? ORDER BY dealer_code",
                (distributor_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM dealers WHERE deleted_at IS NULL ORDER BY dealer_code"
            ).fetchall()
    finally:
        conn.close()

    exact_matches = []
    partial_matches = []
    for r in rows:
        code = r["dealer_code"].lower()
        bname = r["business_name"].lower()
        oname = r["owner_name"].lower()
        phone = r["phone"].lower()
        district = r["district"].lower()

        if q_lower == code or q_lower == bname or q_lower == phone:
            exact_matches.append(_format_dealer(r))
        elif (
            q_lower in code
            or q_lower in bname
            or q_lower in oname
            or q_lower in district
            or q_lower in phone
            or any(tok in bname or tok in oname or tok in district for tok in q_lower.split() if len(tok) >= 3)
        ):
            partial_matches.append(_format_dealer(r))

    matches = exact_matches if exact_matches else partial_matches
    if not matches:
        return {
            "status": "NOT_FOUND",
            "message": f"No registered dealer matched '{cleaned}'.",
            "candidates": [],
        }
    if len(matches) > 1:
        return {
            "status": "AMBIGUOUS",
            "message": f"Multiple dealers matched '{cleaned}'. Please clarify the exact dealer code.",
            "candidates": matches,
        }

    dealer = matches[0]
    if dealer["status"] == "INACTIVE":
        return {
            "status": "DEALER_INACTIVE",
            "message": f"Dealer {dealer['business_name']} ({dealer['dealer_code']}) is INACTIVE and cannot place orders.",
            "dealer": dealer,
        }
    if dealer["status"] == "HOLD":
        return {
            "status": "DEALER_ON_HOLD",
            "message": f"Dealer {dealer['business_name']} ({dealer['dealer_code']}) is on credit/compliance HOLD.",
            "dealer": dealer,
        }
    return {
        "status": "VALID",
        "message": f"Verified active dealer {dealer['business_name']} ({dealer['dealer_code']}).",
        "dealer": dealer,
    }


def create_dealer(
    *,
    distributor_id: str,
    data: dict[str, Any],
    actor_user_id: str,
    actor_role: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    now = utc_now_iso()
    code = (data.get("dealer_code") or new_id("DLR", 6)).upper()
    with db_transaction(db_path) as conn:
        state_row = conn.execute(
            "SELECT name FROM states WHERE code = ?", (data["state_code"].upper(),)
        ).fetchone()
        if not state_row:
            raise ValueError(f"Unsupported state '{data['state_code']}'.")
        exists = conn.execute("SELECT 1 FROM dealers WHERE dealer_code = ?", (code,)).fetchone()
        if exists:
            raise ValueError(f"Dealer code '{code}' already exists.")

        limit_str = str(Decimal(str(data["credit_limit_inr"])).quantize(Decimal("0.01")))
        conn.execute(
            """
            INSERT INTO dealers (
                dealer_code, distributor_id, business_name, owner_name, phone, email,
                district, state, state_code, preferred_language, delivery_hub,
                tier, payment_terms, credit_limit_inr, credit_used_inr, gstin, status,
                provenance, is_synthetic, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '0.00', ?, ?, 'USER_ENTERED', 0, ?, ?)
            """,
            (
                code,
                distributor_id,
                data["business_name"].strip(),
                data["owner_name"].strip(),
                data["phone"].strip(),
                data.get("email", "").strip(),
                data["district"].strip(),
                state_row["name"],
                data["state_code"].upper(),
                data.get("preferred_language", "en-IN"),
                data["delivery_hub"].strip(),
                data.get("tier", "Standard"),
                data.get("payment_terms", "NET_30"),
                limit_str,
                data["gstin"].strip().upper(),
                data.get("status", "ACTIVE"),
                now,
                now,
            ),
        )
        record_audit_event(
            conn,
            action="CREATE_DEALER",
            entity_type="DEALER",
            entity_id=code,
            status="CREATED",
            distributor_id=distributor_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            details={"business_name": data["business_name"], "state_code": data["state_code"]},
            provenance="USER_ENTERED",
        )
        row = conn.execute("SELECT * FROM dealers WHERE dealer_code = ?", (code,)).fetchone()
        return _format_dealer(row)


def update_dealer(
    *,
    dealer_code: str,
    distributor_id: str,
    updates: dict[str, Any],
    actor_user_id: str,
    actor_role: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    with db_transaction(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM dealers WHERE dealer_code = ? AND distributor_id = ? AND deleted_at IS NULL",
            (dealer_code.upper(), distributor_id),
        ).fetchone()
        if not row:
            raise ValueError(f"Dealer '{dealer_code}' not found for distributor '{distributor_id}'.")

        fields: dict[str, Any] = {}
        for k in ("business_name", "owner_name", "phone", "email", "district", "preferred_language", "delivery_hub", "tier", "payment_terms", "status"):
            if updates.get(k) is not None:
                fields[k] = updates[k]
        if updates.get("state_code"):
            s_row = conn.execute("SELECT name FROM states WHERE code = ?", (updates["state_code"].upper(),)).fetchone()
            if not s_row:
                raise ValueError(f"Unsupported state '{updates['state_code']}'.")
            fields["state_code"] = updates["state_code"].upper()
            fields["state"] = s_row["name"]
        if updates.get("credit_limit_inr") is not None:
            fields["credit_limit_inr"] = str(Decimal(str(updates["credit_limit_inr"])).quantize(Decimal("0.01")))

        if fields:
            fields["updated_at"] = utc_now_iso()
            set_clause = ", ".join(f"{col} = ?" for col in fields)
            conn.execute(
                f"UPDATE dealers SET {set_clause} WHERE dealer_code = ? AND distributor_id = ?",
                [*fields.values(), dealer_code.upper(), distributor_id],
            )
            record_audit_event(
                conn,
                action="UPDATE_DEALER",
                entity_type="DEALER",
                entity_id=dealer_code.upper(),
                status="UPDATED",
                distributor_id=distributor_id,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                details={"updated_fields": list(fields.keys())},
                provenance="USER_ENTERED",
            )
        refreshed = conn.execute("SELECT * FROM dealers WHERE dealer_code = ?", (dealer_code.upper(),)).fetchone()
        return _format_dealer(refreshed)
