from __future__ import annotations

import threading
from decimal import Decimal
from pathlib import Path

import pytest

from app.services.analytics_service import (
    compute_descriptive_analytics,
    evaluate_forecasting_readiness,
)
from app.services.dealer_service import identify_dealer
from app.services.domain_service import (
    list_crop_calendars,
    list_crops_with_profiles,
    list_districts,
    list_languages,
    list_states,
)
from app.services.inventory_service import check_stock_for_distributor, record_inventory_movement
from app.services.order_service import (
    approve_or_reject_order,
    cancel_order,
    validate_and_stage_order,
    validate_state_transition,
)
from app.services.pricing_service import calculate_order_quote
from app.services.product_resolution_service import (
    resolve_product_phrase,
    validate_quantity_and_unit,
)


def test_india_market_and_agricultural_domain_configuration(temp_db: Path) -> None:
    langs = list_languages(temp_db)
    assert {l["code"] for l in langs} == {"en-IN", "hi-IN", "te-IN", "ta-IN", "mr-IN"}

    states = list_states(temp_db)
    assert {s["code"] for s in states} == {"TN", "AP", "MH", "MP", "UP"}

    districts = list_districts(db_path=temp_db)
    assert len(districts) >= 15
    assert all(d["district_stats_status"] == "UNAVAILABLE" for d in districts)

    crops_data = list_crops_with_profiles(db_path=temp_db)
    assert {c["code"] for c in crops_data["crops"]} == {"RICE", "WHEAT", "COTTON", "CHILLI", "BANANA"}
    profiles = {(p["state_code"], p["crop_code"]): p for p in crops_data["state_crop_profiles"]}
    assert profiles[("TN", "WHEAT")]["significance_level"] == "NEGLIGIBLE"
    assert profiles[("TN", "WHEAT")]["is_supported"] == 0
    assert profiles[("UP", "WHEAT")]["significance_level"] == "MAJOR"
    assert profiles[("AP", "CHILLI")]["significance_level"] == "MAJOR"

    cals = list_crop_calendars(db_path=temp_db)
    assert len(cals) >= 10


def test_multilingual_product_resolution_and_failure_guards(temp_db: Path) -> None:
    # 5 languages resolve to canonical FERT-UREA-45
    for lang, phrase in [
        ("en-IN", "urea"),
        ("te-IN", "యూరియా"),
        ("ta-IN", "யூரியா"),
        ("hi-IN", "यूरिया"),
        ("mr-IN", "युरिया"),
    ]:
        res = resolve_product_phrase(phrase, language_code=lang, db_path=temp_db)
        assert res["status"] == "RESOLVED", f"Failed for {lang}: {res}"
        assert res["sku"] == "FERT-UREA-45"

    # Ambiguity in Marathi & English
    mr_amb = resolve_product_phrase("बुरशीनाशक", language_code="mr-IN", db_path=temp_db)
    assert mr_amb["status"] == "AMBIGUOUS"
    assert {c["sku"] for c in mr_amb["candidates"]} == {"CROP-FUNG-500", "CROP-FUNG-1L"}

    # Product not found
    nf = resolve_product_phrase("nonexistent chemical xyz", db_path=temp_db)
    assert nf["status"] == "NOT_FOUND"

    # Invalid pack size/unit & fractional quantity
    bad_unit = validate_quantity_and_unit("FERT-UREA-45", 10, "bottles", db_path=temp_db)
    assert bad_unit["status"] == "INVALID_PACK_UNIT"
    bad_qty = validate_quantity_and_unit("FERT-UREA-45", 10.5, "bags", db_path=temp_db)
    assert bad_qty["status"] == "INVALID_QUANTITY"

    # Inactive & HOLD dealers
    assert identify_dealer("DLR-109", distributor_id="DIST-NORTH-01", db_path=temp_db)["status"] == "DEALER_INACTIVE"
    assert identify_dealer("DLR-106", distributor_id="DIST-SOUTH-01", db_path=temp_db)["status"] == "DEALER_ON_HOLD"

    # Missing price configuration on DIST-NORTH-01 for OTHER-BANANA-KIT
    missing_price = calculate_order_quote(
        distributor_id="DIST-NORTH-01",
        dealer_code="DLR-108",
        items=[{"sku": "OTHER-BANANA-KIT", "quantity": 5}],
        db_path=temp_db,
    )
    assert missing_price["status"] == "PRICE_CONFIG_MISSING"
    assert "OTHER-BANANA-KIT" in missing_price["missing_skus"]


def test_decimal_pricing_and_state_machine_and_concurrency(temp_db: Path) -> None:
    # Decimal pricing: DLR-101 Gold (3% off) on 10 Urea @ 266.50 + 5% GST
    q = calculate_order_quote(
        distributor_id="DIST-WEST-01",
        dealer_code="DLR-101",
        items=[{"sku": "FERT-UREA-45", "quantity": 10}],
        db_path=temp_db,
    )
    assert q["status"] == "OK"
    assert Decimal(q["subtotal_inr"]) == Decimal("2665.00")
    assert Decimal(q["discount_inr"]) == Decimal("79.95")
    assert Decimal(q["tax_inr"]) == Decimal("129.25")
    assert Decimal(q["grand_total_inr"]) == Decimal("2714.30")

    # State machine transition guard
    validate_state_transition("PENDING_APPROVAL", "APPROVED")
    with pytest.raises(ValueError):
        validate_state_transition("FULFILLED", "CANCELLED")

    # Inventory concurrency test: 2 orders both request 80 bags of FERT-NPK-19 (only 90 available on DIST-WEST-01)
    o1 = validate_and_stage_order(
        distributor_id="DIST-WEST-01",
        dealer_query="DLR-101",
        items=[{"sku_query": "FERT-NPK-19", "quantity": 80, "unit": "bags"}],
        idempotency_key="CONC-1",
        db_path=temp_db,
    )["order"]["order_id"]
    o2 = validate_and_stage_order(
        distributor_id="DIST-WEST-01",
        dealer_query="DLR-102",
        items=[{"sku_query": "FERT-NPK-19", "quantity": 80, "unit": "bags"}],
        idempotency_key="CONC-2",
        db_path=temp_db,
    )["order"]["order_id"]

    results: list[str] = []

    def _approve(oid: str) -> None:
        try:
            approve_or_reject_order(
                order_id=oid,
                distributor_id="DIST-WEST-01",
                decision="APPROVED",
                notes="Concurrent test",
                approver_user_id="USR-WEST-MGR",
                approver_role="DISTRIBUTOR_MANAGER",
                db_path=temp_db,
            )
            results.append("OK")
        except ValueError:
            results.append("BLOCKED")

    t1 = threading.Thread(target=_approve, args=(o1,))
    t2 = threading.Thread(target=_approve, args=(o2,))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert sorted(results) == ["BLOCKED", "OK"]
    stock = check_stock_for_distributor(distributor_id="DIST-WEST-01", sku="FERT-NPK-19", requested_qty=1, db_path=temp_db)
    assert stock["available_qty"] == 10.0

    # Cancel approved order releases reserved stock back to 90.0
    winner = o1 if results[0] == "OK" else o2
    try:
        cancel_order(
            order_id=winner,
            distributor_id="DIST-WEST-01",
            reason="Release test",
            actor_user_id="USR-WEST-MGR",
            actor_role="DISTRIBUTOR_MANAGER",
            db_path=temp_db,
        )
    except ValueError:
        other = o2 if winner == o1 else o1
        cancel_order(
            order_id=other,
            distributor_id="DIST-WEST-01",
            reason="Release test",
            actor_user_id="USR-WEST-MGR",
            actor_role="DISTRIBUTOR_MANAGER",
            db_path=temp_db,
        )
    stock_after = check_stock_for_distributor(distributor_id="DIST-WEST-01", sku="FERT-NPK-19", requested_qty=1, db_path=temp_db)
    assert stock_after["available_qty"] == 90.0

    # Record goods receipt
    mov = record_inventory_movement(
        distributor_id="DIST-WEST-01",
        sku="FERT-NPK-19",
        warehouse_code="WH-MH-NSK",
        movement_type="GOODS_RECEIVED",
        quantity=10.0,
        batch_no="B-NK-2601",
        notes="Replenished",
        actor_user_id="USR-WEST-MGR",
        actor_role="DISTRIBUTOR_MANAGER",
        db_path=temp_db,
    )
    assert float(mov["available_qty"]) == 100.0


def test_analytics_and_forecasting_readiness(temp_db: Path) -> None:
    desc = compute_descriptive_analytics(distributor_id="DIST-WEST-01", db_path=temp_db)
    assert desc["kpis"]["total_orders"] >= 2

    insuff = evaluate_forecasting_readiness(distributor_id="DIST-WEST-01", db_path=temp_db)
    assert insuff["status"] == "INSUFFICIENT_HISTORY"
    assert insuff["is_production_forecast"] is False

    eval_res = evaluate_forecasting_readiness(series=[10, 12, 11, 14, 15, 13, 16, 18, 17, 20, 19, 22])
    assert eval_res["status"] == "BASELINE_EVALUATED"
    assert "naive_persistence" in eval_res["models"]
    assert "moving_average_3" in eval_res["models"]
    assert "wape_pct" in eval_res["models"]["moving_average_3"]
