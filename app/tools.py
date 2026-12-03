from __future__ import annotations

import json
import math
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.config import DEFAULT_DB_PATH
from app.db import db_transaction, get_connection, utc_now_iso
from app.models import (
    Dealer,
    InventoryRecord,
    OrderExecutionResponse,
    OrderItemValidated,
    OrderPreviewResponse,
    ProductSKU,
    RoiInput,
    RoiOutput,
)

TIER_DISCOUNT_PERCENT = {
    "Gold": 3.0,
    "Silver": 1.5,
    "Standard": 0.0,
}

WAREHOUSE_VEHICLES = {
    "WH-WEST-01": "MH-15-TR-4410 (10T Agri-Flatbed)",
    "WH-CENT-02": "MP-09-AK-8821 (6T Covered Van)",
    "WH-SOUTH-03": "AP-07-GC-3319 (8T Insulated Truck)",
    "WH-NORTH-04": "HR-05-KR-7724 (10T Grain Carrier)",
}

UNIT_ALIASES = {
    "bag": "bags",
    "bags": "bags",
    "sack": "bags",
    "sacks": "bags",
    "bori": "bags",
    "packet": "packets",
    "packets": "packets",
    "pkt": "packets",
    "pkts": "packets",
    "pack": "packets",
    "packs": "packets",
    "bottle": "bottles",
    "bottles": "bottles",
    "btl": "bottles",
    "btls": "bottles",
    "can": "bottles",
    "cans": "bottles",
}


def _normalize_unit(unit: str) -> str:
    cleaned = unit.strip().lower()
    return UNIT_ALIASES.get(cleaned, cleaned)


def _row_to_dealer(row: sqlite3.Row) -> Dealer:
    return Dealer(
        dealer_code=row["dealer_code"],
        business_name=row["business_name"],
        owner_name=row["owner_name"],
        phone=row["phone"],
        district=row["district"],
        state=row["state"],
        delivery_hub=row["delivery_hub"],
        tier=row["tier"],
        credit_limit_inr=float(row["credit_limit_inr"]),
        credit_used_inr=float(row["credit_used_inr"]),
        gstin=row["gstin"],
        status=row["status"],
        is_synthetic=bool(row["is_synthetic"]),
    )


def _row_to_product(row: sqlite3.Row) -> ProductSKU:
    return ProductSKU(
        sku=row["sku"],
        name=row["name"],
        category=row["category"],
        brand=row["brand"],
        active_ingredient=row["active_ingredient"],
        pack_size=float(row["pack_size"]),
        unit=row["unit"],
        allowed_units=json.loads(row["allowed_units_json"]),
        unit_price_inr=float(row["unit_price_inr"]),
        gst_percent=float(row["gst_percent"]),
        min_order_qty=float(row["min_order_qty"]),
        max_order_qty=float(row["max_order_qty"]),
        requires_whole_units=bool(row["requires_whole_units"]),
        is_synthetic=bool(row["is_synthetic"]),
    )


def _write_audit_log(
    conn: sqlite3.Connection,
    *,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: str,
    status: str,
    details: dict[str, Any],
    idempotency_key: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (
            event_id, timestamp, actor, action, entity_type, entity_id,
            idempotency_key, status, details_json, is_synthetic
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
        """,
        (
            f"AUD-{uuid.uuid4().hex[:10].upper()}",
            utc_now_iso(),
            actor,
            action,
            entity_type,
            entity_id,
            idempotency_key,
            status,
            json.dumps(details, default=str),
        ),
    )


# ---------------------------------------------------------------------------
# 1. Dealer Identification and Validation
# ---------------------------------------------------------------------------
def identify_dealer(query: str, db_path: Path | str = DEFAULT_DB_PATH) -> dict[str, Any]:
    """Identify and validate a dealer by dealer_code, business name, owner, phone, or district."""
    cleaned = (query or "").strip()
    if not cleaned:
        return {
            "status": "NEEDS_CLARIFICATION",
            "message": "Please provide the dealer code, business name, owner name, or district.",
            "candidates": [],
        }

    q_lower = cleaned.lower()
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM dealers ORDER BY dealer_code").fetchall()
    finally:
        conn.close()

    exact_matches = []
    partial_matches = []
    for row in rows:
        code = row["dealer_code"].lower()
        bname = row["business_name"].lower()
        oname = row["owner_name"].lower()
        phone = row["phone"].lower()
        district = row["district"].lower()

        if q_lower == code or q_lower == bname or q_lower == phone:
            exact_matches.append(_row_to_dealer(row))
        elif (
            q_lower in code
            or q_lower in bname
            or q_lower in oname
            or q_lower in district
            or q_lower in phone
            or any(tok in bname or tok in oname or tok in district for tok in q_lower.split() if len(tok) >= 3)
        ):
            partial_matches.append(_row_to_dealer(row))

    matches = exact_matches if exact_matches else partial_matches
    if not matches:
        return {
            "status": "NOT_FOUND",
            "message": f"No registered dealer matched '{cleaned}'. Ask the dealer for their dealer code (e.g., DLR-101) or registered business name.",
            "candidates": [],
        }

    if len(matches) > 1:
        return {
            "status": "AMBIGUOUS",
            "message": f"Multiple dealers matched '{cleaned}'. Please ask the caller to confirm which dealer they represent.",
            "candidates": [m.model_dump() for m in matches],
        }

    dealer = matches[0]
    available_credit = round(dealer.credit_limit_inr - dealer.credit_used_inr, 2)
    if dealer.status != "ACTIVE":
        return {
            "status": "DEALER_ON_HOLD",
            "message": (
                f"Dealer {dealer.business_name} ({dealer.dealer_code}) is currently on credit/compliance HOLD "
                f"(available credit ₹{available_credit:,.2f}). Orders cannot be processed until hold is cleared."
            ),
            "dealer": dealer.model_dump(),
            "available_credit_inr": available_credit,
        }

    return {
        "status": "VALID",
        "message": f"Verified active {dealer.tier} dealer {dealer.business_name} ({dealer.dealer_code}) in {dealer.district}.",
        "dealer": dealer.model_dump(),
        "available_credit_inr": available_credit,
    }


# ---------------------------------------------------------------------------
# 2. Agricultural Product / SKU Identification
# ---------------------------------------------------------------------------
def identify_product_sku(
    query: str,
    category: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Resolve a spoken agricultural product phrase into one exact SKU or ask for disambiguation."""
    cleaned = (query or "").strip()
    if not cleaned:
        return {
            "status": "NEEDS_CLARIFICATION",
            "message": "Please specify the agricultural product name or SKU.",
            "candidates": [],
        }

    q_lower = cleaned.lower()
    tokens = [t for t in q_lower.replace(":", " ").replace("-", " ").split() if len(t) >= 2]

    conn = get_connection(db_path)
    try:
        if category:
            rows = conn.execute(
                "SELECT * FROM products WHERE LOWER(category) = ? ORDER BY sku",
                (category.strip().lower(),),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM products ORDER BY sku").fetchall()
    finally:
        conn.close()

    exact: list[ProductSKU] = []
    scored: list[tuple[int, ProductSKU]] = []

    for row in rows:
        sku = row["sku"].lower()
        name = row["name"].lower()
        synonyms = [s.lower() for s in json.loads(row["synonyms_json"])]
        active = row["active_ingredient"].lower()
        brand = row["brand"].lower()

        if q_lower == sku or q_lower == name or q_lower in synonyms:
            exact.append(_row_to_product(row))
            continue

        haystack = " ".join([sku, name, active, brand] + synonyms)
        score = 0
        if q_lower in haystack:
            score += 5
        for tok in tokens:
            if tok in haystack:
                score += 2
        if score > 0:
            scored.append((score, _row_to_product(row)))

    if exact:
        product = exact[0]
        return {
            "status": "RESOLVED",
            "message": f"Resolved SKU {product.sku}: {product.name} ({product.unit}).",
            "product": product.model_dump(),
        }

    if not scored:
        return {
            "status": "NOT_FOUND",
            "message": f"No product in the catalogue matched '{cleaned}'.",
            "candidates": [],
        }

    scored.sort(key=lambda item: item[0], reverse=True)
    top_score = scored[0][0]
    top_candidates = [p for s, p in scored if s == top_score]

    if len(top_candidates) == 1:
        # Check if another candidate is very close (e.g., 500ml vs 1L fungicide when size wasn't specified)
        close = [p for s, p in scored if s >= top_score - 1]
        if len(close) > 1 and not any(size_tok in q_lower for size_tok in ["500", "1l", "1 l", "250", "450", "45kg", "50kg", "25kg", "10kg", "5kg"]):
            top_candidates = close
        else:
            product = top_candidates[0]
            return {
                "status": "RESOLVED",
                "message": f"Resolved SKU {product.sku}: {product.name} ({product.unit}).",
                "product": product.model_dump(),
            }

    return {
        "status": "AMBIGUOUS",
        "message": f"Multiple SKUs match '{cleaned}'. Please clarify the exact pack size or SKU.",
        "candidates": [c.model_dump() for c in top_candidates],
    }


# ---------------------------------------------------------------------------
# 3. Product Catalogue Lookup
# ---------------------------------------------------------------------------
def lookup_product_catalogue(
    sku: str | None = None,
    category: str | None = None,
    search: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Look up agricultural input products in the catalogue."""
    conn = get_connection(db_path)
    try:
        sql = """
            SELECT p.*, i.on_hand_qty, i.reserved_qty, (i.on_hand_qty - i.reserved_qty) AS available_qty
            FROM products p
            LEFT JOIN inventory i ON p.sku = i.sku
            WHERE 1=1
        """
        params: list[Any] = []
        if sku:
            sql += " AND UPPER(p.sku) = ?"
            params.append(sku.strip().upper())
        if category:
            sql += " AND LOWER(p.category) = ?"
            params.append(category.strip().lower())
        if search:
            like = f"%{search.strip().lower()}%"
            sql += " AND (LOWER(p.name) LIKE ? OR LOWER(p.active_ingredient) LIKE ? OR LOWER(p.sku) LIKE ? OR LOWER(p.synonyms_json) LIKE ?)"
            params.extend([like, like, like, like])
        sql += " ORDER BY p.category, p.sku"
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    items = []
    for r in rows:
        prod = _row_to_product(r).model_dump()
        prod["available_qty"] = float(r["available_qty"] or 0.0)
        items.append(prod)

    return {
        "status": "OK",
        "count": len(items),
        "products": items,
    }


# ---------------------------------------------------------------------------
# 4. Quantity and Unit Validation
# ---------------------------------------------------------------------------
def validate_quantity_and_unit(
    sku: str,
    quantity: float,
    unit: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Validate order quantity and unit against product business rules."""
    if quantity is None or not math.isfinite(quantity) or quantity <= 0:
        return {
            "status": "INVALID",
            "message": "Quantity must be a positive finite number greater than zero.",
        }

    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM products WHERE UPPER(sku) = ?", (sku.strip().upper(),)).fetchone()
    finally:
        conn.close()

    if not row:
        return {"status": "INVALID", "message": f"Unknown SKU '{sku}'."}

    product = _row_to_product(row)
    normalized_unit = _normalize_unit(unit)
    allowed = [_normalize_unit(u) for u in product.allowed_units]

    if normalized_unit not in allowed:
        return {
            "status": "INVALID_UNIT",
            "message": (
                f"Unit '{unit}' is not valid for {product.name} ({product.sku}). "
                f"Accepted unit: {product.unit}."
            ),
            "expected_unit": product.unit,
        }

    if product.requires_whole_units and float(quantity) != int(quantity):
        return {
            "status": "INVALID_QUANTITY",
            "message": f"{product.name} must be ordered in whole {product.unit}, not fractional quantities ({quantity}).",
        }

    if quantity < product.min_order_qty:
        return {
            "status": "BELOW_MIN_ORDER",
            "message": f"Minimum order quantity for {product.name} is {int(product.min_order_qty)} {product.unit}.",
            "min_order_qty": product.min_order_qty,
        }

    if quantity > product.max_order_qty:
        return {
            "status": "ABOVE_MAX_ORDER",
            "message": f"Maximum single-order limit for {product.name} is {int(product.max_order_qty)} {product.unit}.",
            "max_order_qty": product.max_order_qty,
        }

    return {
        "status": "VALID",
        "sku": product.sku,
        "quantity": float(quantity),
        "unit": product.unit,
        "message": f"Validated {int(quantity) if quantity == int(quantity) else quantity} {product.unit} of {product.name}.",
    }


# ---------------------------------------------------------------------------
# 5. Inventory and Stock Availability Checks
# ---------------------------------------------------------------------------
def check_inventory_availability(
    sku: str,
    requested_qty: float,
    unit: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Check real-time warehouse stock availability (on_hand - reserved)."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """
            SELECT i.*, p.name AS product_name
            FROM inventory i
            JOIN products p ON p.sku = i.sku
            WHERE UPPER(i.sku) = ?
            """,
            (sku.strip().upper(),),
        ).fetchone()
    finally:
        conn.close()

    if not row:
        return {"status": "NOT_FOUND", "available": False, "message": f"No inventory record found for SKU '{sku}'."}

    if unit:
        unit_check = validate_quantity_and_unit(sku, requested_qty, unit, db_path=db_path)
        if unit_check["status"] != "VALID":
            return {"status": unit_check["status"], "available": False, "message": unit_check["message"]}

    on_hand = float(row["on_hand_qty"])
    reserved = float(row["reserved_qty"])
    available_qty = round(on_hand - reserved, 2)

    if requested_qty <= 0 or not math.isfinite(requested_qty):
        return {"status": "INVALID_QUANTITY", "available": False, "message": "Requested quantity must be positive."}

    if available_qty < requested_qty:
        return {
            "status": "INSUFFICIENT_STOCK",
            "available": False,
            "sku": row["sku"],
            "product_name": row["product_name"],
            "warehouse_code": row["warehouse_code"],
            "warehouse_name": row["warehouse_name"],
            "requested_qty": requested_qty,
            "available_qty": available_qty,
            "on_hand_qty": on_hand,
            "reserved_qty": reserved,
            "unit": row["unit"],
            "message": (
                f"Insufficient stock for {row['product_name']} ({row['sku']}). "
                f"Requested {requested_qty:g} {row['unit']}, but only {available_qty:g} {row['unit']} available at {row['warehouse_name']}."
            ),
        }

    return {
        "status": "IN_STOCK",
        "available": True,
        "sku": row["sku"],
        "product_name": row["product_name"],
        "warehouse_code": row["warehouse_code"],
        "warehouse_name": row["warehouse_name"],
        "requested_qty": requested_qty,
        "available_qty": available_qty,
        "on_hand_qty": on_hand,
        "reserved_qty": reserved,
        "unit": row["unit"],
        "message": f"{available_qty:g} {row['unit']} available at {row['warehouse_name']}; sufficient for {requested_qty:g} {row['unit']}.",
    }


# ---------------------------------------------------------------------------
# 6. Pricing and Order-Total Calculation
# ---------------------------------------------------------------------------
def calculate_order_pricing(
    dealer_code: str,
    items: list[dict[str, Any]],
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Deterministically calculate line items, tier discounts, GST, and grand total."""
    if not items:
        return {"status": "INVALID", "message": "At least one line item is required for pricing."}

    conn = get_connection(db_path)
    try:
        d_row = conn.execute(
            "SELECT * FROM dealers WHERE UPPER(dealer_code) = ?",
            (dealer_code.strip().upper(),),
        ).fetchone()
        if not d_row:
            return {"status": "INVALID_DEALER", "message": f"Dealer '{dealer_code}' not found."}
        dealer = _row_to_dealer(d_row)
        discount_pct = TIER_DISCOUNT_PERCENT.get(dealer.tier, 0.0)

        validated_lines: list[OrderItemValidated] = []
        gross_subtotal = 0.0
        total_discount = 0.0
        total_tax = 0.0
        grand_total = 0.0

        for entry in items:
            sku = str(entry.get("sku", "")).strip().upper()
            qty = float(entry.get("quantity", 0))
            unit = str(entry.get("unit", "")).strip()

            p_row = conn.execute("SELECT * FROM products WHERE UPPER(sku) = ?", (sku,)).fetchone()
            if not p_row:
                return {"status": "INVALID_SKU", "message": f"SKU '{sku}' not found."}
            product = _row_to_product(p_row)

            v_res = validate_quantity_and_unit(product.sku, qty, unit or product.unit, db_path=db_path)
            if v_res["status"] != "VALID":
                return {"status": v_res["status"], "message": v_res["message"]}

            line_gross = round(product.unit_price_inr * qty, 2)
            line_disc = round(line_gross * (discount_pct / 100.0), 2)
            line_net = round(line_gross - line_disc, 2)
            line_tax = round(line_net * (product.gst_percent / 100.0), 2)
            line_total = round(line_net + line_tax, 2)

            gross_subtotal = round(gross_subtotal + line_gross, 2)
            total_discount = round(total_discount + line_disc, 2)
            total_tax = round(total_tax + line_tax, 2)
            grand_total = round(grand_total + line_total, 2)

            validated_lines.append(
                OrderItemValidated(
                    sku=product.sku,
                    product_name=product.name,
                    category=product.category,
                    quantity=qty,
                    unit=product.unit,
                    unit_price_inr=product.unit_price_inr,
                    discount_percent=discount_pct,
                    gst_percent=product.gst_percent,
                    line_subtotal_inr=line_net,
                    line_tax_inr=line_tax,
                    line_total_inr=line_total,
                )
            )
    finally:
        conn.close()

    available_credit = round(dealer.credit_limit_inr - dealer.credit_used_inr, 2)
    credit_ok = grand_total <= available_credit

    return {
        "status": "OK" if credit_ok else "CREDIT_LIMIT_EXCEEDED",
        "dealer_code": dealer.dealer_code,
        "dealer_tier": dealer.tier,
        "discount_percent": discount_pct,
        "items": [line.model_dump() for line in validated_lines],
        "subtotal_inr": gross_subtotal,
        "discount_inr": total_discount,
        "tax_inr": total_tax,
        "grand_total_inr": grand_total,
        "available_credit_inr": available_credit,
        "credit_ok": credit_ok,
        "message": (
            f"Order total is ₹{grand_total:,.2f} (after {discount_pct}% {dealer.tier} tier discount and GST)."
            if credit_ok
            else f"Order total ₹{grand_total:,.2f} exceeds available dealer credit of ₹{available_credit:,.2f}."
        ),
    }


# ---------------------------------------------------------------------------
# 7. Delivery Instruction Validation
# ---------------------------------------------------------------------------
def validate_delivery_instructions(
    dealer_code: str,
    delivery_location: str | None = None,
    delivery_date: str | None = None,
    priority: str = "standard",
    notes: str = "",
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Validate delivery location, requested date, and dispatch priority."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM dealers WHERE UPPER(dealer_code) = ?",
            (dealer_code.strip().upper(),),
        ).fetchone()
    finally:
        conn.close()

    if not row:
        return {"status": "INVALID_DEALER", "message": f"Dealer '{dealer_code}' not found."}

    dealer = _row_to_dealer(row)
    loc = (delivery_location or "").strip()
    if not loc or loc.lower() in {"default", "usual", "hub", "registered hub", "same"}:
        loc = dealer.delivery_hub

    if len(loc) < 5:
        return {
            "status": "NEEDS_CLARIFICATION",
            "message": "Please specify a valid delivery address or confirm the dealer's registered delivery hub.",
        }

    norm_priority = (priority or "standard").strip().lower()
    if norm_priority not in {"standard", "urgent", "scheduled"}:
        return {
            "status": "INVALID_PRIORITY",
            "message": "Delivery priority must be 'standard', 'urgent', or 'scheduled'.",
        }

    today = datetime.now(timezone.utc).date()
    if not delivery_date or delivery_date.strip().lower() in {"", "tomorrow", "next day"}:
        target_date = (today + timedelta(days=1)).strftime("%Y-%m-%d")
    elif delivery_date.strip().lower() == "today":
        target_date = today.strftime("%Y-%m-%d")
    else:
        try:
            parsed = datetime.strptime(delivery_date.strip(), "%Y-%m-%d").date()
            if parsed < today:
                return {
                    "status": "INVALID_DATE",
                    "message": f"Delivery date {delivery_date} cannot be in the past (today is {today.isoformat()}).",
                }
            target_date = parsed.strftime("%Y-%m-%d")
        except ValueError:
            return {
                "status": "INVALID_DATE",
                "message": f"Delivery date '{delivery_date}' must be in YYYY-MM-DD format (or 'today'/'tomorrow').",
            }

    return {
        "status": "VALID",
        "delivery_location": loc,
        "delivery_date": target_date,
        "priority": norm_priority,
        "notes": (notes or "").strip(),
        "message": f"Delivery validated for {loc} on {target_date} ({norm_priority} dispatch).",
    }


# ---------------------------------------------------------------------------
# 8. Order Preview & Spoken Read-Back Preparation
# ---------------------------------------------------------------------------
def prepare_order_preview(
    dealer_query: str,
    items: list[dict[str, Any]],
    delivery_location: str | None = None,
    delivery_date: str | None = None,
    priority: str = "standard",
    notes: str = "",
    idempotency_key: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> OrderPreviewResponse:
    """Run all deterministic validations and create a pending confirmation preview."""
    idem_key = (idempotency_key or f"IDEM-{uuid.uuid4().hex[:12].upper()}").strip()

    # Check if an existing confirmed order or pending draft already exists for this idempotency key
    conn = get_connection(db_path)
    try:
        existing_draft = conn.execute(
            "SELECT * FROM order_drafts WHERE idempotency_key = ?", (idem_key,)
        ).fetchone()
    finally:
        conn.close()

    if existing_draft:
        dealer_res = identify_dealer(existing_draft["dealer_code"], db_path=db_path)
        dealer_obj = Dealer(**dealer_res["dealer"]) if "dealer" in dealer_res else None
        parsed_items = [OrderItemValidated(**it) for it in json.loads(existing_draft["items_json"])]
        return OrderPreviewResponse(
            status="READY_FOR_CONFIRMATION",
            confirmation_token=existing_draft["confirmation_token"],
            idempotency_key=idem_key,
            dealer=dealer_obj,
            items=parsed_items,
            delivery_location=existing_draft["delivery_location"],
            delivery_date=existing_draft["delivery_date"],
            priority=existing_draft["priority"],
            notes=existing_draft["notes"],
            subtotal_inr=float(existing_draft["subtotal_inr"]),
            discount_inr=float(existing_draft["discount_inr"]),
            tax_inr=float(existing_draft["tax_inr"]),
            grand_total_inr=float(existing_draft["grand_total_inr"]),
            voice_readback_script=existing_draft["voice_readback_script"],
        )

    dealer_res = identify_dealer(dealer_query, db_path=db_path)
    if dealer_res["status"] in {"NEEDS_CLARIFICATION", "AMBIGUOUS"}:
        candidates = [c["business_name"] + f" ({c['dealer_code']})" for c in dealer_res.get("candidates", [])]
        q = dealer_res["message"] + (f" Candidates: {', '.join(candidates)}." if candidates else "")
        return OrderPreviewResponse(
            status="NEEDS_CLARIFICATION",
            idempotency_key=idem_key,
            clarification_questions=[q],
        )
    if dealer_res["status"] != "VALID":
        return OrderPreviewResponse(
            status="VALIDATION_ERROR",
            idempotency_key=idem_key,
            errors=[dealer_res["message"]],
        )

    dealer = Dealer(**dealer_res["dealer"])

    # Resolve & validate each line item
    resolved_items: list[dict[str, Any]] = []
    clarifications: list[str] = []
    errors: list[str] = []

    for req_item in items:
        sku_query = str(req_item.get("sku_query") or req_item.get("sku") or "").strip()
        qty = float(req_item.get("quantity", 0))
        unit = str(req_item.get("unit", "")).strip()

        sku_res = identify_product_sku(sku_query, db_path=db_path)
        if sku_res["status"] == "AMBIGUOUS":
            names = [f"{c['name']} ({c['sku']})" for c in sku_res.get("candidates", [])]
            clarifications.append(f"For '{sku_query}', which pack/SKU did you mean: {', '.join(names)}?")
            continue
        if sku_res["status"] != "RESOLVED":
            errors.append(sku_res["message"])
            continue

        product = ProductSKU(**sku_res["product"])
        chosen_unit = unit or product.unit

        val_res = validate_quantity_and_unit(product.sku, qty, chosen_unit, db_path=db_path)
        if val_res["status"] != "VALID":
            errors.append(val_res["message"])
            continue

        inv_res = check_inventory_availability(product.sku, qty, chosen_unit, db_path=db_path)
        if not inv_res["available"]:
            errors.append(inv_res["message"])
            continue

        resolved_items.append({"sku": product.sku, "quantity": qty, "unit": val_res["unit"]})

    if clarifications:
        return OrderPreviewResponse(
            status="NEEDS_CLARIFICATION",
            idempotency_key=idem_key,
            dealer=dealer,
            clarification_questions=clarifications,
        )

    if errors:
        return OrderPreviewResponse(
            status="VALIDATION_ERROR",
            idempotency_key=idem_key,
            dealer=dealer,
            errors=errors,
        )

    pricing = calculate_order_pricing(dealer.dealer_code, resolved_items, db_path=db_path)
    if pricing["status"] != "OK":
        return OrderPreviewResponse(
            status="VALIDATION_ERROR",
            idempotency_key=idem_key,
            dealer=dealer,
            errors=[pricing["message"]],
        )

    delivery = validate_delivery_instructions(
        dealer.dealer_code,
        delivery_location=delivery_location,
        delivery_date=delivery_date,
        priority=priority,
        notes=notes,
        db_path=db_path,
    )
    if delivery["status"] != "VALID":
        return OrderPreviewResponse(
            status="VALIDATION_ERROR" if delivery["status"] != "NEEDS_CLARIFICATION" else "NEEDS_CLARIFICATION",
            idempotency_key=idem_key,
            dealer=dealer,
            errors=[delivery["message"]] if delivery["status"] != "NEEDS_CLARIFICATION" else [],
            clarification_questions=[delivery["message"]] if delivery["status"] == "NEEDS_CLARIFICATION" else [],
        )

    validated_items = [OrderItemValidated(**it) for it in pricing["items"]]
    items_phrase = ", ".join(
        f"{int(it.quantity) if it.quantity == int(it.quantity) else it.quantity} {it.unit} of {it.product_name}"
        for it in validated_items
    )
    readback = (
        f"Order summary for {dealer.business_name} ({dealer.dealer_code}): "
        f"{items_phrase}. "
        f"Delivery to {delivery['delivery_location']} on {delivery['delivery_date']} via {delivery['priority']} dispatch. "
        f"Total payable including GST after {pricing['discount_percent']}% {dealer.tier} discount is "
        f"Rupees {pricing['grand_total_inr']:,.2f}. "
        f"Please confirm explicitly if I should place this order and reserve stock."
    )

    confirmation_token = f"CONF-{uuid.uuid4().hex[:10].upper()}"
    now = utc_now_iso()

    with db_transaction(db_path) as conn:
        conn.execute(
            """
            INSERT INTO order_drafts (
                confirmation_token, idempotency_key, dealer_code, items_json,
                delivery_location, delivery_date, priority, notes,
                subtotal_inr, discount_inr, tax_inr, grand_total_inr,
                voice_readback_script, status, created_at, is_synthetic
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING_CONFIRMATION', ?, 1)
            """,
            (
                confirmation_token,
                idem_key,
                dealer.dealer_code,
                json.dumps([it.model_dump() for it in validated_items]),
                delivery["delivery_location"],
                delivery["delivery_date"],
                delivery["priority"],
                delivery["notes"],
                pricing["subtotal_inr"],
                pricing["discount_inr"],
                pricing["tax_inr"],
                pricing["grand_total_inr"],
                readback,
                now,
            ),
        )
        _write_audit_log(
            conn,
            actor="ORDER_ORCHESTRATOR",
            action="PREPARE_ORDER_PREVIEW",
            entity_type="ORDER_DRAFT",
            entity_id=confirmation_token,
            idempotency_key=idem_key,
            status="PENDING_CONFIRMATION",
            details={
                "dealer_code": dealer.dealer_code,
                "grand_total_inr": pricing["grand_total_inr"],
                "item_count": len(validated_items),
            },
        )

    return OrderPreviewResponse(
        status="READY_FOR_CONFIRMATION",
        confirmation_token=confirmation_token,
        idempotency_key=idem_key,
        dealer=dealer,
        items=validated_items,
        delivery_location=delivery["delivery_location"],
        delivery_date=delivery["delivery_date"],
        priority=delivery["priority"],
        notes=delivery["notes"],
        subtotal_inr=pricing["subtotal_inr"],
        discount_inr=pricing["discount_inr"],
        tax_inr=pricing["tax_inr"],
        grand_total_inr=pricing["grand_total_inr"],
        voice_readback_script=readback,
    )


# ---------------------------------------------------------------------------
# 9. Confirmed Order Execution: Create Order -> Reserve Inventory -> Dispatch
# ---------------------------------------------------------------------------
def execute_confirmed_order(
    confirmation_token: str,
    dealer_confirmed: bool,
    confirmation_utterance: str = "",
    idempotency_key: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> OrderExecutionResponse:
    """Atomically create order, reserve inventory, and generate dispatch ONLY after explicit confirmation."""
    token = (confirmation_token or "").strip()
    if not token:
        return OrderExecutionResponse(
            status="FAILED",
            idempotency_key=idempotency_key or "",
            message="Missing confirmation_token.",
        )

    if not dealer_confirmed:
        return OrderExecutionResponse(
            status="CONFIRMATION_REQUIRED",
            idempotency_key=idempotency_key or token,
            message=(
                "Explicit dealer confirmation is required before order creation, "
                "inventory reservation, or dispatch generation."
            ),
        )

    with db_transaction(db_path) as conn:
        # 1. Check idempotency against existing orders
        existing_order = conn.execute(
            """
            SELECT o.*, d.dispatch_id, d.status AS dispatch_status
            FROM orders o
            LEFT JOIN dispatch_requests d ON d.order_id = o.order_id
            WHERE o.confirmation_token = ? OR (? IS NOT NULL AND o.idempotency_key = ?)
            """,
            (token, idempotency_key, idempotency_key),
        ).fetchone()

        if existing_order:
            item_rows = conn.execute(
                "SELECT * FROM order_items WHERE order_id = ?", (existing_order["order_id"],)
            ).fetchall()
            items_out = [
                OrderItemValidated(
                    sku=r["sku"],
                    product_name=r["product_name"],
                    category=r["category"],
                    quantity=float(r["quantity"]),
                    unit=r["unit"],
                    unit_price_inr=float(r["unit_price_inr"]),
                    discount_percent=float(r["discount_percent"]),
                    gst_percent=float(r["gst_percent"]),
                    line_subtotal_inr=float(r["line_subtotal_inr"]),
                    line_tax_inr=float(r["line_tax_inr"]),
                    line_total_inr=float(r["line_total_inr"]),
                )
                for r in item_rows
            ]
            _write_audit_log(
                conn,
                actor="ORDER_ORCHESTRATOR",
                action="DUPLICATE_ORDER_PREVENTED",
                entity_type="ORDER",
                entity_id=existing_order["order_id"],
                idempotency_key=existing_order["idempotency_key"],
                status="DUPLICATE_PREVENTED",
                details={"confirmation_token": token},
            )
            return OrderExecutionResponse(
                status="DUPLICATE_PREVENTED",
                order_id=existing_order["order_id"],
                dispatch_id=existing_order["dispatch_id"],
                idempotency_key=existing_order["idempotency_key"],
                dealer_code=existing_order["dealer_code"],
                dealer_name=existing_order["dealer_name"],
                grand_total_inr=float(existing_order["grand_total_inr"]),
                delivery_location=existing_order["delivery_location"],
                delivery_date=existing_order["delivery_date"],
                dispatch_status=existing_order["dispatch_status"],
                message=f"Idempotency protection: Order {existing_order['order_id']} was already confirmed and reserved.",
                items=items_out,
            )

        # 2. Load pending draft
        draft = conn.execute(
            "SELECT * FROM order_drafts WHERE confirmation_token = ?", (token,)
        ).fetchone()
        if not draft:
            return OrderExecutionResponse(
                status="FAILED",
                idempotency_key=idempotency_key or token,
                message=f"No pending order draft found for token '{token}'.",
            )

        dealer = conn.execute(
            "SELECT * FROM dealers WHERE dealer_code = ?", (draft["dealer_code"],)
        ).fetchone()
        if not dealer or dealer["status"] != "ACTIVE":
            return OrderExecutionResponse(
                status="FAILED",
                idempotency_key=draft["idempotency_key"],
                message="Dealer is missing or on HOLD; transaction aborted.",
            )

        available_credit = float(dealer["credit_limit_inr"]) - float(dealer["credit_used_inr"])
        if float(draft["grand_total_inr"]) > available_credit:
            return OrderExecutionResponse(
                status="FAILED",
                idempotency_key=draft["idempotency_key"],
                message="Insufficient dealer credit at confirmation time; transaction aborted.",
            )

        items_list = [OrderItemValidated(**it) for it in json.loads(draft["items_json"])]
        primary_warehouse = "WH-WEST-01"

        # 3. Re-check and reserve inventory atomically
        for idx, item in enumerate(items_list):
            inv = conn.execute("SELECT * FROM inventory WHERE sku = ?", (item.sku,)).fetchone()
            if not inv:
                raise ValueError(f"Inventory record missing for {item.sku}")
            if idx == 0:
                primary_warehouse = inv["warehouse_code"]
            avail = float(inv["on_hand_qty"]) - float(inv["reserved_qty"])
            if avail < item.quantity:
                conn.rollback()
                return OrderExecutionResponse(
                    status="FAILED",
                    idempotency_key=draft["idempotency_key"],
                    message=(
                        f"Insufficient available inventory for {item.product_name} ({item.sku}) at execution: "
                        f"requested {item.quantity:g}, available {avail:g}."
                    ),
                )
            conn.execute(
                "UPDATE inventory SET reserved_qty = reserved_qty + ?, updated_at = ? WHERE sku = ?",
                (item.quantity, utc_now_iso(), item.sku),
            )

        # 4. Create Order + Order Items + Update Dealer Credit Used
        now = utc_now_iso()
        order_id = f"ORD-{datetime.now(timezone.utc).strftime('%Y')}-{uuid.uuid4().hex[:6].upper()}"
        dispatch_id = f"DSP-{datetime.now(timezone.utc).strftime('%Y')}-{uuid.uuid4().hex[:6].upper()}"

        conn.execute(
            """
            INSERT INTO orders (
                order_id, confirmation_token, idempotency_key, dealer_code, dealer_name,
                delivery_location, delivery_date, priority, notes,
                subtotal_inr, discount_inr, tax_inr, grand_total_inr,
                status, confirmation_utterance, created_at, is_synthetic
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'CONFIRMED', ?, ?, 1)
            """,
            (
                order_id,
                token,
                draft["idempotency_key"],
                dealer["dealer_code"],
                dealer["business_name"],
                draft["delivery_location"],
                draft["delivery_date"],
                draft["priority"],
                draft["notes"],
                draft["subtotal_inr"],
                draft["discount_inr"],
                draft["tax_inr"],
                draft["grand_total_inr"],
                confirmation_utterance or "Explicitly confirmed by dealer",
                now,
            ),
        )

        for item in items_list:
            conn.execute(
                """
                INSERT INTO order_items (
                    order_id, sku, product_name, category, quantity, unit,
                    unit_price_inr, discount_percent, gst_percent,
                    line_subtotal_inr, line_tax_inr, line_total_inr
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    item.sku,
                    item.product_name,
                    item.category,
                    item.quantity,
                    item.unit,
                    item.unit_price_inr,
                    item.discount_percent,
                    item.gst_percent,
                    item.line_subtotal_inr,
                    item.line_tax_inr,
                    item.line_total_inr,
                ),
            )

        conn.execute(
            "UPDATE dealers SET credit_used_inr = credit_used_inr + ? WHERE dealer_code = ?",
            (draft["grand_total_inr"], dealer["dealer_code"]),
        )
        conn.execute(
            "UPDATE order_drafts SET status = 'CONFIRMED' WHERE confirmation_token = ?",
            (token,),
        )

        # 5. Generate Dispatch Request
        vehicle = WAREHOUSE_VEHICLES.get(primary_warehouse, "IN-AGRI-TR-1001 (8T Agri-Cargo)")
        conn.execute(
            """
            INSERT INTO dispatch_requests (
                dispatch_id, order_id, dealer_code, warehouse_code,
                delivery_location, target_dispatch_date, priority,
                assigned_vehicle, status, created_at, is_synthetic
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'SCHEDULED', ?, 1)
            """,
            (
                dispatch_id,
                order_id,
                dealer["dealer_code"],
                primary_warehouse,
                draft["delivery_location"],
                draft["delivery_date"],
                draft["priority"],
                vehicle,
                now,
            ),
        )

        # 6. Immutable Audit Logs
        _write_audit_log(
            conn,
            actor="ORDER_ORCHESTRATOR",
            action="CREATE_ORDER_RESERVE_STOCK_AND_DISPATCH",
            entity_type="ORDER",
            entity_id=order_id,
            idempotency_key=draft["idempotency_key"],
            status="CONFIRMED",
            details={
                "dispatch_id": dispatch_id,
                "dealer_code": dealer["dealer_code"],
                "grand_total_inr": float(draft["grand_total_inr"]),
                "reserved_items": [{"sku": it.sku, "qty": it.quantity} for it in items_list],
                "confirmation_utterance": confirmation_utterance,
            },
        )

        return OrderExecutionResponse(
            status="CONFIRMED",
            order_id=order_id,
            dispatch_id=dispatch_id,
            idempotency_key=draft["idempotency_key"],
            dealer_code=dealer["dealer_code"],
            dealer_name=dealer["business_name"],
            grand_total_inr=float(draft["grand_total_inr"]),
            delivery_location=draft["delivery_location"],
            delivery_date=draft["delivery_date"],
            dispatch_status="SCHEDULED",
            message=(
                f"Order {order_id} confirmed for {dealer['business_name']}. "
                f"Inventory reserved and dispatch request {dispatch_id} scheduled for {draft['delivery_date']}."
            ),
            items=items_list,
        )


# ---------------------------------------------------------------------------
# Read Queries & ROI Calculator
# ---------------------------------------------------------------------------
def list_dealers(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM dealers ORDER BY dealer_code").fetchall()
        return [_row_to_dealer(r).model_dump() for r in rows]
    finally:
        conn.close()


def list_inventory(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT i.*, p.name AS product_name, p.category, p.brand
            FROM inventory i
            JOIN products p ON p.sku = i.sku
            ORDER BY p.category, i.sku
            """
        ).fetchall()
        out = []
        for r in rows:
            on_hand = float(r["on_hand_qty"])
            reserved = float(r["reserved_qty"])
            avail = round(on_hand - reserved, 2)
            out.append(
                {
                    "sku": r["sku"],
                    "product_name": r["product_name"],
                    "category": r["category"],
                    "brand": r["brand"],
                    "warehouse_code": r["warehouse_code"],
                    "warehouse_name": r["warehouse_name"],
                    "on_hand_qty": on_hand,
                    "reserved_qty": reserved,
                    "available_qty": avail,
                    "reorder_level": float(r["reorder_level"]),
                    "low_stock": avail <= float(r["reorder_level"]),
                    "unit": r["unit"],
                    "updated_at": r["updated_at"],
                    "is_synthetic": bool(r["is_synthetic"]),
                }
            )
        return out
    finally:
        conn.close()


def list_orders(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        orders = conn.execute(
            """
            SELECT o.*, d.dispatch_id, d.status AS dispatch_status, d.assigned_vehicle, d.warehouse_code
            FROM orders o
            LEFT JOIN dispatch_requests d ON d.order_id = o.order_id
            ORDER BY o.created_at DESC
            """
        ).fetchall()
        result = []
        for o in orders:
            items = conn.execute("SELECT * FROM order_items WHERE order_id = ?", (o["order_id"],)).fetchall()
            row_dict = dict(o)
            row_dict["is_synthetic"] = bool(o["is_synthetic"])
            row_dict["items"] = [dict(it) for it in items]
            result.append(row_dict)
        return result
    finally:
        conn.close()


def list_audit_logs(limit: int = 100, db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["details"] = json.loads(r["details_json"])
            d["is_synthetic"] = bool(r["is_synthetic"])
            out.append(d)
        return out
    finally:
        conn.close()


def compute_roi(roi_in: RoiInput) -> RoiOutput:
    annual_orders = int(round(roi_in.orders_per_day * roi_in.working_days_per_year))
    annual_manual_hours = round((annual_orders * roi_in.manual_minutes_per_order) / 60.0, 2)
    annual_assisted_hours = round((annual_orders * roi_in.assisted_minutes_per_order) / 60.0, 2)
    estimated_hours_saved = round(annual_manual_hours - annual_assisted_hours, 2)
    savings_pct = (
        round((estimated_hours_saved / annual_manual_hours) * 100.0, 2)
        if annual_manual_hours > 0
        else 0.0
    )
    return RoiOutput(
        annual_orders=annual_orders,
        annual_manual_hours=annual_manual_hours,
        annual_assisted_hours=annual_assisted_hours,
        estimated_hours_saved=estimated_hours_saved,
        estimated_time_savings_percent=savings_pct,
    )
