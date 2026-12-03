from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.main import create_app


def test_rest_endpoints_and_demo_workflow(temp_db: Path) -> None:
    app = create_app(db_path=temp_db)
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["synthetic_demo_data"] is True

        dash = client.get("/api/dashboard")
        assert dash.status_code == 200
        assert dash.json()["kpis"]["total_dealers"] >= 6

        # Demo multi-turn: ambiguity -> clarification -> preview -> confirm
        sid = "pytest-demo-1"
        t1 = client.post(
            "/api/demo/turn",
            json={"session_id": sid, "utterance": "DLR-102 requesting 10 bottles of fungicide"},
        )
        assert t1.status_code == 200
        assert "Multiple SKUs match" in t1.json()["assistant_reply"]

        t2 = client.post(
            "/api/demo/turn",
            json={"session_id": sid, "utterance": "500ml"},
        )
        assert t2.status_code == 200
        assert t2.json()["order_preview"]["status"] == "READY_FOR_CONFIRMATION"

        t3 = client.post(
            "/api/demo/turn",
            json={"session_id": sid, "utterance": "Yes, confirm order"},
        )
        assert t3.status_code == 200
        exec_data = t3.json()["order_execution"]
        assert exec_data["status"] == "CONFIRMED"
        assert exec_data["order_id"].startswith("ORD-")
        assert exec_data["dispatch_id"].startswith("DSP-")

        # Scenario 1: multi-item Urea & DAP order for DLR-101
        t4 = client.post(
            "/api/demo/turn",
            json={"session_id": sid, "utterance": "Hello, this is Kisan Seva Agro Kendra DLR-101. I need 40 bags of Urea and 15 bags of DAP for tomorrow."},
        )
        assert t4.status_code == 200
        assert t4.json()["order_preview"]["status"] == "READY_FOR_CONFIRMATION"
        assert len(t4.json()["order_preview"]["items"]) == 2

        # Scenario 3: insufficient stock guardrail (switching dealer/order without manual reset)
        t5 = client.post(
            "/api/demo/turn",
            json={"session_id": sid, "utterance": "DLR-103 here, I want 500 bags of NPK 19:19:19."},
        )
        assert t5.status_code == 200
        assert "Insufficient stock" in t5.json()["assistant_reply"]

        # Scenario 4: HOLD dealer guardrail
        t6 = client.post(
            "/api/demo/turn",
            json={"session_id": sid, "utterance": "Deccan Crop Care DLR-106 requesting 20 bags of Urea."},
        )
        assert t6.status_code == 200
        assert "HOLD" in t6.json()["assistant_reply"]

        # REST ROI endpoint check
        roi = client.post(
            "/api/roi/calculate",
            json={"orders_per_day": 120, "manual_minutes_per_order": 8.5, "assisted_minutes_per_order": 2.0, "working_days_per_year": 300},
        )
        assert roi.status_code == 200
        assert roi.json()["is_illustrative_estimate"] is True
        assert roi.json()["estimated_hours_saved"] == 3900.0


def test_websocket_handles_missing_or_invalid_credentials_honestly(temp_db: Path, monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    app = create_app(db_path=temp_db)
    with TestClient(app) as client:
        with client.websocket_connect("/ws/live") as ws:
            ws.send_json({"type": "start"})
            msg = ws.receive_json()
            assert msg["type"] == "session_status"
            assert msg["live"] is False
            assert msg["status"] == "NO_CREDENTIALS"
