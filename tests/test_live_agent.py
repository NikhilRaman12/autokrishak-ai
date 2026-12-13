from __future__ import annotations

import base64
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from app.agent.orchestrator import get_conversation_history
from app.live_agent import build_live_connect_config, classify_api_error, dispatch_tool_call
from app.main import create_app
from app.services.inventory_service import check_stock_for_distributor


def _login(client: TestClient, username: str, password: str = "DemoPass@2026") -> dict[str, Any]:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return resp.json()["data"]


def test_live_config_vad_resumption_and_tool_tenant_isolation(temp_db: Path) -> None:
    cfg_auto = build_live_connect_config("Aoede", vad_mode="auto", resumption_handle="H-1")
    assert cfg_auto.tools is not None
    assert len(cfg_auto.tools[0].function_declarations) == 7
    assert cfg_auto.realtime_input_config is not None
    assert cfg_auto.realtime_input_config.automatic_activity_detection.disabled is False
    assert cfg_auto.session_resumption is not None
    assert cfg_auto.session_resumption.handle == "H-1"
    assert cfg_auto.context_window_compression is not None

    cfg_manual = build_live_connect_config("Aoede", vad_mode="manual")
    assert cfg_manual.realtime_input_config is not None
    assert cfg_manual.realtime_input_config.automatic_activity_detection.disabled is True

    # Tenant isolation: caller-supplied distributor_id in args cannot override server distributor_id
    res = dispatch_tool_call(
        "identify_dealer",
        {"query": "DLR-104", "distributor_id": "DIST-SOUTH-01"},
        distributor_id="DIST-WEST-01",
        db_path=temp_db,
    )
    assert res["status"] == "NOT_FOUND"

    # Dealer lock for RETAILER enforces DLR-101 even if args attempt DLR-102
    locked = dispatch_tool_call(
        "identify_dealer",
        {"query": "DLR-102"},
        distributor_id="DIST-WEST-01",
        dealer_code_lock="DLR-101",
        db_path=temp_db,
    )
    assert locked["status"] == "VALID"
    assert locked["dealer"]["dealer_code"] == "DLR-101"

    unknown = dispatch_tool_call("non_existent_tool", {}, db_path=temp_db)
    assert unknown["status"] == "ERROR"


def test_api_failure_classification() -> None:
    inv = classify_api_error(RuntimeError("400 INVALID_ARGUMENT: API_KEY_INVALID"))
    assert inv["code"] == "INVALID_API_KEY"
    assert inv["recoverable"] is False

    quota = classify_api_error(RuntimeError("429 RESOURCE_EXHAUSTED: Quota exceeded"))
    assert quota["code"] == "QUOTA_EXCEEDED"
    assert quota["recoverable"] is False

    model_err = classify_api_error(RuntimeError("404 NOT_FOUND: model not supported"))
    assert model_err["code"] == "MODEL_UNAVAILABLE"
    assert model_err["recoverable"] is False

    drop = classify_api_error(RuntimeError("WebSocket connection reset by peer"))
    assert drop["code"] == "TRANSIENT_DISCONNECT"
    assert drop["recoverable"] is True


def test_ws_live_auth_and_tenant_security(temp_db: Path) -> None:
    app = create_app(db_path=temp_db)
    with TestClient(app) as client:
        # 1. Missing token rejected
        with client.websocket_connect("/ws/live") as ws:
            ws.send_json({"type": "start"})
            msg = ws.receive_json()
            assert msg["status"] == "AUTH_REQUIRED"
            assert msg["fallback_to_text"] is True

        # 2. Cross-tenant distributor request rejected
        west_login = _login(client, "west.manager")
        with client.websocket_connect(f"/ws/live?token={west_login['access_token']}") as ws:
            ws.send_json({"type": "start", "distributor_id": "DIST-SOUTH-01"})
            msg = ws.receive_json()
            assert msg["status"] == "TENANT_FORBIDDEN"
            assert msg["fallback_to_text"] is True


def test_websocket_handles_missing_credentials_with_graceful_fallback(temp_db: Path, monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    app = create_app(db_path=temp_db)
    with TestClient(app) as client:
        south = _login(client, "south.manager")
        with client.websocket_connect(f"/ws/live?token={south['access_token']}") as ws:
            ws.send_json({"type": "start", "ui_language": "te-IN", "state_code": "AP"})
            msg = ws.receive_json()
            assert msg["type"] == "session_status"
            assert msg["live"] is False
            assert msg["fallback_to_text"] is True
            assert msg["status"] == "NO_CREDENTIALS"
            assert msg["conversation_id"].startswith("CONV-")


def test_ws_live_bidirectional_multilingual_audio_tools_interruption_and_reconnect(temp_db: Path) -> None:
    """
    End-to-end Live API bridge test covering:
    - Bidirectional PCM audio + multimodal image frame + manual VAD events
    - Multilingual Telugu input/output transcription + 24kHz PCM audio output
    - Deterministic tool calling (`identify_dealer`, `stage_pending_order` -> PENDING_APPROVAL, no auto stock reserve)
    - Barge-in `interrupted` + `tool_call_cancellation`
    - `session_resumption_update` + `go_away` transparent reconnect into Session 2 preserving handle
    - Conversation persistence (`channel='LIVE_AUDIO'`) + human approval gate
    """
    connect_calls: list[dict[str, Any]] = []
    sent_realtime_inputs: list[dict[str, Any]] = []
    sent_tool_responses: list[Any] = []

    class FakeLiveSession:
        def __init__(self, session_idx: int) -> None:
            self.session_idx = session_idx

        async def send_realtime_input(self, **kwargs: Any) -> None:
            sent_realtime_inputs.append({"session": self.session_idx, **kwargs})

        async def send_client_content(self, **kwargs: Any) -> None:
            sent_realtime_inputs.append({"session": self.session_idx, "client_content": kwargs})

        async def send_tool_response(self, function_responses: Any) -> None:
            sent_tool_responses.extend(function_responses)

        async def receive(self):
            if self.session_idx == 0:
                # 1. Setup & Resumption handle + VAD start + Interim & Final Telugu transcript
                yield SimpleNamespace(setup_complete=SimpleNamespace())
                yield SimpleNamespace(
                    session_resumption_update=SimpleNamespace(resumable=True, new_handle="RESUME-HANDLE-99")
                )
                yield SimpleNamespace(
                    voice_activity_detection_signal=SimpleNamespace(vad_signal_type="START_OF_SPEECH")
                )
                yield SimpleNamespace(
                    server_content=SimpleNamespace(
                        interim_input_transcription=SimpleNamespace(text="యూరియా 20"),
                        input_transcription=None,
                        output_transcription=None,
                        model_turn=None,
                        interrupted=False,
                        turn_complete=False,
                    )
                )
                yield SimpleNamespace(
                    server_content=SimpleNamespace(
                        interim_input_transcription=None,
                        input_transcription=SimpleNamespace(text="DLR-104 యూరియా 20 బస్తాలు పంపించండి."),
                        output_transcription=None,
                        model_turn=None,
                        interrupted=False,
                        turn_complete=False,
                    )
                )
                # 2. Tool calls -> dealer check & stage pending order (NO stock reservation!)
                yield SimpleNamespace(
                    tool_call=SimpleNamespace(
                        function_calls=[
                            SimpleNamespace(id="TC-1", name="identify_dealer", args={"query": "DLR-104"}),
                            SimpleNamespace(
                                id="TC-2",
                                name="stage_pending_order",
                                args={
                                    "dealer_query": "DLR-104",
                                    "source_language": "te-IN",
                                    "items": [{"sku_query": "FERT-UREA-45", "quantity": 20, "unit": "bags"}],
                                },
                            ),
                        ]
                    )
                )
                # 3. Spoken order read-back audio + transcript + usage
                yield SimpleNamespace(
                    server_content=SimpleNamespace(
                        interim_input_transcription=None,
                        input_transcription=None,
                        output_transcription=SimpleNamespace(
                            text="మీ ఆర్డర్ సిద్ధంగా ఉంది. నిర్ధారణ కోసం మేనేజర్ ఆమోదం అవసరం."
                        ),
                        model_turn=SimpleNamespace(
                            parts=[SimpleNamespace(inline_data=SimpleNamespace(data=b"\x01\x02\x03\x04"), text=None)]
                        ),
                        interrupted=False,
                        turn_complete=True,
                    ),
                    usage_metadata=SimpleNamespace(total_token_count=412, prompt_token_count=300, response_token_count=112),
                )
                # 4. Barge-in interruption & cancelled tool call
                yield SimpleNamespace(tool_call_cancellation=SimpleNamespace(ids=["TC-CANCEL-9"]))
                yield SimpleNamespace(
                    server_content=SimpleNamespace(
                        interrupted=True,
                        interim_input_transcription=None,
                        input_transcription=None,
                        output_transcription=None,
                        model_turn=None,
                        turn_complete=False,
                    )
                )
                # 5. Server GoAway forcing seamless resumption into session_idx=1
                yield SimpleNamespace(go_away=SimpleNamespace(time_left="2s"))
            else:
                yield SimpleNamespace(setup_complete=SimpleNamespace())
                yield SimpleNamespace(
                    server_content=SimpleNamespace(
                        interim_input_transcription=None,
                        input_transcription=None,
                        output_transcription=SimpleNamespace(text="Session resumed seamlessly in Telugu."),
                        model_turn=None,
                        interrupted=False,
                        turn_complete=True,
                    )
                )

    class FakeConnectCM:
        def __init__(self, idx: int) -> None:
            self.session = FakeLiveSession(idx)

        async def __aenter__(self) -> FakeLiveSession:
            return self.session

        async def __aexit__(self, exc_type, exc, tb) -> None:
            return None

    class FakeLiveNamespace:
        def connect(self, *, model: str, config: Any) -> FakeConnectCM:
            idx = len(connect_calls)
            connect_calls.append({"model": model, "config": config})
            return FakeConnectCM(idx)

    class FakeClient:
        def __init__(self, _api_key: str) -> None:
            self.aio = SimpleNamespace(live=FakeLiveNamespace())

    app = create_app(db_path=temp_db)
    app.state.live_client_factory = FakeClient

    with TestClient(app) as client:
        south = _login(client, "south.manager")
        before_stock = check_stock_for_distributor(
            distributor_id="DIST-SOUTH-01", sku="FERT-UREA-45", requested_qty=20, db_path=temp_db
        )

        received_events: list[dict[str, Any]] = []
        received_audio = bytearray()

        with client.websocket_connect(f"/ws/live?token={south['access_token']}") as ws:
            ws.send_json({"type": "start", "ui_language": "en-IN", "state_code": "AP", "vad_mode": "manual"})
            # Send multimodal image + manual VAD + raw PCM audio bytes
            ws.send_bytes(b"\x10\x20" * 160)
            ws.send_json(
                {
                    "type": "image",
                    "mime_type": "image/png",
                    "data_b64": base64.b64encode(b"FAKEPNG").decode("ascii"),
                    "caption": "Handwritten urea slip",
                }
            )
            ws.send_json({"type": "activity_start"})
            ws.send_json({"type": "activity_end"})

            for _ in range(30):
                msg = ws.receive()
                if msg.get("bytes"):
                    received_audio.extend(msg["bytes"])
                    continue
                if msg.get("text"):
                    import json

                    ev = json.loads(msg["text"])
                    received_events.append(ev)
                    if ev.get("type") == "output_transcript" and "resumed seamlessly" in ev.get("text", ""):
                        ws.send_json({"type": "stop"})
                        break

        types_seen = [e.get("type") for e in received_events]
        assert "setup_complete" in types_seen
        assert "session_resumption" in types_seen
        assert "vad_signal" in types_seen
        assert "tool_call" in types_seen
        assert "tool_result" in types_seen
        assert "order_staged" in types_seen
        assert "interrupted" in types_seen
        assert "tool_call_cancelled" in types_seen
        assert "go_away" in types_seen
        assert bytes(received_audio) == b"\x01\x02\x03\x04"

        # Verify transparent session resumption created 2 Live sessions and passed RESUME-HANDLE-99 on reconnect!
        assert len(connect_calls) == 2
        assert connect_calls[0]["config"].session_resumption.handle is None
        assert connect_calls[1]["config"].session_resumption.handle == "RESUME-HANDLE-99"
        assert connect_calls[0]["config"].realtime_input_config.automatic_activity_detection.disabled is True

        # Verify staged order is PENDING_APPROVAL and did NOT reserve inventory yet
        staged_ev = next(e for e in received_events if e.get("type") == "order_staged")
        staged_order = staged_ev["order"]
        assert staged_order["status"] == "PENDING_APPROVAL"
        assert staged_order["source_language"] == "te-IN"

        mid_stock = check_stock_for_distributor(
            distributor_id="DIST-SOUTH-01", sku="FERT-UREA-45", requested_qty=20, db_path=temp_db
        )
        assert mid_stock["available_qty"] == before_stock["available_qty"]

        # Verify conversation & messages persisted with channel='LIVE_AUDIO'
        status_ev = next(e for e in received_events if e.get("type") == "session_status")
        conv = get_conversation_history(status_ev["conversation_id"], distributor_id="DIST-SOUTH-01", db_path=temp_db)
        assert conv is not None
        assert conv["channel"] == "LIVE_AUDIO"
        assert any("యూరియా 20" in m["content"] for m in conv["messages"])

        # Explicit human approval commits stock atomically
        appr = client.post(
            f"/api/v1/orders/{staged_order['order_id']}/approve",
            headers={"Authorization": f"Bearer {south['access_token']}"},
            json={"decision": "APPROVED", "notes": "Approved after live Telugu voice read-back"},
        )
        assert appr.status_code == 200
        assert appr.json()["data"]["order"]["status"] == "CONFIRMED"

        after_stock = check_stock_for_distributor(
            distributor_id="DIST-SOUTH-01", sku="FERT-UREA-45", requested_qty=20, db_path=temp_db
        )
        assert after_stock["available_qty"] == before_stock["available_qty"] - 20


def test_ws_live_error_falls_back_to_multimodal_rest_endpoint(temp_db: Path) -> None:
    class FailingLiveNamespace:
        def connect(self, **_kwargs: Any):
            raise RuntimeError("400 INVALID_ARGUMENT: API_KEY_INVALID")

    class FailingClient:
        def __init__(self, _api_key: str) -> None:
            self.aio = SimpleNamespace(live=FailingLiveNamespace())

    app = create_app(db_path=temp_db)
    app.state.live_client_factory = FailingClient

    with TestClient(app) as client:
        west = _login(client, "west.manager")
        with client.websocket_connect(f"/ws/live?token={west['access_token']}") as ws:
            ws.send_json({"type": "start", "ui_language": "mr-IN", "state_code": "MH"})
            status_msg = ws.receive_json()
            assert status_msg["status"] == "INVALID_API_KEY"
            assert status_msg["fallback_to_text"] is True
            conv_id = status_msg["conversation_id"]

        # Continue seamlessly in the same conversation via multimodal REST fallback (text + PNG slip image)
        resp = client.post(
            "/api/v1/conversations/turn-multimodal",
            headers={"Authorization": f"Bearer {west['access_token']}"},
            json={
                "conversation_id": conv_id,
                "utterance": "DLR-101 युरियाच्या 10 गोण्या पाठवा",
                "ui_language": "mr-IN",
                "state_code": "MH",
                "image_b64": base64.b64encode(b"FAKEPNG").decode("ascii"),
                "image_mime_type": "image/png",
            },
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["conversation_id"] == conv_id
        assert data["detected_language"] == "mr-IN"
        assert data["order"]["status"] == "PENDING_APPROVAL"
