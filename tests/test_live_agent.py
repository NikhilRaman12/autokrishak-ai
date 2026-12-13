from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from app.live_agent import build_live_connect_config, classify_api_error, dispatch_tool_call
from app.main import create_app


def test_live_config_and_tool_dispatch(temp_db: Path) -> None:
    cfg = build_live_connect_config("Aoede")
    assert cfg.tools is not None
    assert len(cfg.tools[0].function_declarations) >= 7

    res = dispatch_tool_call("identify_dealer", {"query": "DLR-101"}, db_path=temp_db)
    assert res["status"] == "VALID"

    unknown = dispatch_tool_call("non_existent_tool", {}, db_path=temp_db)
    assert unknown["status"] == "ERROR"


def test_api_failure_classification() -> None:
    inv = classify_api_error(RuntimeError("400 INVALID_ARGUMENT: API_KEY_INVALID"))
    assert inv["code"] == "INVALID_API_KEY"

    quota = classify_api_error(RuntimeError("429 RESOURCE_EXHAUSTED: Quota exceeded"))
    assert quota["code"] == "QUOTA_EXCEEDED"

    model_err = classify_api_error(RuntimeError("404 NOT_FOUND: model not supported"))
    assert model_err["code"] == "MODEL_UNAVAILABLE"


def test_websocket_handles_missing_credentials_honestly(temp_db: Path, monkeypatch) -> None:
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
