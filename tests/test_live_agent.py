from __future__ import annotations

from pathlib import Path

from app.live_agent import build_live_connect_config, classify_api_error, dispatch_tool_call


def test_live_config_and_tool_dispatch(temp_db: Path) -> None:
    cfg = build_live_connect_config("Aoede")
    assert cfg.tools is not None
    assert len(cfg.tools[0].function_declarations) >= 9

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
