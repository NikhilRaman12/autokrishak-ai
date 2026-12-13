from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path
from typing import Any, Callable, Literal

from fastapi import WebSocket
from google import genai
from google.genai import types

from app.agent.orchestrator import get_conversation_history
from app.config import (
    DEFAULT_DB_PATH,
    DEFAULT_LIVE_MODEL,
    DEFAULT_VOICE_NAME,
    GEMINI_LIVE_MAX_RECONNECTS,
    GEMINI_LIVE_VAD_PREFIX_MS,
    GEMINI_LIVE_VAD_SILENCE_MS,
    get_gemini_api_key,
)
from app.db.connection import db_transaction, log_structured, new_id, utc_now_iso
from app.services.audit_service import record_audit_event
from app.services.dealer_service import identify_dealer
from app.services.gemini_service import detect_language_from_text
from app.services.inventory_service import check_stock_for_distributor
from app.services.order_service import validate_and_stage_order
from app.services.pricing_service import calculate_order_quote
from app.services.product_resolution_service import (
    list_products,
    resolve_product_phrase,
    validate_quantity_and_unit,
)

AUTO_KRISHAK_SYSTEM_INSTRUCTION = """
You are AutoKirshak-AI, an enterprise multilingual real-time voice and multimodal operations assistant for agricultural input distributors in India.
Supported spoken languages: English (en-IN), Hindi (hi-IN), Telugu (te-IN), Tamil (ta-IN), Marathi (mr-IN).

STRICT OPERATIONAL & COMPLIANCE RULES:
1. Never invent dealer details, SKUs, stock levels, prices, delivery timelines, or order references. Always invoke the backend Python tools.
2. Never determine stock availability, final price, credit eligibility, or order authorization yourself. Deterministic backend services own all decisions.
3. Always speak back in the caller's spoken language (Telugu, Tamil, Marathi, Hindi, or English), regardless of UI settings.
4. When multiple SKUs match (e.g., pack size 500ml vs 1L), NEVER guess — ask a concise clarification question in the caller's language.
5. Never recommend pesticide dosage, chemical spray rates, or agronomy treatments; focus strictly on distributor order intake and catalogue verification.
6. If the caller sends an image (handwritten slip, fertilizer bag, or label), inspect visible product names, pack sizes, dealer codes, and quantities carefully, then verify them against the catalogue tools before staging.
7. Stage validated orders via `stage_pending_order` (which places orders in PENDING_APPROVAL without reserving stock) and ALWAYS speak back the returned localized `readback_script` summarizing items, quantities, authoritative total, and the PENDING_APPROVAL status.
8. Clearly inform the caller/operator that explicit authorized human approval is required before inventory reservation or dispatch.
"""

RECOVERABLE_CLOSE_STATUSES = {"GO_AWAY", "TRANSIENT_DISCONNECT"}


def build_tool_declarations() -> list[types.FunctionDeclaration]:
    return [
        types.FunctionDeclaration(
            name="identify_dealer",
            description="Identify and validate a retailer/dealer by code, business name, phone, or district.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "query": types.Schema(type=types.Type.STRING),
                },
                required=["query"],
            ),
        ),
        types.FunctionDeclaration(
            name="resolve_product_phrase",
            description="Resolve a product phrase in English, Hindi, Telugu, Tamil, or Marathi to a canonical SKU.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "query": types.Schema(type=types.Type.STRING),
                    "language_code": types.Schema(type=types.Type.STRING),
                },
                required=["query"],
            ),
        ),
        types.FunctionDeclaration(
            name="lookup_product_catalogue",
            description="Search agricultural input catalogue by category or keyword.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "category": types.Schema(type=types.Type.STRING),
                    "search": types.Schema(type=types.Type.STRING),
                },
            ),
        ),
        types.FunctionDeclaration(
            name="validate_quantity_and_unit",
            description="Validate quantity and unit against SKU rules.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "sku": types.Schema(type=types.Type.STRING),
                    "quantity": types.Schema(type=types.Type.NUMBER),
                    "unit": types.Schema(type=types.Type.STRING),
                },
                required=["sku", "quantity", "unit"],
            ),
        ),
        types.FunctionDeclaration(
            name="check_stock_for_distributor",
            description="Check warehouse stock availability (supports full, partial, or zero availability).",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "sku": types.Schema(type=types.Type.STRING),
                    "requested_qty": types.Schema(type=types.Type.NUMBER),
                },
                required=["sku", "requested_qty"],
            ),
        ),
        types.FunctionDeclaration(
            name="calculate_order_quote",
            description="Calculate deterministic Decimal order pricing and dealer credit check.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "dealer_code": types.Schema(type=types.Type.STRING),
                    "items": types.Schema(
                        type=types.Type.ARRAY,
                        items=types.Schema(
                            type=types.Type.OBJECT,
                            properties={
                                "sku": types.Schema(type=types.Type.STRING),
                                "quantity": types.Schema(type=types.Type.NUMBER),
                            },
                            required=["sku", "quantity"],
                        ),
                    ),
                },
                required=["dealer_code", "items"],
            ),
        ),
        types.FunctionDeclaration(
            name="stage_pending_order",
            description="Validate and stage an order in PENDING_APPROVAL without reserving stock prior to human approval.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "dealer_query": types.Schema(type=types.Type.STRING),
                    "source_language": types.Schema(type=types.Type.STRING),
                    "allow_partial_fulfilment": types.Schema(type=types.Type.BOOLEAN),
                    "items": types.Schema(
                        type=types.Type.ARRAY,
                        items=types.Schema(
                            type=types.Type.OBJECT,
                            properties={
                                "sku_query": types.Schema(type=types.Type.STRING),
                                "quantity": types.Schema(type=types.Type.NUMBER),
                                "unit": types.Schema(type=types.Type.STRING),
                            },
                            required=["sku_query", "quantity", "unit"],
                        ),
                    ),
                },
                required=["dealer_query", "items"],
            ),
        ),
    ]


def dispatch_tool_call(
    name: str,
    args: dict[str, Any],
    *,
    distributor_id: str = "DIST-WEST-01",
    dealer_code_lock: str | None = None,
    actor_user_id: str | None = None,
    actor_role: str | None = None,
    conversation_id: str | None = None,
    idempotency_key: str | None = None,
    correlation_id: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Execute deterministic backend tools with strict server-side tenant & actor enforcement."""
    clean_args = dict(args or {})
    # Never allow model/client tool arguments to override server-validated tenant ID
    clean_args.pop("distributor_id", None)

    if dealer_code_lock:
        if name in {"identify_dealer"}:
            clean_args["query"] = dealer_code_lock
        elif name in {"calculate_order_quote"}:
            clean_args["dealer_code"] = dealer_code_lock
        elif name in {"stage_pending_order"}:
            clean_args["dealer_query"] = dealer_code_lock

    def _run_stage(**kw: Any) -> dict[str, Any]:
        result = validate_and_stage_order(
            distributor_id=distributor_id,
            conversation_id=conversation_id,
            idempotency_key=kw.pop("idempotency_key", None) or idempotency_key,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            correlation_id=correlation_id,
            db_path=db_path,
            **kw,
        )
        if result.get("status") == "PENDING_APPROVAL" and result.get("readback_script"):
            result["spoken_readback_instruction"] = (
                "Speak this authoritative readback_script aloud in the caller's language and remind them that human approval is required before committing stock."
            )
        return result

    tool_map: dict[str, Callable[..., Any]] = {
        "identify_dealer": lambda **kw: identify_dealer(distributor_id=distributor_id, db_path=db_path, **kw),
        "resolve_product_phrase": lambda **kw: resolve_product_phrase(db_path=db_path, **kw),
        "lookup_product_catalogue": lambda **kw: {"products": list_products(distributor_id=distributor_id, db_path=db_path, **kw)},
        "validate_quantity_and_unit": lambda **kw: validate_quantity_and_unit(db_path=db_path, **kw),
        "check_stock_for_distributor": lambda **kw: check_stock_for_distributor(
            distributor_id=distributor_id, db_path=db_path, **kw
        ),
        "calculate_order_quote": lambda **kw: calculate_order_quote(
            distributor_id=distributor_id, db_path=db_path, **kw
        ),
        "stage_pending_order": _run_stage,
    }
    if name not in tool_map:
        return {"status": "ERROR", "message": f"Unknown tool '{name}'."}
    try:
        return tool_map[name](**clean_args)
    except Exception as exc:
        return {"status": "ERROR", "message": f"Tool execution error in {name}: {exc}"}


def build_live_connect_config(
    voice_name: str = DEFAULT_VOICE_NAME,
    *,
    vad_mode: Literal["auto", "manual"] = "auto",
    resumption_handle: str | None = None,
    silence_duration_ms: int = GEMINI_LIVE_VAD_SILENCE_MS,
    prefix_padding_ms: int = GEMINI_LIVE_VAD_PREFIX_MS,
) -> types.LiveConnectConfig:
    """Build Gemini LiveConnectConfig using official google-genai types for native audio, VAD, interruption & resumption."""
    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
            )
        ),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(
                disabled=(vad_mode == "manual"),
                start_of_speech_sensitivity=types.StartSensitivity.START_SENSITIVITY_HIGH,
                end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_HIGH,
                prefix_padding_ms=prefix_padding_ms,
                silence_duration_ms=silence_duration_ms,
            ),
            activity_handling=types.ActivityHandling.START_OF_ACTIVITY_INTERRUPTS,
            turn_coverage=types.TurnCoverage.TURN_INCLUDES_ALL_INPUT,
        ),
        session_resumption=types.SessionResumptionConfig(
            handle=resumption_handle,
            transparent=True,
        ),
        context_window_compression=types.ContextWindowCompressionConfig(
            trigger_tokens=24000,
            sliding_window=types.SlidingWindow(target_tokens=16000),
        ),
        system_instruction=AUTO_KRISHAK_SYSTEM_INSTRUCTION,
        tools=[types.Tool(function_declarations=build_tool_declarations())],
    )


def classify_api_error(exc: Exception) -> dict[str, Any]:
    msg = str(exc)
    lower = msg.lower()
    if "api_key_invalid" in lower or "api key not valid" in lower or "401" in lower or "unauthenticated" in lower:
        return {
            "code": "INVALID_API_KEY",
            "recoverable": False,
            "message": "Server GEMINI_API_KEY was rejected. Verify .env credentials or continue in Graceful Text Mode.",
        }
    if "429" in lower or "quota" in lower or "resource_exhausted" in lower:
        return {
            "code": "QUOTA_EXCEEDED",
            "recoverable": False,
            "message": "Gemini Live API quota or rate limit exceeded. Continue in Graceful Text Mode or retry shortly.",
        }
    if "not found" in lower or "404" in lower or "not supported" in lower:
        return {
            "code": "MODEL_UNAVAILABLE",
            "recoverable": False,
            "message": f"Configured Live model unavailable ({msg[:160]}). Check GEMINI_LIVE_MODEL or continue in Graceful Text Mode.",
        }
    return {
        "code": "TRANSIENT_DISCONNECT",
        "recoverable": True,
        "message": f"Gemini Live stream interrupted: {msg[:200]}",
    }


def _ensure_live_conversation(
    db_path: Path | str,
    *,
    conversation_id: str | None,
    distributor_id: str,
    dealer_code: str | None,
    user_id: str | None,
    ui_language: str,
    state_code: str,
) -> str:
    conv_id = conversation_id or new_id("CONV")
    now = utc_now_iso()
    with db_transaction(db_path) as conn:
        exists = conn.execute(
            "SELECT 1 FROM conversations WHERE conversation_id = ?",
            (conv_id,),
        ).fetchone()
        if not exists:
            conn.execute(
                """
                INSERT INTO conversations (
                    conversation_id, distributor_id, dealer_code, user_id, ui_language,
                    detected_language, state_code, channel, current_node, workflow_state_json,
                    status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'LIVE_AUDIO', 'ConversationInputNode', '{}', 'ACTIVE', ?, ?)
                """,
                (conv_id, distributor_id, dealer_code, user_id, ui_language, ui_language, state_code, now, now),
            )
    return conv_id


def _persist_live_turn(
    db_path: Path | str,
    *,
    conversation_id: str,
    distributor_id: str,
    dealer_code: str | None,
    user_id: str | None,
    ui_language: str,
    state_code: str,
    input_text: str,
    output_text: str,
    tool_events: list[dict[str, Any]],
    staged_order: dict[str, Any] | None,
    interrupted: bool,
) -> str:
    sample_for_lang = input_text.strip() or output_text.strip()
    detected_lang = detect_language_from_text(sample_for_lang, fallback=ui_language) if sample_for_lang else ui_language
    now = utc_now_iso()
    current_node = "ApprovalNode" if staged_order else ("ClarificationNode" if interrupted else "AuditNode")

    valid_dealer = staged_order["dealer_code"] if staged_order else dealer_code
    node_trace: list[dict[str, Any]] = [
        {"node": "ConversationInputNode", "status": "OK", "channel": "LIVE_AUDIO"},
        {"node": "LanguageDetectionNode", "status": "OK", "detected_language": detected_lang},
        *[
            {"node": "LiveToolCall", "status": "OK", "tool": ev.get("name")}
            for ev in tool_events
        ],
    ]
    if staged_order:
        node_trace.append({"node": "ApprovalNode", "status": "PENDING_APPROVAL", "order_id": staged_order.get("order_id")})
    node_trace.append({"node": "AuditNode", "status": "LOGGED"})

    with db_transaction(db_path) as conn:
        if valid_dealer:
            exists_d = conn.execute("SELECT 1 FROM dealers WHERE dealer_code = ?", (valid_dealer,)).fetchone()
            if not exists_d:
                valid_dealer = None
        conn.execute(
            """
            UPDATE conversations
            SET dealer_code = COALESCE(?, dealer_code), detected_language = ?, ui_language = ?,
                state_code = ?, channel = 'LIVE_AUDIO', current_node = ?, updated_at = ?
            WHERE conversation_id = ? AND distributor_id = ?
            """,
            (valid_dealer, detected_lang, ui_language, state_code, current_node, now, conversation_id, distributor_id),
        )
        if input_text.strip():
            conn.execute(
                "INSERT INTO conversation_messages (conversation_id, role, language_code, content, metadata_json, created_at) VALUES (?, 'retailer', ?, ?, ?, ?)",
                (conversation_id, detected_lang, input_text.strip(), json.dumps({"channel": "LIVE_AUDIO"}), now),
            )
        if output_text.strip() or tool_events:
            conn.execute(
                "INSERT INTO conversation_messages (conversation_id, role, language_code, content, metadata_json, created_at) VALUES (?, 'assistant', ?, ?, ?, ?)",
                (
                    conversation_id,
                    detected_lang,
                    output_text.strip() or "[Audio/Tool Response]",
                    json.dumps({"node_trace": node_trace, "interrupted": interrupted}, ensure_ascii=False),
                    now,
                ),
            )
        record_audit_event(
            conn,
            action="LIVE_AUDIO_TURN",
            entity_type="CONVERSATION",
            entity_id=conversation_id,
            status=current_node,
            distributor_id=distributor_id,
            conversation_id=conversation_id,
            order_id=staged_order.get("order_id") if staged_order else None,
            actor_user_id=user_id,
            details={
                "detected_language": detected_lang,
                "tool_count": len(tool_events),
                "interrupted": interrupted,
            },
            provenance="USER_ENTERED",
        )
    return detected_lang


def _build_prior_context_turns(
    db_path: Path | str,
    *,
    conversation_id: str,
    distributor_id: str,
    max_messages: int = 8,
) -> list[types.Content]:
    history = get_conversation_history(conversation_id, distributor_id=distributor_id, db_path=db_path)
    if not history:
        return []
    turns: list[types.Content] = []
    for msg in (history.get("messages") or [])[-max_messages:]:
        role = "user" if msg.get("role") == "retailer" else "model"
        text = str(msg.get("content") or "").strip()
        if text:
            turns.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
    return turns


def _extract_attr_or_name(obj: Any) -> str | None:
    if obj is None:
        return None
    if hasattr(obj, "name"):
        return str(obj.name)
    return str(obj)


async def run_gemini_live_bridge(
    websocket: WebSocket,
    *,
    distributor_id: str = "DIST-WEST-01",
    actor_user_id: str | None = None,
    actor_role: str | None = None,
    dealer_code_lock: str | None = None,
    model_id: str = DEFAULT_LIVE_MODEL,
    voice_name: str = DEFAULT_VOICE_NAME,
    ui_language: str = "en-IN",
    state_code: str = "MH",
    conversation_id: str | None = None,
    idempotency_key: str | None = None,
    resumption_handle: str | None = None,
    vad_mode: Literal["auto", "manual"] = "auto",
    max_reconnects: int = GEMINI_LIVE_MAX_RECONNECTS,
    client_factory: Callable[[str], Any] | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    """
    Bridge authenticated browser WebSocket (16kHz PCM audio, images, text, VAD signals)
    to Gemini Live API (`client.aio.live.connect`) with:
    - Real-time bidirectional native audio + barge-in interruption + tool-call cancellation
    - Automatic or manual VAD control
    - Session resumption (`go_away` + `session_resumption_update`) and bounded reconnects
    - Strict server-side deterministic tool execution + `PENDING_APPROVAL` human gate
    - Graceful fallback telemetry to text/multimodal REST mode preserving `conversation_id`
    """
    conv_id = _ensure_live_conversation(
        db_path,
        conversation_id=conversation_id,
        distributor_id=distributor_id,
        dealer_code=dealer_code_lock,
        user_id=actor_user_id,
        ui_language=ui_language,
        state_code=state_code,
    )

    resolved_key = get_gemini_api_key()
    if not resolved_key and client_factory is None:
        await websocket.send_json(
            {
                "type": "session_status",
                "status": "NO_CREDENTIALS",
                "live": False,
                "fallback_to_text": True,
                "conversation_id": conv_id,
                "message": "No server GEMINI_API_KEY configured. Live Audio is offline; Graceful Text Mode stays active.",
            }
        )
        return

    client = (
        client_factory(resolved_key or "TEST_OVERRIDE")
        if client_factory is not None
        else genai.Client(api_key=resolved_key, http_options={"api_version": "v1beta"})
    )

    inbound_queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue(maxsize=256)
    client_closed = asyncio.Event()

    mutable_ctx: dict[str, Any] = {
        "ui_language": ui_language,
        "state_code": state_code,
        "idempotency_key": idempotency_key,
    }

    async def read_client_websocket() -> None:
        max_ws_image_bytes = 5 * 1024 * 1024
        try:
            while not client_closed.is_set():
                msg = await websocket.receive()
                if msg.get("type") == "websocket.disconnect":
                    await inbound_queue.put(("stop", None))
                    client_closed.set()
                    break
                raw_bytes = msg.get("bytes")
                if raw_bytes:
                    await inbound_queue.put(("audio", raw_bytes))
                    continue
                raw_text = msg.get("text")
                if not raw_text:
                    continue
                try:
                    payload = json.loads(raw_text)
                except json.JSONDecodeError:
                    continue
                mtype = payload.get("type")
                if mtype == "text" and payload.get("text"):
                    await inbound_queue.put(("text", str(payload["text"])))
                elif mtype == "image" and payload.get("data_b64"):
                    mime = str(payload.get("mime_type") or "image/jpeg").lower()
                    if not mime.startswith("image/"):
                        await websocket.send_json({"type": "media_rejected", "message": "Only image/* frames are accepted over Live WebSocket."})
                        continue
                    try:
                        img_bytes = base64.b64decode(str(payload["data_b64"]), validate=True)
                    except Exception:
                        await websocket.send_json({"type": "media_rejected", "message": "Malformed base64 image frame."})
                        continue
                    if len(img_bytes) > max_ws_image_bytes:
                        await websocket.send_json({"type": "media_rejected", "message": "Image frame exceeds 5 MB limit."})
                        continue
                    caption = str(payload.get("caption") or "").strip()
                    await inbound_queue.put(("image", (img_bytes, mime, caption)))
                elif mtype == "activity_start":
                    await inbound_queue.put(("activity_start", None))
                elif mtype == "activity_end":
                    await inbound_queue.put(("activity_end", None))
                elif mtype == "audio_stream_end":
                    await inbound_queue.put(("audio_stream_end", None))
                elif mtype == "update_context":
                    if payload.get("ui_language"):
                        mutable_ctx["ui_language"] = str(payload["ui_language"])
                    if payload.get("state_code"):
                        mutable_ctx["state_code"] = str(payload["state_code"])
                    if payload.get("idempotency_key"):
                        mutable_ctx["idempotency_key"] = str(payload["idempotency_key"])
                elif mtype == "stop":
                    await inbound_queue.put(("stop", None))
                    client_closed.set()
                    break
        except Exception:
            client_closed.set()
            try:
                inbound_queue.put_nowait(("stop", None))
            except Exception:
                pass

    reader_task = asyncio.create_task(read_client_websocket())
    latest_handle = resumption_handle
    attempt = 0
    seeded_initial_history = False

    try:
        while not client_closed.is_set():
            cfg = build_live_connect_config(
                voice_name=voice_name,
                vad_mode="manual" if vad_mode == "manual" else "auto",
                resumption_handle=latest_handle,
            )
            reconnect_requested = False
            reconnect_reason = "TRANSIENT_DISCONNECT"

            try:
                async with client.aio.live.connect(model=model_id, config=cfg) as session:
                    is_reconnect = attempt > 0 or bool(latest_handle)
                    await websocket.send_json(
                        {
                            "type": "session_status",
                            "status": "RECONNECTED" if is_reconnect else "LIVE_CONNECTED",
                            "live": True,
                            "fallback_to_text": False,
                            "conversation_id": conv_id,
                            "model": model_id,
                            "voice": voice_name,
                            "vad_mode": vad_mode,
                            "resumable": True,
                            "input_audio": "audio/pcm;rate=16000",
                            "output_audio": "audio/pcm;rate=24000",
                            "message": (
                                f"Reconnected to Gemini Live native audio ({model_id})."
                                if is_reconnect
                                else f"Connected to Gemini Live native audio ({model_id})."
                            ),
                        }
                    )

                    # Seed prior DB conversation context if resuming into a conversation without an active Live handle
                    if not seeded_initial_history and not latest_handle:
                        seeded_initial_history = True
                        prior_turns = _build_prior_context_turns(
                            db_path, conversation_id=conv_id, distributor_id=distributor_id
                        )
                        if prior_turns:
                            await session.send_client_content(turns=prior_turns, turn_complete=False)

                    session_stop = asyncio.Event()
                    turn_input_parts: list[str] = []
                    turn_output_parts: list[str] = []
                    turn_tools: list[dict[str, Any]] = []
                    turn_staged_order: dict[str, Any] | None = None
                    turn_interrupted = False
                    cancelled_tool_ids: set[str] = set()

                    async def flush_turn_to_db(mark_interrupted: bool = False) -> None:
                        nonlocal turn_staged_order, turn_interrupted
                        in_txt = " ".join(p.strip() for p in turn_input_parts if p.strip())
                        out_txt = " ".join(p.strip() for p in turn_output_parts if p.strip())
                        if in_txt or out_txt or turn_tools:
                            lang = _persist_live_turn(
                                db_path,
                                conversation_id=conv_id,
                                distributor_id=distributor_id,
                                dealer_code=dealer_code_lock,
                                user_id=actor_user_id,
                                ui_language=mutable_ctx["ui_language"],
                                state_code=mutable_ctx["state_code"],
                                input_text=in_txt,
                                output_text=out_txt,
                                tool_events=list(turn_tools),
                                staged_order=turn_staged_order,
                                interrupted=mark_interrupted or turn_interrupted,
                            )
                            await websocket.send_json(
                                {
                                    "type": "turn_complete",
                                    "conversation_id": conv_id,
                                    "detected_language": lang,
                                    "interrupted": mark_interrupted or turn_interrupted,
                                }
                            )
                        else:
                            await websocket.send_json(
                                {
                                    "type": "turn_complete",
                                    "conversation_id": conv_id,
                                    "interrupted": mark_interrupted or turn_interrupted,
                                }
                            )
                        turn_input_parts.clear()
                        turn_output_parts.clear()
                        turn_tools.clear()
                        turn_staged_order = None
                        turn_interrupted = False

                    async def forward_inbound_to_gemini() -> None:
                        while not session_stop.is_set() and not client_closed.is_set():
                            try:
                                kind, data = await asyncio.wait_for(inbound_queue.get(), timeout=0.25)
                            except asyncio.TimeoutError:
                                continue
                            if kind == "stop":
                                session_stop.set()
                                break
                            if kind == "audio":
                                await session.send_realtime_input(
                                    audio=types.Blob(data=data, mime_type="audio/pcm;rate=16000")
                                )
                            elif kind == "text":
                                await session.send_realtime_input(text=data)
                            elif kind == "image":
                                img_bytes, mime, caption = data
                                await session.send_realtime_input(
                                    media=types.Blob(data=img_bytes, mime_type=mime)
                                )
                                if caption:
                                    await session.send_realtime_input(text=caption)
                            elif kind == "activity_start":
                                await session.send_realtime_input(activity_start=types.ActivityStart())
                            elif kind == "activity_end":
                                await session.send_realtime_input(activity_end=types.ActivityEnd())
                            elif kind == "audio_stream_end":
                                await session.send_realtime_input(audio_stream_end=True)

                    async def forward_gemini_to_client() -> None:
                        nonlocal latest_handle, reconnect_requested, reconnect_reason
                        nonlocal turn_staged_order, turn_interrupted

                        async for response in session.receive():
                            if session_stop.is_set() or client_closed.is_set():
                                break

                            if getattr(response, "setup_complete", None) is not None:
                                await websocket.send_json(
                                    {
                                        "type": "setup_complete",
                                        "conversation_id": conv_id,
                                    }
                                )

                            resumption_upd = getattr(response, "session_resumption_update", None)
                            if resumption_upd:
                                if getattr(resumption_upd, "resumable", False) and getattr(
                                    resumption_upd, "new_handle", None
                                ):
                                    latest_handle = resumption_upd.new_handle
                                await websocket.send_json(
                                    {
                                        "type": "session_resumption",
                                        "resumable": bool(getattr(resumption_upd, "resumable", False)),
                                        "handle": latest_handle,
                                    }
                                )

                            go_away = getattr(response, "go_away", None)
                            if go_away is not None:
                                time_left = getattr(go_away, "time_left", None)
                                await websocket.send_json(
                                    {
                                        "type": "go_away",
                                        "time_left": time_left,
                                        "message": "Gemini Live session rotating via SessionResumption handle...",
                                    }
                                )
                                if latest_handle:
                                    reconnect_requested = True
                                    reconnect_reason = "GO_AWAY"
                                    session_stop.set()
                                    break

                            vad_sig = getattr(response, "voice_activity_detection_signal", None)
                            if vad_sig and getattr(vad_sig, "vad_signal_type", None):
                                await websocket.send_json(
                                    {
                                        "type": "vad_signal",
                                        "signal": _extract_attr_or_name(vad_sig.vad_signal_type),
                                    }
                                )

                            va = getattr(response, "voice_activity", None)
                            if va and getattr(va, "voice_activity_type", None):
                                await websocket.send_json(
                                    {
                                        "type": "vad_signal",
                                        "signal": _extract_attr_or_name(va.voice_activity_type),
                                    }
                                )

                            tool_cancel = getattr(response, "tool_call_cancellation", None)
                            if tool_cancel and getattr(tool_cancel, "ids", None):
                                cancelled_ids = [str(cid) for cid in tool_cancel.ids]
                                cancelled_tool_ids.update(cancelled_ids)
                                await websocket.send_json(
                                    {"type": "tool_call_cancelled", "ids": cancelled_ids}
                                )

                            tool_call = getattr(response, "tool_call", None)
                            if tool_call and getattr(tool_call, "function_calls", None):
                                fn_responses: list[types.FunctionResponse] = []
                                for fc in tool_call.function_calls:
                                    fc_id = str(getattr(fc, "id", "") or "")
                                    if fc_id and fc_id in cancelled_tool_ids:
                                        continue
                                    fc_args = dict(fc.args or {})
                                    await websocket.send_json(
                                        {"type": "tool_call", "id": fc_id, "name": fc.name, "args": fc_args}
                                    )
                                    result = dispatch_tool_call(
                                        fc.name,
                                        fc_args,
                                        distributor_id=distributor_id,
                                        dealer_code_lock=dealer_code_lock,
                                        actor_user_id=actor_user_id,
                                        actor_role=actor_role,
                                        conversation_id=conv_id,
                                        idempotency_key=mutable_ctx["idempotency_key"],
                                        db_path=db_path,
                                    )
                                    turn_tools.append({"name": fc.name, "status": result.get("status")})
                                    await websocket.send_json(
                                        {"type": "tool_result", "id": fc_id, "name": fc.name, "result": result}
                                    )
                                    if fc.name == "stage_pending_order" and result.get("order"):
                                        turn_staged_order = result["order"]
                                        await websocket.send_json(
                                            {
                                                "type": "order_staged",
                                                "order": result["order"],
                                                "readback_script": result.get("readback_script"),
                                            }
                                        )
                                    fn_responses.append(
                                        types.FunctionResponse(name=fc.name, id=fc_id or fc.name, response={"result": result})
                                    )
                                if fn_responses:
                                    await session.send_tool_response(function_responses=fn_responses)

                            usage = getattr(response, "usage_metadata", None)
                            if usage and getattr(usage, "total_token_count", None) is not None:
                                await websocket.send_json(
                                    {
                                        "type": "usage",
                                        "total_tokens": usage.total_token_count,
                                        "prompt_tokens": getattr(usage, "prompt_token_count", None),
                                        "response_tokens": getattr(usage, "response_token_count", None),
                                    }
                                )

                            sc = getattr(response, "server_content", None)
                            if not sc:
                                continue
                            if getattr(sc, "interrupted", False):
                                turn_interrupted = True
                                await websocket.send_json({"type": "interrupted"})
                            interim_in = getattr(sc, "interim_input_transcription", None)
                            if interim_in and getattr(interim_in, "text", None):
                                await websocket.send_json(
                                    {"type": "input_transcript", "text": interim_in.text, "final": False}
                                )
                            in_tr = getattr(sc, "input_transcription", None)
                            if in_tr and getattr(in_tr, "text", None):
                                turn_input_parts.append(in_tr.text)
                                await websocket.send_json(
                                    {"type": "input_transcript", "text": in_tr.text, "final": True}
                                )
                            out_tr = getattr(sc, "output_transcription", None)
                            if out_tr and getattr(out_tr, "text", None):
                                turn_output_parts.append(out_tr.text)
                                await websocket.send_json(
                                    {"type": "output_transcript", "text": out_tr.text, "final": True}
                                )
                            model_turn = getattr(sc, "model_turn", None)
                            if model_turn and getattr(model_turn, "parts", None):
                                for part in model_turn.parts:
                                    inline = getattr(part, "inline_data", None)
                                    if inline and getattr(inline, "data", None):
                                        await websocket.send_bytes(inline.data)
                                    elif getattr(part, "text", None):
                                        turn_output_parts.append(part.text)
                                        await websocket.send_json({"type": "model_text", "text": part.text})
                            if getattr(sc, "turn_complete", False):
                                await flush_turn_to_db()

                        # If stream ended cleanly due to stop or unexpected EOF while client still connected
                        if not client_closed.is_set() and not reconnect_requested:
                            if turn_input_parts or turn_output_parts or turn_tools:
                                await flush_turn_to_db()

                    in_task = asyncio.create_task(forward_inbound_to_gemini())
                    out_task = asyncio.create_task(forward_gemini_to_client())
                    _, pending = await asyncio.wait(
                        {in_task, out_task},
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    session_stop.set()
                    for p in pending:
                        p.cancel()
                    await asyncio.gather(*pending, return_exceptions=True)

            except Exception as exc:
                err = classify_api_error(exc)
                log_structured(
                    "warning",
                    "gemini_live_bridge_error",
                    conversation_id=conv_id,
                    code=err["code"],
                    attempt=attempt,
                    recoverable=err["recoverable"],
                    error=str(exc)[:180],
                )
                if err["recoverable"] and attempt < max_reconnects and not client_closed.is_set():
                    attempt += 1
                    await websocket.send_json(
                        {
                            "type": "session_status",
                            "status": "RECONNECTING",
                            "live": False,
                            "fallback_to_text": False,
                            "conversation_id": conv_id,
                            "attempt": attempt,
                            "max_reconnects": max_reconnects,
                            "message": f"{err['message']} Reconnecting ({attempt}/{max_reconnects})...",
                        }
                    )
                    await asyncio.sleep(0.25 * attempt)
                    continue
                await websocket.send_json(
                    {
                        "type": "session_status",
                        "status": err["code"],
                        "live": False,
                        "fallback_to_text": True,
                        "conversation_id": conv_id,
                        "message": err["message"],
                    }
                )
                break

            if client_closed.is_set():
                break
            if reconnect_requested and attempt < max_reconnects:
                attempt += 1
                await websocket.send_json(
                    {
                        "type": "session_status",
                        "status": "RECONNECTING",
                        "live": False,
                        "fallback_to_text": False,
                        "conversation_id": conv_id,
                        "reason": reconnect_reason,
                        "attempt": attempt,
                        "max_reconnects": max_reconnects,
                        "message": f"Resuming Gemini Live session cleanly ({attempt}/{max_reconnects})...",
                    }
                )
                continue
            break
    finally:
        client_closed.set()
        reader_task.cancel()
        await asyncio.gather(reader_task, return_exceptions=True)
