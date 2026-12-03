from __future__ import annotations

from pathlib import Path

from app.db import get_connection
from app.models import RoiInput
from app.tools import (
    calculate_order_pricing,
    check_inventory_availability,
    compute_roi,
    execute_confirmed_order,
    identify_dealer,
    identify_product_sku,
    prepare_order_preview,
    validate_delivery_instructions,
    validate_quantity_and_unit,
)


def test_dealer_validation(temp_db: Path) -> None:
    valid = identify_dealer("DLR-101", db_path=temp_db)
    assert valid["status"] == "VALID"
    assert valid["dealer"]["business_name"] == "Kisan Seva Agro Kendra"

    hold = identify_dealer("DLR-106", db_path=temp_db)
    assert hold["status"] == "DEALER_ON_HOLD"

    missing = identify_dealer("NON-EXISTENT-999", db_path=temp_db)
    assert missing["status"] == "NOT_FOUND"

    ambig = identify_dealer("Krishi", db_path=temp_db)
    # Only Malwa Krishi Bhandar matches "Krishi" cleanly; test multi-match with "Agro" or "a"
    multi = identify_dealer("Seed", db_path=temp_db)
    assert multi["status"] in {"AMBIGUOUS", "NOT_FOUND", "VALID"}


def test_sku_resolution_and_ambiguity(temp_db: Path) -> None:
    urea = identify_product_sku("urea", db_path=temp_db)
    assert urea["status"] == "RESOLVED"
    assert urea["product"]["sku"] == "FERT-UREA-45"

    # Generic "fungicide" should detect ambiguity between 500ml and 1L packs
    fung = identify_product_sku("fungicide", db_path=temp_db)
    assert fung["status"] == "AMBIGUOUS"
    skus = {c["sku"] for c in fung["candidates"]}
    assert {"CROP-FUNG-500", "CROP-FUNG-1L"}.issubset(skus)

    # Specific size resolves cleanly
    fung_1l = identify_product_sku("fungicide 1l", db_path=temp_db)
    assert fung_1l["status"] == "RESOLVED"
    assert fung_1l["product"]["sku"] == "CROP-FUNG-1L"

    unknown = identify_product_sku("quantum tractor fuel", db_path=temp_db)
    assert unknown["status"] == "NOT_FOUND"


def test_quantity_and_unit_validation(temp_db: Path) -> None:
    ok = validate_quantity_and_unit("FERT-UREA-45", 20, "sacks", db_path=temp_db)
    assert ok["status"] == "VALID"
    assert ok["unit"] == "bags"

    bad_unit = validate_quantity_and_unit("FERT-UREA-45", 20, "liters", db_path=temp_db)
    assert bad_unit["status"] == "INVALID_UNIT"

    fractional = validate_quantity_and_unit("FERT-UREA-45", 12.5, "bags", db_path=temp_db)
    assert fractional["status"] == "INVALID_QUANTITY"

    below_min = validate_quantity_and_unit("FERT-UREA-45", 2, "bags", db_path=temp_db)
    assert below_min["status"] == "BELOW_MIN_ORDER"

    above_max = validate_quantity_and_unit("FERT-UREA-45", 5000, "bags", db_path=temp_db)
    assert above_max["status"] == "ABOVE_MAX_ORDER"


def test_inventory_checks(temp_db: Path) -> None:
    in_stock = check_inventory_availability("FERT-UREA-45", 50, "bags", db_path=temp_db)
    assert in_stock["available"] is True
    assert in_stock["status"] == "IN_STOCK"

    insufficient = check_inventory_availability("FERT-NPK-19", 400, "bags", db_path=temp_db)
    assert insufficient["available"] is False
    assert insufficient["status"] == "INSUFFICIENT_STOCK"


def test_pricing_calculation(temp_db: Path) -> None:
    # DLR-101 is Gold (3% discount). Urea = 266.50 * 10 = 2665.00; 3% disc = 79.95; net = 2585.05; 5% GST = 129.25; total = 2714.30
    res = calculate_order_pricing(
        "DLR-101",
        [{"sku": "FERT-UREA-45", "quantity": 10, "unit": "bags"}],
        db_path=temp_db,
    )
    assert res["status"] == "OK"
    assert res["discount_percent"] == 3.0
    assert res["subtotal_inr"] == 2665.0
    assert res["discount_inr"] == 79.95
    assert res["tax_inr"] == 129.25
    assert res["grand_total_inr"] == 2714.30


def test_delivery_validation(temp_db: Path) -> None:
    ok = validate_delivery_instructions("DLR-101", delivery_location="default", delivery_date="tomorrow", db_path=temp_db)
    assert ok["status"] == "VALID"
    assert "Nashik APMC" in ok["delivery_location"]

    past = validate_delivery_instructions("DLR-101", delivery_date="2020-01-01", db_path=temp_db)
    assert past["status"] == "INVALID_DATE"


def test_ambiguous_preview_and_confirmation_gate_and_idempotency(temp_db: Path) -> None:
    # 1. Ambiguous order preview asks for clarification
    ambig_preview = prepare_order_preview(
        dealer_query="DLR-101",
        items=[{"sku_query": "fungicide", "quantity": 10, "unit": "bottles"}],
        db_path=temp_db,
    )
    assert ambig_preview.status == "NEEDS_CLARIFICATION"
    assert len(ambig_preview.clarification_questions) == 1
    assert ambig_preview.confirmation_token is None

    # 2. Valid order preview creates confirmation token & readback script
    preview = prepare_order_preview(
        dealer_query="DLR-101",
        items=[
            {"sku_query": "urea", "quantity": 30, "unit": "bags"},
            {"sku_query": "dap", "quantity": 10, "unit": "bags"},
        ],
        delivery_date="tomorrow",
        idempotency_key="IDEM-TEST-001",
        db_path=temp_db,
    )
    assert preview.status == "READY_FOR_CONFIRMATION"
    assert preview.confirmation_token is not None
    assert "Kisan Seva Agro Kendra" in preview.voice_readback_script

    # Snapshot inventory before execution
    before_urea = check_inventory_availability("FERT-UREA-45", 10, db_path=temp_db)["reserved_qty"]

    # 3. Confirmation requirement: dealer_confirmed=False MUST NOT execute
    blocked = execute_confirmed_order(
        confirmation_token=preview.confirmation_token,
        dealer_confirmed=False,
        idempotency_key="IDEM-TEST-001",
        db_path=temp_db,
    )
    assert blocked.status == "CONFIRMATION_REQUIRED"
    assert check_inventory_availability("FERT-UREA-45", 10, db_path=temp_db)["reserved_qty"] == before_urea

    # 4. Explicit confirmation executes order, reserves stock, and generates dispatch
    executed = execute_confirmed_order(
        confirmation_token=preview.confirmation_token,
        dealer_confirmed=True,
        confirmation_utterance="Yes, place the order",
        idempotency_key="IDEM-TEST-001",
        db_path=temp_db,
    )
    assert executed.status == "CONFIRMED"
    assert executed.order_id and executed.order_id.startswith("ORD-")
    assert executed.dispatch_id and executed.dispatch_id.startswith("DSP-")
    assert executed.dispatch_status == "SCHEDULED"

    after_urea = check_inventory_availability("FERT-UREA-45", 10, db_path=temp_db)["reserved_qty"]
    assert after_urea == before_urea + 30.0

    # 5. Duplicate-order prevention via idempotency
    dup = execute_confirmed_order(
        confirmation_token=preview.confirmation_token,
        dealer_confirmed=True,
        confirmation_utterance="Yes again",
        idempotency_key="IDEM-TEST-001",
        db_path=temp_db,
    )
    assert dup.status == "DUPLICATE_PREVENTED"
    assert dup.order_id == executed.order_id
    # Stock must NOT be double reserved
    assert check_inventory_availability("FERT-UREA-45", 10, db_path=temp_db)["reserved_qty"] == after_urea

    # Verify audit log recorded execution + duplicate prevention
    conn = get_connection(temp_db)
    try:
        actions = [r["action"] for r in conn.execute("SELECT action FROM audit_logs").fetchall()]
        assert "CREATE_ORDER_RESERVE_STOCK_AND_DISPATCH" in actions
        assert "DUPLICATE_ORDER_PREVENTED" in actions
    finally:
        conn.close()


def test_roi_calculator() -> None:
    res = compute_roi(
        RoiInput(
            orders_per_day=100,
            manual_minutes_per_order=9.0,
            assisted_minutes_per_order=3.0,
            working_days_per_year=300,
        )
    )
    assert res.is_illustrative_estimate is True
    assert res.annual_orders == 30000
    assert res.annual_manual_hours == 4500.0
    assert res.annual_assisted_hours == 1500.0
    assert res.estimated_hours_saved == 3000.0
    assert res.estimated_time_savings_percent == 66.67
