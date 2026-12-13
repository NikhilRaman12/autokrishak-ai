from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from app.config import DEFAULT_DB_PATH
from app.db.connection import db_transaction, get_connection, utc_now_iso
from app.services.audit_service import record_audit_event

TIER_DISCOUNT_PERCENT: dict[str, Decimal] = {
    "Gold": Decimal("3.00"),
    "Silver": Decimal("1.50"),
    "Standard": Decimal("0.00"),
}

TWO_PLACES = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def list_product_prices(
    *,
    distributor_id: str,
    sku: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        where = ["pp.distributor_id = ?", "pp.is_active = 1"]
        params: list[Any] = [distributor_id]
        if sku:
            where.append("pp.sku = ?")
            params.append(sku.upper())
        rows = conn.execute(
            f"""
            SELECT pp.*, p.name AS product_name, p.unit, pl.name AS price_list_name
            FROM product_prices pp
            JOIN products p ON p.sku = pp.sku
            JOIN price_lists pl ON pl.id = pp.price_list_id
            WHERE {' AND '.join(where)}
            ORDER BY pp.sku
            """,
            params,
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_price_history(
    *,
    distributor_id: str,
    sku: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        where = ["distributor_id = ?"]
        params: list[Any] = [distributor_id]
        if sku:
            where.append("sku = ?")
            params.append(sku.upper())
        rows = conn.execute(
            f"SELECT * FROM price_history WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT 100",
            params,
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def update_product_price(
    *,
    distributor_id: str,
    sku: str,
    unit_price_inr: float,
    discount_percent: float,
    tax_percent: float,
    reason: str,
    actor_user_id: str,
    actor_role: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    now = utc_now_iso()
    today = date.today().isoformat()
    new_price = str(_q2(Decimal(str(unit_price_inr))))
    new_disc = str(_q2(Decimal(str(discount_percent))))
    new_tax = str(_q2(Decimal(str(tax_percent))))

    with db_transaction(db_path) as conn:
        pl = conn.execute(
            "SELECT id FROM price_lists WHERE distributor_id = ? AND is_active = 1 LIMIT 1",
            (distributor_id,),
        ).fetchone()
        if not pl:
            raise ValueError(f"No active price list found for distributor '{distributor_id}'.")

        existing = conn.execute(
            "SELECT * FROM product_prices WHERE price_list_id = ? AND sku = ? AND is_active = 1",
            (pl["id"], sku.upper()),
        ).fetchone()
        old_price = existing["unit_price_inr"] if existing else None
        if existing:
            conn.execute(
                """
                UPDATE product_prices
                SET unit_price_inr = ?, discount_percent = ?, tax_percent = ?, provenance = 'USER_ENTERED'
                WHERE id = ?
                """,
                (new_price, new_disc, new_tax, existing["id"]),
            )
        else:
            conn.execute(
                """
                INSERT INTO product_prices (
                    price_list_id, distributor_id, sku, unit_price_inr, discount_percent,
                    tax_percent, effective_from, effective_to, is_active, provenance
                ) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 1, 'USER_ENTERED')
                """,
                (pl["id"], distributor_id, sku.upper(), new_price, new_disc, new_tax, today),
            )

        conn.execute(
            """
            INSERT INTO price_history (distributor_id, sku, old_price_inr, new_price_inr, changed_by, reason, changed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (distributor_id, sku.upper(), old_price, new_price, actor_user_id, reason, now),
        )
        record_audit_event(
            conn,
            action="UPDATE_PRODUCT_PRICE",
            entity_type="PRODUCT_PRICE",
            entity_id=f"{distributor_id}:{sku.upper()}",
            status="UPDATED",
            distributor_id=distributor_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            details={"old_price_inr": old_price, "new_price_inr": new_price, "reason": reason},
            provenance="USER_ENTERED",
        )
        refreshed = conn.execute(
            "SELECT * FROM product_prices WHERE price_list_id = ? AND sku = ? AND is_active = 1",
            (pl["id"], sku.upper()),
        ).fetchone()
        return dict(refreshed)


def calculate_order_quote(
    *,
    distributor_id: str,
    dealer_code: str,
    items: list[dict[str, Any]],
    as_of_date: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Deterministic Decimal-only pricing engine. Never lets an LLM compute totals."""
    if not items:
        return {"status": "INVALID", "message": "At least one line item is required for pricing."}

    check_date = as_of_date or date.today().isoformat()
    conn = get_connection(db_path)
    try:
        dealer = conn.execute(
            "SELECT * FROM dealers WHERE dealer_code = ? AND distributor_id = ? AND deleted_at IS NULL",
            (dealer_code.upper(), distributor_id),
        ).fetchone()
        if not dealer:
            return {"status": "INVALID_DEALER", "message": f"Dealer '{dealer_code}' not found for distributor '{distributor_id}'."}

        tier_discount = TIER_DISCOUNT_PERCENT.get(dealer["tier"], Decimal("0.00"))
        gross_subtotal = Decimal("0.00")
        total_discount = Decimal("0.00")
        total_tax = Decimal("0.00")
        grand_total = Decimal("0.00")
        priced_lines: list[dict[str, Any]] = []
        missing_prices: list[str] = []

        for entry in items:
            sku = str(entry["sku"]).upper()
            qty_dec = Decimal(str(entry.get("allocated_qty", entry.get("quantity", 0))))
            prod = conn.execute("SELECT * FROM products WHERE sku = ? AND is_active = 1", (sku,)).fetchone()
            if not prod:
                return {"status": "INVALID_SKU", "message": f"Active SKU '{sku}' not found."}

            price_row = conn.execute(
                """
                SELECT pp.*
                FROM product_prices pp
                JOIN price_lists pl ON pl.id = pp.price_list_id
                WHERE pp.distributor_id = ?
                  AND pp.sku = ?
                  AND pp.is_active = 1
                  AND pl.is_active = 1
                  AND pp.effective_from <= ?
                  AND (pp.effective_to IS NULL OR pp.effective_to >= ?)
                ORDER BY pp.effective_from DESC
                LIMIT 1
                """,
                (distributor_id, sku, check_date, check_date),
            ).fetchone()
            if not price_row:
                missing_prices.append(sku)
                continue

            unit_price = Decimal(str(price_row["unit_price_inr"]))
            sku_discount = Decimal(str(price_row["discount_percent"]))
            effective_discount_pct = _q2(tier_discount + sku_discount)
            tax_pct = Decimal(str(price_row["tax_percent"]))

            line_gross = _q2(unit_price * qty_dec)
            line_disc = _q2(line_gross * effective_discount_pct / Decimal("100"))
            line_net = _q2(line_gross - line_disc)
            line_tax = _q2(line_net * tax_pct / Decimal("100"))
            line_total = _q2(line_net + line_tax)

            gross_subtotal = _q2(gross_subtotal + line_gross)
            total_discount = _q2(total_discount + line_disc)
            total_tax = _q2(total_tax + line_tax)
            grand_total = _q2(grand_total + line_total)

            priced_lines.append(
                {
                    "sku": sku,
                    "product_name": prod["name"],
                    "category": prod["category"],
                    "requested_qty": float(entry.get("requested_qty", entry.get("quantity", 0))),
                    "allocated_qty": float(qty_dec),
                    "backorder_qty": float(entry.get("backorder_qty", 0.0)),
                    "unit": prod["unit"],
                    "unit_price_inr": str(unit_price),
                    "discount_percent": str(effective_discount_pct),
                    "gst_percent": str(tax_pct),
                    "line_subtotal_inr": str(line_net),
                    "line_tax_inr": str(line_tax),
                    "line_total_inr": str(line_total),
                    "resolution_confidence": float(entry.get("resolution_confidence", 1.0)),
                    "matched_alias": str(entry.get("matched_alias", "")),
                }
            )

        if missing_prices:
            return {
                "status": "PRICE_CONFIG_MISSING",
                "missing_skus": missing_prices,
                "message": f"Price configuration missing for SKU(s): {', '.join(missing_prices)} on distributor '{distributor_id}'.",
            }

        credit_limit = Decimal(str(dealer["credit_limit_inr"]))
        credit_used = Decimal(str(dealer["credit_used_inr"]))
        available_credit = _q2(credit_limit - credit_used)
        credit_ok = grand_total <= available_credit

        return {
            "status": "OK" if credit_ok else "CREDIT_LIMIT_EXCEEDED",
            "dealer_code": dealer["dealer_code"],
            "dealer_tier": dealer["tier"],
            "payment_terms": dealer["payment_terms"],
            "items": priced_lines,
            "subtotal_inr": str(gross_subtotal),
            "discount_inr": str(total_discount),
            "tax_inr": str(total_tax),
            "grand_total_inr": str(grand_total),
            "available_credit_inr": str(available_credit),
            "credit_ok": credit_ok,
            "message": (
                f"Authoritative quote: ₹{grand_total:,.2f} (after {tier_discount}% tier discount and GST)."
                if credit_ok
                else f"Order total ₹{grand_total:,.2f} exceeds available dealer credit ₹{available_credit:,.2f}."
            ),
        }
    finally:
        conn.close()
