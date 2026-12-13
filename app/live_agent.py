from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Callable

from fastapi import WebSocket
from google import genai
from google.genai import types

from app.config import (
    DEFAULT_DB_PATH,
    DEFAULT_LIVE_MODEL,
    DEFAULT_VOICE_NAME,
    get_gemini_api_key,
)
from app.services.dealer_service import identify_dealer
from app.services.inventory_service import check_stock_for_distributor
from app.services.order_service import validate_and_stage_order
from app.services.pricing_service import calculate_order_quote
from app.services.product_resolution_service import (
    list_products,
    resolve_product_phrase,
    validate_quantity_and_unit,
)

AUTO_KRISHAK_SYSTEM_INSTRUCTION = """
You are AutoKirshak-AI, an enterprise multilingual voice operations assistant for agricultural input distributors in India.
Supported languages: English (en-IN), Hindi (hi-IN), Telugu (te-IN), Tamil (ta-IN), Marathi (mr-IN).

STRICT OPERATIONAL RULES:
1. Never invent dealer details, SKUs, stock levels, prices, or order references. Always invoke the Python tools.
2. Never determine stock availability, final price, credit eligibility, or order authorization yourself.
3. Always speak back in the caller's spoken language (Telugu, Tamil, Marathi, Hindi, or English), regardless of UI settings.
4. When multiple SKUs match (e.g., pack size 500ml vs 1L), never guess — ask a concise clarification question.
5. Stage validated orders via `stage_pending_order` (which puts the order in PENDING_APPROVAL without reserving stock) and read back the localized summary.
6. Inform the retailer/operator that authorized distributor approval is required to commit stock and dispatch.
"""


def build_tool_declarations() -> list[types.FunctionDeclaration]:
    return [
        types.FunctionDeclaration(
            name="identify_dealer",
            description="Identify and validate a retailer/dealer by code, business name, phone, or district.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "query": types.Schema(type=types.Type.STRING),
                    "distributor_id": types.Schema(type=types.Type.STRING),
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
            description="Search agricultural input catalogue.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "category": types.Schema(type=types.Type.STRING),
                    "search": types.Schema(type=types.Type.STRING),
                    "distributor_id": types.Schema(type=types.Type.STRING),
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
                    "distributor_id": types.Schema(type=types.Type.STRING),
                    "sku": types.Schema(type=types.Type.STRING),
                    "requested_qty": types.Schema(type=types.Type.NUMBER),
                },
                required=["distributor_id", "sku", "requested_qty"],
            ),
        ),
        types.FunctionDeclaration(
            name="calculate_order_quote",
            description="Calculate deterministic Decimal order pricing and dealer credit check.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "distributor_id": types.Schema(type=types.Type.STRING),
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
                required=["distributor_id", "dealer_code", "items"],
            ),
        ),
        types.FunctionDeclaration(
            name="stage_pending_order",
            description="Validate and stage an order in PENDING_APPROVAL without reserving stock prior to human approval.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "distributor_id": types.Schema(type=types.Type.STRING),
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
                required=["distributor_id", "dealer_query", "items"],
            ),
        ),
    ]


def dispatch_tool_call(
    name: str,
    args: dict[str, Any],
    *,
    distributor_id: str = "DIST-WEST-01",
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    tool_map: dict[str, Callable[..., Any]] = {
        "identify_dealer": lambda **kw: identify_dealer(db_path=db_path, **kw),
        "resolve_product_phrase": lambda **kw: resolve_product_phrase(db_path=db_path, **kw),
        "lookup_product_catalogue": lambda **kw: {"products": list_products(db_path=db_path, **kw)},
        "validate_quantity_and_unit": lambda **kw: validate_quantity_and_unit(db_path=db_path, **kw),
        "check_stock_for_distributor": lambda **kw: check_stock_for_distributor(
            distributor_id=kw.pop("distributor_id", distributor_id), db_path=db_path, **kw
        ),
        "calculate_order_quote": lambda **kw: calculate_order_quote(
            distributor_id=kw.pop("distributor_id", distributor_id), db_path=db_path, **kw
        ),
        "stage_pending_order": lambda **kw: validate_and_stage_order(
            distributor_id=kw.pop("distributor_id", distributor_id), db_path=db_path, **kw
        ),
    }
    if name not in tool_map:
        return {"status": "ERROR", "message": f"Unknown tool '{name}'."}
    try:
        return tool_map[name](**(args or {}))
    except Exception as exc:
        return {"status": "ERROR", "message": f"Tool execution error in {name}: {exc}"}


def build_live_connect_config(voice_name: str = DEFAULT_VOICE_NAME) -> types.LiveConnectConfig:
    return types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
            )
        ),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        system_instruction=AUTO_KRISHAK_SYSTEM_INSTRUCTION,
        tools=[types.Tool(function_declarations=build_tool_declarations())],
    )


def classify_api_error(exc: Exception) -> dict[str, str]:
    msg = str(exc)
    lower = msg.lower()
    if "api_key_invalid" in lower or "api key not valid" in lower or "401" in lower or "unauthenticated" in lower:
        return {
            "code": "INVALID_API_KEY",
            "message": "Server GEMINI_API_KEY was rejected. Verify .env credentials or use Deterministic Adapter Mode.",
        }
    if "429" in lower or "quota" in lower or "resource_exhausted" in lower:
        return {
            "code": "QUOTA_EXCEEDED",
            "message": "Gemini Live API quota or rate limit exceeded. Wait briefly or use Deterministic Adapter Mode.",
        }
    if "not found" in lower or "404" in lower or "not supported" in lower:
        return {
            "code": "MODEL_UNAVAILABLE",
            "message": f"Configured Live model unavailable ({msg[:160]}). Check GEMINI_LIVE_MODEL in .env.",
        }
    return {
        "code": "LIVE_API_ERROR",
        "message": f"Gemini Live connection failed: {msg[:200]}",
    }


async def run_gemini_live_bridge(
    websocket: WebSocket,
    *,
    distributor_id: str = "DIST-WEST-01",
    model_id: str = DEFAULT_LIVE_MODEL,
    voice_name: str = DEFAULT_VOICE_NAME,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    """Bridge browser WebSocket (16kHz PCM in / 24kHz PCM out) to Gemini Live API using server-side credentials only."""
    resolved_key = get_gemini_api_key()
    if not resolved_key:
        await websocket.send_json(
            {
                "type": "session_status",
                "status": "NO_CREDENTIALS",
                "live": False,
                "message": "No server GEMINI_API_KEY configured. Live Audio is offline; use Deterministic Adapter Mode.",
            }
        )
        return

    client = genai.Client(api_key=resolved_key, http_options={"api_version": "v1beta"})
    config = build_live_connect_config(voice_name=voice_name)

    try:
        async with client.aio.live.connect(model=model_id, config=config) as session:
            await websocket.send_json(
                {
                    "type": "session_status",
                    "status": "LIVE_CONNECTED",
                    "live": True,
                    "model": model_id,
                    "voice": voice_name,
                    "input_audio": "audio/pcm;rate=16000",
                    "output_audio": "audio/pcm;rate=24000",
                    "message": f"Connected to Gemini Live native audio ({model_id}).",
                }
            )

            stop_event = asyncio.Event()

            async def client_to_gemini() -> None:
                try:
                    while not stop_event.is_set():
                        msg = await websocket.receive()
                        if msg.get("type") == "websocket.disconnect":
                            stop_event.set()
                            break
                        raw_bytes = msg.get("bytes")
                        if raw_bytes:
                            await session.send_realtime_input(
                                audio=types.Blob(data=raw_bytes, mime_type="audio/pcm;rate=16000")
                            )
                            continue
                        raw_text = msg.get("text")
                        if not raw_text:
                            continue
                        payload = json.loads(raw_text)
                        mtype = payload.get("type")
                        if mtype == "text" and payload.get("text"):
                            await session.send_realtime_input(text=str(payload["text"]))
                        elif mtype == "audio_stream_end":
                            await session.send_realtime_input(audio_stream_end=True)
                        elif mtype == "stop":
                            stop_event.set()
                            break
                except Exception:
                    stop_event.set()

            async def gemini_to_client() -> None:
                try:
                    async for response in session.receive():
                        if stop_event.is_set():
                            break
                        if response.tool_call and response.tool_call.function_calls:
                            fn_responses: list[types.FunctionResponse] = []
                            for fc in response.tool_call.function_calls:
                                fc_args = dict(fc.args or {})
                                await websocket.send_json(
                                    {"type": "tool_call", "id": fc.id, "name": fc.name, "args": fc_args}
                                )
                                result = dispatch_tool_call(
                                    fc.name, fc_args, distributor_id=distributor_id, db_path=db_path
                                )
                                await websocket.send_json(
                                    {"type": "tool_result", "id": fc.id, "name": fc.name, "result": result}
                                )
                                if fc.name == "stage_pending_order" and result.get("order"):
                                    await websocket.send_json({"type": "order_staged", "order": result["order"]})
                                fn_responses.append(
                                    types.FunctionResponse(name=fc.name, id=fc.id, response={"result": result})
                                )
                            await session.send_tool_response(function_responses=fn_responses)

                        sc = response.server_content
                        if not sc:
                            continue
                        if sc.interrupted:
                            await websocket.send_json({"type": "interrupted"})
                        if sc.input_transcription and sc.input_transcription.text:
                            await websocket.send_json({"type": "input_transcript", "text": sc.input_transcription.text})
                        if sc.output_transcription and sc.output_transcription.text:
                            await websocket.send_json({"type": "output_transcript", "text": sc.output_transcription.text})
                        if sc.model_turn and sc.model_turn.parts:
                            for part in sc.model_turn.parts:
                                if part.inline_data and part.inline_data.data:
                                    await websocket.send_bytes(part.inline_data.data)
                                elif part.text:
                                    await websocket.send_json({"type": "model_text", "text": part.text})
                        if sc.turn_complete:
                            await websocket.send_json({"type": "turn_complete"})
                except Exception as exc:
                    err = classify_api_error(exc)
                    try:
                        await websocket.send_json(
                            {"type": "session_status", "status": err["code"], "live": False, "message": err["message"]}
                        )
                    except Exception:
                        pass
                    stop_event.set()

            await asyncio.gather(client_to_gemini(), gemini_to_client())
    except Exception as exc:
        err = classify_api_error(exc)
        try:
            await websocket.send_json(
                {"type": "session_status", "status": err["code"], "live": False, "message": err["message"]}
            )
        except Exception:
            pass
