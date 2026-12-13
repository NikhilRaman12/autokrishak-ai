from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.main import create_app
from app.services import gemini_service
from app.services.inventory_service import check_stock_for_distributor


def _login(client: TestClient, username: str) -> str:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": "DemoPass@2026"})
    assert r.status_code == 200
    return r.json()["data"]["access_token"]


def test_scenario_a_telugu_order_and_scenario_d_tamil_duplicate(temp_db: Path) -> None:
    app = create_app(db_path=temp_db)
    with TestClient(app) as client:
        south_tok = _login(client, "south.manager")
        headers = {"Authorization": f"Bearer {south_tok}"}

        # Scenario A — Successful Telugu Order
        res_a = client.post(
            "/api/v1/conversations/turn",
            headers=headers,
            json={
                "utterance": "DLR-104 యూరియా 20 బస్తాలు మరియు DAP 10 బస్తాలు పంపించండి.",
                "ui_language": "en-IN",
                "state_code": "AP",
                "idempotency_key": "IDEM-SCEN-A-TE",
            },
        )
        assert res_a.status_code == 200
        data_a = res_a.json()["data"]
        assert data_a["detected_language"] == "te-IN"
        assert data_a["status"] == "PENDING_APPROVAL"
        assert "ఆర్డర్ సారాంశం" in data_a["readback_script"]
        assert {it["sku"] for it in data_a["order"]["items"]} == {"FERT-UREA-45", "FERT-DAP-50"}

        # Explicit approval commits order
        app_a = client.post(
            f"/api/v1/orders/{data_a['order']['order_id']}/approve",
            headers=headers,
            json={"decision": "APPROVED", "notes": "Telugu order approved"},
        )
        assert app_a.status_code == 200
        assert app_a.json()["data"]["order"]["status"] == "CONFIRMED"

        # Scenario D — Tamil Duplicate Protection
        tamil_payload = {
            "utterance": "DLR-107 யூரியா 20 மூட்டைகள் அனுப்புங்கள்",
            "ui_language": "en-IN",
            "state_code": "TN",
            "idempotency_key": "IDEM-SCEN-D-TA",
        }
        first = client.post("/api/v1/conversations/turn", headers=headers, json=tamil_payload).json()["data"]
        assert first["detected_language"] == "ta-IN"
        assert first["status"] == "PENDING_APPROVAL"
        order_ref = first["order"]["order_ref"]

        repeat = client.post("/api/v1/conversations/turn", headers=headers, json=tamil_payload).json()["data"]
        assert repeat["status"] == "DUPLICATE_PREVENTED"
        assert repeat["order"]["order_ref"] == order_ref


def test_scenario_b_marathi_ambiguity_and_scenario_e_english_approval_audit(temp_db: Path) -> None:
    app = create_app(db_path=temp_db)
    with TestClient(app) as client:
        west_tok = _login(client, "west.manager")
        headers = {"Authorization": f"Bearer {west_tok}"}

        # Scenario B — Marathi Ambiguity
        t1 = client.post(
            "/api/v1/conversations/turn",
            headers=headers,
            json={
                "utterance": "DLR-101 बुरशीनाशक 10 बाटल्या पाठवा",
                "ui_language": "en-IN",
                "state_code": "MH",
            },
        )
        assert t1.status_code == 200
        d1 = t1.json()["data"]
        assert d1["detected_language"] == "mr-IN"
        assert d1["current_node"] == "ClarificationNode"
        assert d1["clarification"] is not None
        assert {c["sku"] for c in d1["clarification"]["candidates"]} == {"CROP-FUNG-500", "CROP-FUNG-1L"}

        # User clarifies exact pack size via SKU chip (as UI sends on chip click)
        t2 = client.post(
            "/api/v1/conversations/turn",
            headers=headers,
            json={
                "conversation_id": d1["conversation_id"],
                "utterance": "CROP-FUNG-500",
                "ui_language": "mr-IN",
                "state_code": "MH",
                "idempotency_key": "IDEM-SCEN-B-MR",
            },
        )
        assert t2.status_code == 200
        d2 = t2.json()["data"]
        assert d2["detected_language"] == "mr-IN"
        assert d2["status"] == "PENDING_APPROVAL"
        assert d2["order"]["items"][0]["sku"] == "CROP-FUNG-500"

        # Scenario E — English Approval & Immutable Audit
        order_id = d2["order"]["order_id"]
        approve_res = client.post(
            f"/api/v1/orders/{order_id}/approve",
            headers=headers,
            json={"decision": "APPROVED", "notes": "Manager approved after pack verification"},
        )
        assert approve_res.status_code == 200
        approved_order = approve_res.json()["data"]["order"]
        assert approved_order["status"] == "CONFIRMED"
        assert approved_order["approvals"][0]["approver_role"] == "DISTRIBUTOR_MANAGER"

        audits = client.get(f"/api/v1/audit?order_id={order_id}", headers=headers).json()["data"]["audit_events"]
        assert any(ev["action"] == "APPROVE_AND_CONFIRM_ORDER" for ev in audits)


def test_scenario_c_hindi_stock_shortage_partial_proposal(temp_db: Path) -> None:
    app = create_app(db_path=temp_db)
    with TestClient(app) as client:
        north_tok = _login(client, "north.manager")
        headers = {"Authorization": f"Bearer {north_tok}"}

        # Check initial NPK-19 stock = 30
        pre_stock = check_stock_for_distributor(
            distributor_id="DIST-NORTH-01", sku="FERT-NPK-19", requested_qty=50, db_path=temp_db
        )
        assert pre_stock["available_qty"] == 30.0

        # Request 50 bags in Hindi -> proposes partial fulfilment WITHOUT reserving stock
        t1 = client.post(
            "/api/v1/conversations/turn",
            headers=headers,
            json={
                "utterance": "DLR-108 एनपीके 19:19:19 की 50 बोरी भेज दीजिए",
                "ui_language": "en-IN",
                "state_code": "UP",
            },
        )
        assert t1.status_code == 200
        d1 = t1.json()["data"]
        assert d1["detected_language"] == "hi-IN"
        assert len(d1["partial_proposals"]) == 1
        assert d1["partial_proposals"][0]["available_qty"] == 30.0
        assert d1["partial_proposals"][0]["shortage_qty"] == 20.0

        # Verify stock is NOT reserved before approval!
        mid_stock = check_stock_for_distributor(
            distributor_id="DIST-NORTH-01", sku="FERT-NPK-19", requested_qty=30, db_path=temp_db
        )
        assert mid_stock["available_qty"] == 30.0

        # Accept partial fulfilment -> stages PENDING_APPROVAL
        t2 = client.post(
            "/api/v1/conversations/turn",
            headers=headers,
            json={
                "conversation_id": d1["conversation_id"],
                "utterance": "हाँ",
                "ui_language": "hi-IN",
                "state_code": "UP",
                "idempotency_key": "IDEM-SCEN-C-HI",
            },
        )
        d2 = t2.json()["data"]
        assert d2["status"] == "PENDING_APPROVAL"
        assert d2["order"]["items"][0]["allocated_qty"] == 30.0
        assert d2["order"]["items"][0]["backorder_qty"] == 20.0

        # Stock STILL unreserved until manager explicitly approves
        still_unreserved = check_stock_for_distributor(
            distributor_id="DIST-NORTH-01", sku="FERT-NPK-19", requested_qty=30, db_path=temp_db
        )
        assert still_unreserved["available_qty"] == 30.0

        # Manager approves -> stock atomically updated to 0 available, 30 reserved
        app_res = client.post(
            f"/api/v1/orders/{d2['order']['order_id']}/approve",
            headers=headers,
            json={"decision": "APPROVED", "notes": "Approved partial 30 bags"},
        )
        assert app_res.status_code == 200
        post_stock = check_stock_for_distributor(
            distributor_id="DIST-NORTH-01", sku="FERT-NPK-19", requested_qty=1, db_path=temp_db
        )
        assert post_stock["available_qty"] == 0.0
        assert post_stock["reserved_qty"] == 30.0


def test_mocked_gemini_structured_output_and_failure_fallback(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-mock-key-123456")

    fake_payload = gemini_service.ExtractedOrderPayload(
        detected_language="te-IN",
        intent="NEW_ORDER",
        dealer_query="DLR-104",
        items=[gemini_service.ExtractedOrderItem(product_phrase="యూరియా", quantity=20, unit="బస్తాలు")],
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(text=fake_payload.model_dump_json())
    monkeypatch.setattr(gemini_service.genai, "Client", lambda api_key: mock_client)

    parsed, src = gemini_service.extract_order_with_gemini("యూరియా 20 బస్తాలు")
    assert src.startswith("GEMINI_STRUCTURED:")
    assert parsed.detected_language == "te-IN"
    assert parsed.items[0].quantity == 20

    # Simulate Gemini API outage -> clean fallback without crash
    mock_client.models.generate_content.side_effect = RuntimeError("503 Service Unavailable")
    fallback, fb_src = gemini_service.extract_order_with_gemini("యూరియా 20 బస్తాలు")
    assert fb_src == "DETERMINISTIC_FALLBACK"
    assert fallback.detected_language == "te-IN"
    assert len(fallback.items) == 1
