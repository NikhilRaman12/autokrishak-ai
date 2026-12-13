from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.config import DEFAULT_DB_PATH
from app.db.connection import db_transaction, get_connection, new_id, utc_now_iso
from app.services.audit_service import record_audit_event
from app.services.dealer_service import identify_dealer
from app.services.inventory_service import (
    check_stock_for_distributor,
    release_stock_in_tx,
    reserve_stock_in_tx,
)
from app.services.pricing_service import calculate_order_quote
from app.services.product_resolution_service import resolve_product_phrase, validate_quantity_and_unit

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "DRAFT": {"NEEDS_CLARIFICATION", "VALIDATING", "PENDING_APPROVAL", "CANCELLED"},
    "NEEDS_CLARIFICATION": {"VALIDATING", "PENDING_APPROVAL", "CANCELLED"},
    "VALIDATING": {"NEEDS_CLARIFICATION", "PENDING_APPROVAL", "REJECTED", "CANCELLED"},
    "PENDING_APPROVAL": {"APPROVED", "CONFIRMED", "REJECTED", "CANCELLED", "NEEDS_CLARIFICATION"},
    "APPROVED": {"CONFIRMED", "PARTIALLY_FULFILLED", "CANCELLED"},
    "CONFIRMED": {"PARTIALLY_FULFILLED", "FULFILLED", "CANCELLED"},
    "PARTIALLY_FULFILLED": {"FULFILLED", "CANCELLED"},
    "FULFILLED": set(),
    "CANCELLED": set(),
    "REJECTED": set(),
}


def validate_state_transition(from_status: str, to_status: str) -> None:
    allowed = ALLOWED_TRANSITIONS.get(from_status, set())
    if to_status not in allowed:
        raise ValueError(
            f"Invalid order state transition from '{from_status}' to '{to_status}'. Allowed: {sorted(allowed)}."
        )


def build_localized_readback(
    *,
    language_code: str,
    dealer_name: str,
    dealer_code: str,
    items: list[dict[str, Any]],
    delivery_location: str,
    delivery_date: str,
    grand_total_inr: str,
    is_partial: bool = False,
) -> str:
    items_phrase = ", ".join(
        f"{int(it['allocated_qty']) if float(it['allocated_qty']) == int(float(it['allocated_qty'])) else it['allocated_qty']} {it['unit']} {it['product_name']}"
        for it in items
    )
    if language_code == "te-IN":
        partial_note = " (పాక్షిక లభ్యత ప్రతిపాదన)" if is_partial else ""
        return (
            f"{dealer_name} ({dealer_code}) కోసం ఆర్డర్ సారాంశం{partial_note}: {items_phrase}. "
            f"డెలివరీ స్థలం: {delivery_location}, తేదీ: {delivery_date}. "
            f"మొత్తం విలువ (GST తో): ₹{grand_total_inr}. "
            f"దయచేసి ఆర్డర్ నిర్ధారణకు ఆమోదం తెలపండి."
        )
    if language_code == "ta-IN":
        partial_note = " (பகுதி இருப்பு பரிந்துரை)" if is_partial else ""
        return (
            f"{dealer_name} ({dealer_code}) ஆர்டர் சுருக்கம்{partial_note}: {items_phrase}. "
            f"விநியோக இடம்: {delivery_location}, தேதி: {delivery_date}. "
            f"மொத்த தொகை (GST உட்பட): ₹{grand_total_inr}. "
            f"தயவுசெய்து ஆர்டரை உறுதிப்படுத்த அனுமதி அளிக்கவும்."
        )
    if language_code == "hi-IN":
        partial_note = " (आंशिक स्टॉक प्रस्ताव)" if is_partial else ""
        return (
            f"{dealer_name} ({dealer_code}) के लिए ऑर्डर सारांश{partial_note}: {items_phrase}। "
            f"डिलीवरी स्थान: {delivery_location}, तारीख: {delivery_date}। "
            f"कुल राशि (GST सहित): ₹{grand_total_inr}। "
            f"कृपया ऑर्डर कन्फर्म करने के लिए स्वीकृति दें।"
        )
    if language_code == "mr-IN":
        partial_note = " (आंशिक साठा प्रस्ताव)" if is_partial else ""
        return (
            f"{dealer_name} ({dealer_code}) साठी ऑर्डर सारांश{partial_note}: {items_phrase}. "
            f"वितरण ठिकाण: {delivery_location}, दिनांक: {delivery_date}. "
            f"एकूण रक्कम (GST सह): ₹{grand_total_inr}. "
            f"कृपया ऑर्डर निश्चित करण्यासाठी मंजुरी द्या."
        )
    partial_note = " (Partial Fulfilment Proposal)" if is_partial else ""
    return (
        f"Order summary for {dealer_name} ({dealer_code}){partial_note}: {items_phrase}. "
        f"Delivery to {delivery_location} on {delivery_date}. "
        f"Authoritative total including GST: ₹{grand_total_inr}. "
        f"Awaiting authorized approval before stock reservation and dispatch."
    )


def _format_order_row(conn: Any, order_row: Any) -> dict[str, Any]:
    items = [
        dict(r)
        for r in conn.execute("SELECT * FROM order_items WHERE order_id = ? ORDER BY id", (order_row["order_id"],)).fetchall()
    ]
    approvals = [
        dict(r)
        for r in conn.execute(
            """
            SELECT oa.*, u.full_name AS approver_name, u.username AS approver_username
            FROM order_approvals oa
            JOIN users u ON u.id = oa.approver_user_id
            WHERE oa.order_id = ?
            ORDER BY oa.id DESC
            """,
            (order_row["order_id"],),
        ).fetchall()
    ]
    history = [
        dict(r)
        for r in conn.execute("SELECT * FROM order_status_history WHERE order_id = ? ORDER BY id", (order_row["order_id"],)).fetchall()
    ]
    fulfilments = [
        dict(r)
        for r in conn.execute("SELECT * FROM fulfilments WHERE order_id = ? ORDER BY created_at DESC", (order_row["order_id"],)).fetchall()
    ]
    d = dict(order_row)
    d["policy_snapshot"] = json.loads(d.get("policy_snapshot_json") or "{}")
    d["is_partial_proposal"] = bool(d.get("is_partial_proposal"))
    d["is_synthetic"] = bool(d.get("is_synthetic"))
    d["items"] = items
    d["approvals"] = approvals
    d["status_history"] = history
    d["fulfilments"] = fulfilments
    return d


def list_orders(
    *,
    distributor_id: str | None = None,
    dealer_code: str | None = None,
    status: str | None = None,
    state_code: str | None = None,
    limit: int = 100,
    offset: int = 0,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> tuple[list[dict[str, Any]], int]:
    conn = get_connection(db_path)
    try:
        where = ["1=1"]
        params: list[Any] = []
        if distributor_id:
            where.append("distributor_id = ?")
            params.append(distributor_id)
        if dealer_code:
            where.append("dealer_code = ?")
            params.append(dealer_code)
        if status:
            where.append("status = ?")
            params.append(status.upper())
        if state_code:
            where.append("state_code = ?")
            params.append(state_code.upper())

        where_sql = " AND ".join(where)
        total = conn.execute(f"SELECT COUNT(*) FROM orders WHERE {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM orders WHERE {where_sql} ORDER BY created_at DESC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        return [_format_order_row(conn, r) for r in rows], int(total)
    finally:
        conn.close()


def get_order_detail(
    order_id: str,
    *,
    distributor_id: str | None = None,
    dealer_code: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any] | None:
    conn = get_connection(db_path)
    try:
        where = ["(order_id = ? OR order_ref = ?)"]
        params: list[Any] = [order_id, order_id]
        if distributor_id:
            where.append("distributor_id = ?")
            params.append(distributor_id)
        if dealer_code:
            where.append("dealer_code = ?")
            params.append(dealer_code)
        row = conn.execute(f"SELECT * FROM orders WHERE {' AND '.join(where)}", params).fetchone()
        return _format_order_row(conn, row) if row else None
    finally:
        conn.close()


def validate_and_stage_order(
    *,
    distributor_id: str,
    dealer_query: str,
    items: list[dict[str, Any]],
    source_language: str = "en-IN",
    delivery_location: str | None = None,
    delivery_date: str | None = None,
    priority: str = "standard",
    crop_code: str | None = None,
    notes: str = "",
    idempotency_key: str | None = None,
    allow_partial_fulfilment: bool = False,
    conversation_id: str | None = None,
    actor_user_id: str | None = None,
    actor_role: str | None = None,
    correlation_id: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """
    Deterministic validation + staging into PENDING_APPROVAL (without reserving stock).
    Handles idempotency, dealer status, multilingual SKU ambiguity, partial stock proposals,
    missing pricing, and credit policy.
    """
    idem_key = (idempotency_key or new_id("IDEM", 12)).strip()
    req_hash = hashlib.sha256(
        json.dumps(
            {
                "distributor_id": distributor_id,
                "dealer_query": dealer_query,
                "items": items,
                "delivery_date": delivery_date,
                "allow_partial_fulfilment": allow_partial_fulfilment,
            },
            sort_keys=True,
            default=str,
        ).encode("utf-8")
    ).hexdigest()

    # 1. Idempotency check (prevent duplicate submissions)
    conn = get_connection(db_path)
    try:
        existing_idem = conn.execute(
            "SELECT * FROM idempotency_records WHERE idempotency_key = ?",
            (idem_key,),
        ).fetchone()
        if existing_idem:
            existing_order = get_order_detail(existing_idem["order_id"], db_path=db_path) if existing_idem["order_id"] else None
            with db_transaction(db_path) as tconn:
                record_audit_event(
                    tconn,
                    action="DUPLICATE_ORDER_PREVENTED",
                    entity_type="ORDER",
                    entity_id=existing_idem["order_id"] or idem_key,
                    status="DUPLICATE_PREVENTED",
                    distributor_id=distributor_id,
                    order_id=existing_idem["order_id"],
                    actor_user_id=actor_user_id,
                    actor_role=actor_role,
                    correlation_id=correlation_id,
                    conversation_id=conversation_id,
                    details={"idempotency_key": idem_key},
                )
            return {
                "status": "DUPLICATE_PREVENTED",
                "idempotency_key": idem_key,
                "order": existing_order,
                "message": f"Duplicate request prevented by idempotency key '{idem_key}'. Existing order: {existing_order['order_ref'] if existing_order else existing_idem['order_id']}.",
            }
    finally:
        conn.close()

    # 2. Dealer validation
    d_res = identify_dealer(dealer_query, distributor_id=distributor_id, db_path=db_path)
    if d_res["status"] in {"NEEDS_CLARIFICATION", "AMBIGUOUS"}:
        return {
            "status": "NEEDS_CLARIFICATION",
            "idempotency_key": idem_key,
            "clarification_questions": [d_res["message"]],
            "candidates": d_res.get("candidates", []),
            "message": d_res["message"],
        }
    if d_res["status"] != "VALID":
        return {
            "status": "VALIDATION_ERROR",
            "error_code": d_res["status"],
            "idempotency_key": idem_key,
            "errors": [d_res["message"]],
            "message": d_res["message"],
        }
    dealer = d_res["dealer"]

    # 3. Resolve & validate items + stock
    resolved_lines: list[dict[str, Any]] = []
    clarifications: list[dict[str, Any]] = []
    errors: list[str] = []
    partial_proposals: list[dict[str, Any]] = []

    for req_item in items:
        sku_q = str(req_item.get("sku_query") or req_item.get("sku") or "").strip()
        qty = float(req_item.get("quantity", 0))
        unit = str(req_item.get("unit", "")).strip()

        res = resolve_product_phrase(sku_q, language_code=source_language, db_path=db_path)
        if res["status"] == "AMBIGUOUS":
            clarifications.append(
                {
                    "query": sku_q,
                    "reason": "AMBIGUOUS_PRODUCT",
                    "candidates": [
                        {"sku": c["sku"], "name": c["name"], "pack_size": c["pack_size"], "unit": c["unit"]}
                        for c in res["candidates"]
                    ],
                }
            )
            continue
        if res["status"] != "RESOLVED":
            errors.append(res["message"])
            continue

        prod = res["product"]
        chosen_unit = unit or prod["unit"]
        v_res = validate_quantity_and_unit(prod["sku"], qty, chosen_unit, db_path=db_path)
        if v_res["status"] != "VALID":
            errors.append(v_res["message"])
            continue

        stock_res = check_stock_for_distributor(
            distributor_id=distributor_id,
            sku=prod["sku"],
            requested_qty=qty,
            db_path=db_path,
        )
        if stock_res["status"] == "OUT_OF_STOCK":
            errors.append(stock_res["message"])
            continue
        if stock_res["status"] == "PARTIAL_STOCK" and not allow_partial_fulfilment:
            partial_proposals.append(
                {
                    "sku": prod["sku"],
                    "product_name": prod["name"],
                    "requested_qty": qty,
                    "available_qty": stock_res["available_qty"],
                    "shortage_qty": stock_res["shortage_qty"],
                    "unit": prod["unit"],
                    "message": stock_res["message"],
                }
            )
            continue

        alloc_qty = stock_res["allocatable_qty"]
        backorder_qty = round(qty - alloc_qty, 2) if alloc_qty < qty else 0.0
        resolved_lines.append(
            {
                "sku": prod["sku"],
                "requested_qty": qty,
                "allocated_qty": alloc_qty,
                "backorder_qty": backorder_qty,
                "unit": v_res["unit"],
                "resolution_confidence": res["confidence"],
                "matched_alias": res["matched_alias"],
            }
        )

    if clarifications:
        return {
            "status": "NEEDS_CLARIFICATION",
            "idempotency_key": idem_key,
            "dealer": dealer,
            "clarification_items": clarifications,
            "message": "Product clarification required before staging order.",
        }

    if partial_proposals:
        return {
            "status": "PARTIAL_STOCK_PROPOSAL",
            "idempotency_key": idem_key,
            "dealer": dealer,
            "partial_proposals": partial_proposals,
            "message": " ".join(p["message"] for p in partial_proposals),
        }

    if errors:
        return {
            "status": "VALIDATION_ERROR",
            "idempotency_key": idem_key,
            "dealer": dealer,
            "errors": errors,
            "message": " ".join(errors),
        }

    # 4. Authoritative Decimal Pricing
    quote = calculate_order_quote(
        distributor_id=distributor_id,
        dealer_code=dealer["dealer_code"],
        items=resolved_lines,
        db_path=db_path,
    )
    if quote["status"] != "OK":
        return {
            "status": "VALIDATION_ERROR",
            "error_code": quote["status"],
            "idempotency_key": idem_key,
            "dealer": dealer,
            "errors": [quote["message"]],
            "message": quote["message"],
        }

    # 5. Delivery Date & Location validation
    loc = (delivery_location or "").strip() or dealer["delivery_hub"]
    today = datetime.now(timezone.utc).date()
    if not delivery_date or delivery_date.strip().lower() in {"", "tomorrow", "next day"}:
        target_date = (today + timedelta(days=1)).isoformat()
    elif delivery_date.strip().lower() == "today":
        target_date = today.isoformat()
    else:
        try:
            parsed = datetime.strptime(delivery_date.strip(), "%Y-%m-%d").date()
            if parsed < today:
                return {
                    "status": "VALIDATION_ERROR",
                    "idempotency_key": idem_key,
                    "errors": [f"Delivery date '{delivery_date}' cannot be in the past."],
                    "message": f"Delivery date '{delivery_date}' cannot be in the past.",
                }
            target_date = parsed.isoformat()
        except ValueError:
            return {
                "status": "VALIDATION_ERROR",
                "idempotency_key": idem_key,
                "errors": [f"Invalid delivery date '{delivery_date}'. Use YYYY-MM-DD."],
                "message": f"Invalid delivery date '{delivery_date}'. Use YYYY-MM-DD.",
            }

    is_partial = any(float(it["backorder_qty"]) > 0 for it in quote["items"])
    readback = build_localized_readback(
        language_code=source_language,
        dealer_name=dealer["business_name"],
        dealer_code=dealer["dealer_code"],
        items=quote["items"],
        delivery_location=loc,
        delivery_date=target_date,
        grand_total_inr=quote["grand_total_inr"],
        is_partial=is_partial,
    )

    now = utc_now_iso()
    order_id = new_id("ORD")
    order_ref = f"AK-{datetime.now(timezone.utc).strftime('%Y')}-{order_id.split('-')[1][:6]}"
    policy_snapshot = {
        "dealer_tier": dealer["tier"],
        "payment_terms": dealer["payment_terms"],
        "credit_limit_inr": dealer["credit_limit_inr"],
        "credit_used_before_inr": dealer["credit_used_inr"],
        "allow_partial_fulfilment": allow_partial_fulfilment,
    }

    with db_transaction(db_path) as conn:
        conn.execute(
            """
            INSERT INTO orders (
                order_id, order_ref, distributor_id, dealer_code, dealer_name,
                conversation_id, idempotency_key, source_language, state_code, district,
                crop_code, delivery_location, delivery_date, priority, notes, status,
                subtotal_inr, discount_inr, tax_inr, grand_total_inr,
                policy_snapshot_json, readback_script, is_partial_proposal,
                created_by_user_id, provenance, is_synthetic, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING_APPROVAL', ?, ?, ?, ?, ?, ?, ?, ?, 'USER_ENTERED', 0, ?, ?)
            """,
            (
                order_id,
                order_ref,
                distributor_id,
                dealer["dealer_code"],
                dealer["business_name"],
                conversation_id,
                idem_key,
                source_language,
                dealer["state_code"],
                dealer["district"],
                crop_code,
                loc,
                target_date,
                priority,
                notes,
                quote["subtotal_inr"],
                quote["discount_inr"],
                quote["tax_inr"],
                quote["grand_total_inr"],
                json.dumps(policy_snapshot),
                readback,
                1 if is_partial else 0,
                actor_user_id,
                now,
                now,
            ),
        )
        for it in quote["items"]:
            conn.execute(
                """
                INSERT INTO order_items (
                    order_id, sku, product_name, category, requested_qty, allocated_qty, backorder_qty,
                    unit, unit_price_inr, discount_percent, gst_percent,
                    line_subtotal_inr, line_tax_inr, line_total_inr, resolution_confidence, matched_alias
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    it["sku"],
                    it["product_name"],
                    it["category"],
                    it["requested_qty"],
                    it["allocated_qty"],
                    it["backorder_qty"],
                    it["unit"],
                    it["unit_price_inr"],
                    it["discount_percent"],
                    it["gst_percent"],
                    it["line_subtotal_inr"],
                    it["line_tax_inr"],
                    it["line_total_inr"],
                    it["resolution_confidence"],
                    it["matched_alias"],
                ),
            )
        conn.execute(
            "INSERT INTO order_status_history (order_id, from_status, to_status, changed_by, reason, created_at) VALUES (?, 'VALIDATING', 'PENDING_APPROVAL', ?, 'Validated and staged for human approval', ?)",
            (order_id, actor_user_id or "SYSTEM", now),
        )
        conn.execute(
            """
            INSERT INTO idempotency_records (idempotency_key, distributor_id, operation, request_hash, response_status, order_id, response_json, created_at)
            VALUES (?, ?, 'STAGE_ORDER', ?, 'PENDING_APPROVAL', ?, ?, ?)
            """,
            (idem_key, distributor_id, req_hash, order_id, json.dumps({"order_id": order_id, "order_ref": order_ref}), now),
        )
        record_audit_event(
            conn,
            action="STAGE_ORDER_PENDING_APPROVAL",
            entity_type="ORDER",
            entity_id=order_id,
            status="PENDING_APPROVAL",
            distributor_id=distributor_id,
            order_id=order_id,
            conversation_id=conversation_id,
            correlation_id=correlation_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            details={"order_ref": order_ref, "grand_total_inr": quote["grand_total_inr"], "is_partial": is_partial},
            provenance="USER_ENTERED",
        )

    staged = get_order_detail(order_id, db_path=db_path)
    return {
        "status": "PENDING_APPROVAL",
        "idempotency_key": idem_key,
        "order": staged,
        "readback_script": readback,
        "message": readback,
    }


def approve_or_reject_order(
    *,
    order_id: str,
    distributor_id: str,
    decision: str,
    notes: str,
    approver_user_id: str,
    approver_role: str,
    correlation_id: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """
    Authorized human approval gate.
    If APPROVED:
    - Validates state transition PENDING_APPROVAL -> APPROVED -> CONFIRMED
    - Atomically reserves stock & updates dealer credit_used_inr inside BEGIN IMMEDIATE
    - Creates fulfilment + fulfilment_items
    - Writes order_approvals + order_status_history + audit_events
    """
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        order = conn.execute(
            "SELECT * FROM orders WHERE (order_id = ? OR order_ref = ?) AND distributor_id = ?",
            (order_id, order_id, distributor_id),
        ).fetchone()
        if not order:
            raise ValueError(f"Order '{order_id}' not found for distributor '{distributor_id}'.")

        cur_status = order["status"]
        if decision == "REJECTED":
            validate_state_transition(cur_status, "REJECTED")
            conn.execute(
                "UPDATE orders SET status = 'REJECTED', updated_at = ? WHERE order_id = ?",
                (now, order["order_id"]),
            )
            conn.execute(
                "INSERT INTO order_approvals (approval_id, order_id, distributor_id, approver_user_id, approver_role, decision, notes, decided_at) VALUES (?, ?, ?, ?, ?, 'REJECTED', ?, ?)",
                (new_id("APR"), order["order_id"], distributor_id, approver_user_id, approver_role, notes, now),
            )
            conn.execute(
                "INSERT INTO order_status_history (order_id, from_status, to_status, changed_by, reason, created_at) VALUES (?, ?, 'REJECTED', ?, ?, ?)",
                (order["order_id"], cur_status, approver_user_id, notes or "Rejected by approver", now),
            )
            record_audit_event(
                conn,
                action="REJECT_ORDER",
                entity_type="ORDER",
                entity_id=order["order_id"],
                status="REJECTED",
                distributor_id=distributor_id,
                order_id=order["order_id"],
                correlation_id=correlation_id,
                actor_user_id=approver_user_id,
                actor_role=approver_role,
                details={"notes": notes},
                provenance="USER_ENTERED",
            )
            return _format_order_row(conn, conn.execute("SELECT * FROM orders WHERE order_id = ?", (order["order_id"],)).fetchone())

        if decision != "APPROVED":
            raise ValueError(f"Unsupported decision '{decision}'.")

        validate_state_transition(cur_status, "APPROVED")
        dealer = conn.execute("SELECT * FROM dealers WHERE dealer_code = ?", (order["dealer_code"],)).fetchone()
        if not dealer or dealer["status"] != "ACTIVE":
            raise ValueError(f"Dealer '{order['dealer_code']}' is not ACTIVE; approval blocked.")

        avail_credit = Decimal(str(dealer["credit_limit_inr"])) - Decimal(str(dealer["credit_used_inr"]))
        order_total = Decimal(str(order["grand_total_inr"]))
        if order_total > avail_credit:
            raise ValueError(f"Order total ₹{order_total} exceeds dealer available credit ₹{avail_credit}.")

        items = conn.execute("SELECT * FROM order_items WHERE order_id = ?", (order["order_id"],)).fetchall()
        primary_wh = None
        for it in items:
            alloc = float(it["allocated_qty"])
            if alloc > 0:
                wh_used = reserve_stock_in_tx(
                    conn,
                    distributor_id=distributor_id,
                    sku=it["sku"],
                    qty=alloc,
                    order_id=order["order_id"],
                    actor_user_id=approver_user_id,
                )
                if not primary_wh:
                    primary_wh = wh_used

        if not primary_wh:
            wh_row = conn.execute(
                "SELECT warehouse_code FROM warehouses WHERE distributor_id = ? LIMIT 1", (distributor_id,)
            ).fetchone()
            primary_wh = wh_row["warehouse_code"] if wh_row else "WH-MH-NSK"

        new_credit_used = str((Decimal(str(dealer["credit_used_inr"])) + order_total).quantize(Decimal("0.01")))
        conn.execute(
            "UPDATE dealers SET credit_used_inr = ?, updated_at = ? WHERE dealer_code = ?",
            (new_credit_used, now, dealer["dealer_code"]),
        )
        conn.execute(
            "INSERT INTO order_approvals (approval_id, order_id, distributor_id, approver_user_id, approver_role, decision, notes, decided_at) VALUES (?, ?, ?, ?, ?, 'APPROVED', ?, ?)",
            (new_id("APR"), order["order_id"], distributor_id, approver_user_id, approver_role, notes, now),
        )
        conn.execute(
            "INSERT INTO order_status_history (order_id, from_status, to_status, changed_by, reason, created_at) VALUES (?, ?, 'APPROVED', ?, ?, ?)",
            (order["order_id"], cur_status, approver_user_id, notes or "Authorized approval granted", now),
        )
        conn.execute(
            "UPDATE orders SET status = 'CONFIRMED', updated_at = ? WHERE order_id = ?",
            (now, order["order_id"]),
        )
        conn.execute(
            "INSERT INTO order_status_history (order_id, from_status, to_status, changed_by, reason, created_at) VALUES (?, 'APPROVED', 'CONFIRMED', ?, 'Inventory reserved and fulfilment queued', ?)",
            (order["order_id"], approver_user_id, now),
        )

        fulfilment_id = new_id("FUL")
        has_backorder = any(float(it["backorder_qty"]) > 0 for it in items)
        conn.execute(
            """
            INSERT INTO fulfilments (
                fulfilment_id, order_id, distributor_id, warehouse_code, status,
                delivery_location, target_dispatch_date, vehicle_ref, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 'PENDING', ?, ?, 'INTERNAL-FLEET-PENDING', ?, ?, ?)
            """,
            (
                fulfilment_id,
                order["order_id"],
                distributor_id,
                primary_wh,
                order["delivery_location"],
                order["delivery_date"],
                "Partial stock allocated; remaining quantity on backorder" if has_backorder else "Ready for dispatch preparation",
                now,
                now,
            ),
        )
        for it in items:
            conn.execute(
                "INSERT INTO fulfilment_items (fulfilment_id, sku, dispatched_qty, backordered_qty, unit) VALUES (?, ?, ?, ?, ?)",
                (fulfilment_id, it["sku"], float(it["allocated_qty"]), float(it["backorder_qty"]), it["unit"]),
            )

        record_audit_event(
            conn,
            action="APPROVE_AND_CONFIRM_ORDER",
            entity_type="ORDER",
            entity_id=order["order_id"],
            status="CONFIRMED",
            distributor_id=distributor_id,
            order_id=order["order_id"],
            correlation_id=correlation_id,
            actor_user_id=approver_user_id,
            actor_role=approver_role,
            details={
                "fulfilment_id": fulfilment_id,
                "grand_total_inr": order["grand_total_inr"],
                "notes": notes,
            },
            provenance="USER_ENTERED",
        )
        return _format_order_row(conn, conn.execute("SELECT * FROM orders WHERE order_id = ?", (order["order_id"],)).fetchone())


def cancel_order(
    *,
    order_id: str,
    distributor_id: str,
    reason: str,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        order = conn.execute(
            "SELECT * FROM orders WHERE (order_id = ? OR order_ref = ?) AND distributor_id = ?",
            (order_id, order_id, distributor_id),
        ).fetchone()
        if not order:
            raise ValueError(f"Order '{order_id}' not found.")

        cur_status = order["status"]
        validate_state_transition(cur_status, "CANCELLED")

        if cur_status in {"APPROVED", "CONFIRMED", "PARTIALLY_FULFILLED"}:
            items = conn.execute("SELECT * FROM order_items WHERE order_id = ?", (order["order_id"],)).fetchall()
            for it in items:
                release_stock_in_tx(
                    conn,
                    distributor_id=distributor_id,
                    sku=it["sku"],
                    qty=float(it["allocated_qty"]),
                    order_id=order["order_id"],
                    actor_user_id=actor_user_id,
                    reason=reason,
                )
            dealer = conn.execute("SELECT credit_used_inr FROM dealers WHERE dealer_code = ?", (order["dealer_code"],)).fetchone()
            if dealer:
                updated_credit = max(
                    Decimal("0.00"),
                    Decimal(str(dealer["credit_used_inr"])) - Decimal(str(order["grand_total_inr"])),
                ).quantize(Decimal("0.01"))
                conn.execute(
                    "UPDATE dealers SET credit_used_inr = ?, updated_at = ? WHERE dealer_code = ?",
                    (str(updated_credit), now, order["dealer_code"]),
                )
            conn.execute(
                "UPDATE fulfilments SET status = 'CANCELLED', updated_at = ? WHERE order_id = ? AND status NOT IN ('DELIVERED')",
                (now, order["order_id"]),
            )

        conn.execute(
            "UPDATE orders SET status = 'CANCELLED', updated_at = ? WHERE order_id = ?",
            (now, order["order_id"]),
        )
        conn.execute(
            "INSERT INTO order_status_history (order_id, from_status, to_status, changed_by, reason, created_at) VALUES (?, ?, 'CANCELLED', ?, ?, ?)",
            (order["order_id"], cur_status, actor_user_id, reason, now),
        )
        record_audit_event(
            conn,
            action="CANCEL_ORDER",
            entity_type="ORDER",
            entity_id=order["order_id"],
            status="CANCELLED",
            distributor_id=distributor_id,
            order_id=order["order_id"],
            correlation_id=correlation_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            details={"from_status": cur_status, "reason": reason},
            provenance="USER_ENTERED",
        )
        return _format_order_row(conn, conn.execute("SELECT * FROM orders WHERE order_id = ?", (order["order_id"],)).fetchone())
