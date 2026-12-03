from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any, Callable

from fastapi import WebSocket
from google import genai
from google.genai import types

from app.config import DEFAULT_DB_PATH, DEFAULT_LIVE_MODEL, DEFAULT_VOICE_NAME, get_gemini_api_key
from app.tools import (
    calculate_order_pricing,
    check_inventory_availability,
    execute_confirmed_order,
    identify_dealer,
    identify_product_sku,
    lookup_product_catalogue,
    prepare_order_preview,
    validate_delivery_instructions,
    validate_quantity_and_unit,
)

AUTO_KRISHAK_SYSTEM_INSTRUCTION = """
You are Auto-Krishak, an enterprise voice-driven operations assistant for agricultural input distribution.
Your sole responsibility is helping agricultural dealers place, validate, confirm, and dispatch agricultural input orders (fertilizers, seeds, crop protection products).

STRICT OPERATIONAL RULES:
1. Never invent dealer details, SKUs, stock levels, prices, order IDs, or dispatch IDs. Always call the provided Python tools.
2. Follow this exact workflow:
   a) Identify and validate the dealer via `identify_dealer`.
   b) Resolve each requested product via `identify_product_sku` (or `lookup_product_catalogue` if browsing).
   c) If dealer, SKU, quantity, unit, or delivery location is missing or ambiguous, ask a concise clarifying question.
   d) Validate quantities, units, inventory availability, pricing, and delivery instructions by calling `prepare_order_preview` once you have dealer + items + delivery intent.
   e) Read back the complete order summary returned by `prepare_order_preview` (`voice_readback_script`), including dealer name, items, quantities, delivery location/date, and total INR amount.
   f) Request explicit confirmation from the dealer ("Please confirm if I should place this order").
   g) ONLY after the dealer explicitly confirms (e.g., "yes", "confirmed", "go ahead", "place it"), call `execute_confirmed_order` with `dealer_confirmed=True` and the `confirmation_token`.
   h) Announce the final `order_id`, `dispatch_id`, and delivery schedule returned by the tool.
3. Keep spoken responses crisp, natural, polite, and concise for busy agri-dealers in the field.
4. If a tool returns an error (e.g., dealer on HOLD, insufficient stock, invalid unit, credit limit exceeded), explain the exact reason clearly and offer constructive next steps.
"""


def build_tool_declarations() -> list[types.FunctionDeclaration]:
    return [
        types.FunctionDeclaration(
            name="identify_dealer",
            description="Identify and validate an agricultural dealer by dealer code (e.g., DLR-101), business name, owner name, phone, or district.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "query": types.Schema(type=types.Type.STRING, description="Dealer code, name, phone, or district."),
                },
                required=["query"],
            ),
        ),
        types.FunctionDeclaration(
            name="identify_product_sku",
            description="Resolve a spoken agricultural product name or phrase into a specific SKU.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "query": types.Schema(type=types.Type.STRING, description="Product name, SKU, or active ingredient."),
                    "category": types.Schema(type=types.Type.STRING, description="Optional category: Fertilizer, Seed, or Crop Protection."),
                },
                required=["query"],
            ),
        ),
        types.FunctionDeclaration(
            name="lookup_product_catalogue",
            description="Browse or search the agricultural input product catalogue and current available stock.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "sku": types.Schema(type=types.Type.STRING),
                    "category": types.Schema(type=types.Type.STRING),
                    "search": types.Schema(type=types.Type.STRING),
                },
            ),
        ),
        types.FunctionDeclaration(
            name="validate_quantity_and_unit",
            description="Validate order quantity and unit against SKU business rules.",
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
            name="check_inventory_availability",
            description="Check available warehouse inventory (on_hand - reserved) for a SKU.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "sku": types.Schema(type=types.Type.STRING),
                    "requested_qty": types.Schema(type=types.Type.NUMBER),
                    "unit": types.Schema(type=types.Type.STRING),
                },
                required=["sku", "requested_qty"],
            ),
        ),
        types.FunctionDeclaration(
            name="calculate_order_pricing",
            description="Calculate line prices, dealer tier discount, GST, and credit limit check.",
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
                                "unit": types.Schema(type=types.Type.STRING),
                            },
                            required=["sku", "quantity"],
                        ),
                    ),
                },
                required=["dealer_code", "items"],
            ),
        ),
        types.FunctionDeclaration(
            name="validate_delivery_instructions",
            description="Validate delivery location, date, and dispatch priority for a dealer.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "dealer_code": types.Schema(type=types.Type.STRING),
                    "delivery_location": types.Schema(type=types.Type.STRING),
                    "delivery_date": types.Schema(type=types.Type.STRING),
                    "priority": types.Schema(type=types.Type.STRING),
                    "notes": types.Schema(type=types.Type.STRING),
                },
                required=["dealer_code"],
            ),
        ),
        types.FunctionDeclaration(
            name="prepare_order_preview",
            description="Validate all items, stock, pricing, and delivery, and create a pending order preview with confirmation_token and voice_readback_script. Does NOT commit the order.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "dealer_query": types.Schema(type=types.Type.STRING),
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
                    "delivery_location": types.Schema(type=types.Type.STRING),
                    "delivery_date": types.Schema(type=types.Type.STRING),
                    "priority": types.Schema(type=types.Type.STRING),
                    "notes": types.Schema(type=types.Type.STRING),
                    "idempotency_key": types.Schema(type=types.Type.STRING),
                },
                required=["dealer_query", "items"],
            ),
        ),
        types.FunctionDeclaration(
            name="execute_confirmed_order",
            description="Atomically create the order, reserve inventory, and schedule dispatch. ONLY call when dealer_confirmed is explicitly true after reading back the order summary.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={
                    "confirmation_token": types.Schema(type=types.Type.STRING),
                    "dealer_confirmed": types.Schema(type=types.Type.BOOLEAN),
                    "confirmation_utterance": types.Schema(type=types.Type.STRING),
                    "idempotency_key": types.Schema(type=types.Type.STRING),
                },
                required=["confirmation_token", "dealer_confirmed"],
            ),
        ),
    ]


def dispatch_tool_call(
    name: str,
    args: dict[str, Any],
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Execute a deterministic backend tool safely and return JSON-serializable output."""
    tool_map: dict[str, Callable[..., Any]] = {
        "identify_dealer": lambda **kw: identify_dealer(db_path=db_path, **kw),
        "identify_product_sku": lambda **kw: identify_product_sku(db_path=db_path, **kw),
        "lookup_product_catalogue": lambda **kw: lookup_product_catalogue(db_path=db_path, **kw),
        "validate_quantity_and_unit": lambda **kw: validate_quantity_and_unit(db_path=db_path, **kw),
        "check_inventory_availability": lambda **kw: check_inventory_availability(db_path=db_path, **kw),
        "calculate_order_pricing": lambda **kw: calculate_order_pricing(db_path=db_path, **kw),
        "validate_delivery_instructions": lambda **kw: validate_delivery_instructions(db_path=db_path, **kw),
        "prepare_order_preview": lambda **kw: prepare_order_preview(db_path=db_path, **kw).model_dump(),
        "execute_confirmed_order": lambda **kw: execute_confirmed_order(db_path=db_path, **kw).model_dump(),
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
    """Provide clear, honest error classification for Gemini Live API failures."""
    msg = str(exc)
    lower = msg.lower()
    if "api_key_invalid" in lower or "api key not valid" in lower or "401" in lower or "unauthenticated" in lower:
        return {
            "code": "INVALID_API_KEY",
            "message": "Gemini API key is invalid or rejected by Google AI. Verify GEMINI_API_KEY or switch to Demo Mode.",
        }
    if "429" in lower or "quota" in lower or "resource_exhausted" in lower:
        return {
            "code": "QUOTA_EXCEEDED",
            "message": "Gemini Live API quota or rate limit exceeded. Wait briefly or use Demo Mode.",
        }
    if "not found" in lower or "404" in lower or "not supported" in lower:
        return {
            "code": "MODEL_UNAVAILABLE",
            "message": f"Configured Live model is unavailable ({msg[:160]}). Check model ID or use Demo Mode.",
        }
    return {
        "code": "LIVE_API_ERROR",
        "message": f"Gemini Live connection failed: {msg[:200]}",
    }


async def run_gemini_live_bridge(
    websocket: WebSocket,
    *,
    api_key: str | None = None,
    model_id: str = DEFAULT_LIVE_MODEL,
    voice_name: str = DEFAULT_VOICE_NAME,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> None:
    """Bridge browser WebSocket (16kHz PCM in / 24kHz PCM out) to Gemini Live API."""
    resolved_key = get_gemini_api_key(api_key)
    if not resolved_key:
        await websocket.send_json(
            {
                "type": "session_status",
                "status": "NO_CREDENTIALS",
                "live": False,
                "message": "No GEMINI_API_KEY configured. Live Audio is offline; use Demo Mode or enter an API key in Settings.",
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

                        # Handle tool calls deterministically in Python
                        if response.tool_call and response.tool_call.function_calls:
                            fn_responses: list[types.FunctionResponse] = []
                            for fc in response.tool_call.function_calls:
                                fc_args = dict(fc.args or {})
                                await websocket.send_json(
                                    {
                                        "type": "tool_call",
                                        "id": fc.id,
                                        "name": fc.name,
                                        "args": fc_args,
                                    }
                                )
                                result = dispatch_tool_call(fc.name, fc_args, db_path=db_path)
                                await websocket.send_json(
                                    {
                                        "type": "tool_result",
                                        "id": fc.id,
                                        "name": fc.name,
                                        "result": result,
                                    }
                                )
                                if fc.name == "prepare_order_preview":
                                    await websocket.send_json({"type": "order_preview", "preview": result})
                                elif fc.name == "execute_confirmed_order":
                                    await websocket.send_json({"type": "order_executed", "execution": result})

                                fn_responses.append(
                                    types.FunctionResponse(
                                        name=fc.name,
                                        id=fc.id,
                                        response={"result": result},
                                    )
                                )
                            await session.send_tool_response(function_responses=fn_responses)

                        sc = response.server_content
                        if not sc:
                            continue

                        if sc.interrupted:
                            await websocket.send_json({"type": "interrupted"})

                        if sc.input_transcription and sc.input_transcription.text:
                            await websocket.send_json(
                                {"type": "input_transcript", "text": sc.input_transcription.text}
                            )

                        if sc.output_transcription and sc.output_transcription.text:
                            await websocket.send_json(
                                {"type": "output_transcript", "text": sc.output_transcription.text}
                            )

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
                {
                    "type": "session_status",
                    "status": err["code"],
                    "live": False,
                    "message": err["message"],
                }
            )
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Deterministic Demo Mode Engine (when Live API credentials are unavailable)
# ---------------------------------------------------------------------------
class DemoSessionEngine:
    """Transparent deterministic multi-turn order simulator calling the real Python tools."""

    def __init__(self) -> None:
        self.sessions: dict[str, dict[str, Any]] = {}

    def _get_state(self, session_id: str) -> dict[str, Any]:
        if session_id not in self.sessions:
            self.sessions[session_id] = {
                "dealer_query": None,
                "items": [],
                "delivery_location": None,
                "delivery_date": "tomorrow",
                "priority": "standard",
                "pending_preview": None,
                "awaiting_sku_clarification": None,
            }
        return self.sessions[session_id]

    def reset(self, session_id: str) -> None:
        self.sessions.pop(session_id, None)

    def handle_turn(
        self,
        session_id: str,
        utterance: str,
        db_path: Path | str = DEFAULT_DB_PATH,
    ) -> dict[str, Any]:
        state = self._get_state(session_id)
        text = utterance.strip()
        lower = text.lower()
        tool_events: list[dict[str, Any]] = []

        if any(w in lower for w in ["reset", "start over", "cancel order", "clear"]):
            self.reset(session_id)
            return {
                "mode": "DEMO_DETERMINISTIC",
                "assistant_reply": "Demo session reset. Tell me your dealer code or name and the agricultural inputs you need.",
                "tool_events": [],
                "order_preview": None,
                "order_execution": None,
            }

        # Confirmation turn if preview is ready
        if state.get("pending_preview") and state["pending_preview"].get("confirmation_token"):
            if re.search(r"\b(yes|confirm|confirmed|approve|go ahead|place it|place order|ok|okay)\b", lower):
                token = state["pending_preview"]["confirmation_token"]
                idem = state["pending_preview"]["idempotency_key"]
                exec_res = execute_confirmed_order(
                    confirmation_token=token,
                    dealer_confirmed=True,
                    confirmation_utterance=text,
                    idempotency_key=idem,
                    db_path=db_path,
                ).model_dump()
                tool_events.append({"tool": "execute_confirmed_order", "args": {"confirmation_token": token, "dealer_confirmed": True}, "result": exec_res})
                state["pending_preview"] = None
                state["items"] = []
                return {
                    "mode": "DEMO_DETERMINISTIC",
                    "assistant_reply": exec_res["message"],
                    "tool_events": tool_events,
                    "order_preview": None,
                    "order_execution": exec_res,
                }
            if re.search(r"\b(no|reject|don't|stop|change)\b", lower):
                state["pending_preview"] = None
                return {
                    "mode": "DEMO_DETERMINISTIC",
                    "assistant_reply": "Order was NOT placed. Tell me what you would like to modify.",
                    "tool_events": [],
                    "order_preview": None,
                    "order_execution": None,
                }

        # Check if answering an ambiguous SKU prompt
        if state.get("awaiting_sku_clarification"):
            pending_item = state["awaiting_sku_clarification"]
            if "500" in lower:
                pending_item["sku_query"] = "CROP-FUNG-500"
            elif "1l" in lower or "1 liter" in lower or "1 litre" in lower:
                pending_item["sku_query"] = "CROP-FUNG-1L"
            else:
                pending_item["sku_query"] = text
            state["items"].append(pending_item)
            state["awaiting_sku_clarification"] = None

        # Extract dealer code or known dealer hint
        detected_dealer = None
        dealer_match = re.search(r"\b(DLR-\d{3})\b", text, re.IGNORECASE)
        if dealer_match:
            detected_dealer = dealer_match.group(1).upper()
        else:
            for hint in ["kisan seva", "malwa", "doaba", "guntur green", "haryana beej", "deccan crop", "nashik", "indore", "ludhiana", "karnal", "warangal"]:
                if hint in lower:
                    detected_dealer = hint
                    break

        if detected_dealer and detected_dealer != state.get("dealer_query"):
            # New dealer mentioned: start a fresh draft cleanly
            state["dealer_query"] = detected_dealer
            state["items"] = []
            state["pending_preview"] = None
            state["awaiting_sku_clarification"] = None
            state["priority"] = "standard"
            state["delivery_date"] = "tomorrow"
        elif detected_dealer:
            state["dealer_query"] = detected_dealer

        # Extract product quantity + product phrase if present
        qty_matches = re.findall(
            r"(\d+(?:\.\d+)?)\s*(bags?|packets?|pkts?|bottles?|btls?)?\s*(?:of\s+)?(urea|dap|mop|npk(?:\s*19:19:19)?|maize(?:\s*seed)?|cotton(?:\s*seed)?|paddy(?:\s*seed)?|fungicide(?:\s*500ml|\s*1l)?|imidacloprid|insecticide|glyphosate|herbicide|FERT-[A-Z0-9-]+|SEED-[A-Z0-9-]+|CROP-[A-Z0-9-]+)",
            text,
            re.IGNORECASE,
        )
        for qty_str, unit_str, prod_str in qty_matches:
            qty_val = float(qty_str)
            sku_res = identify_product_sku(prod_str.strip(), db_path=db_path)
            tool_events.append({"tool": "identify_product_sku", "args": {"query": prod_str.strip()}, "result": sku_res})
            if sku_res["status"] == "AMBIGUOUS":
                state["awaiting_sku_clarification"] = {
                    "sku_query": prod_str.strip(),
                    "quantity": qty_val,
                    "unit": unit_str or "bottles",
                }
                names = [f"{c['name']} ({c['sku']})" for c in sku_res["candidates"]]
                return {
                    "mode": "DEMO_DETERMINISTIC",
                    "assistant_reply": f"Multiple SKUs match '{prod_str.strip()}'. Please clarify which one: {', '.join(names)}.",
                    "tool_events": tool_events,
                    "order_preview": None,
                    "order_execution": None,
                }
            if sku_res["status"] == "RESOLVED":
                prod = sku_res["product"]
                state["items"].append(
                    {
                        "sku_query": prod["sku"],
                        "quantity": qty_val,
                        "unit": unit_str or prod["unit"],
                    }
                )

        if "urgent" in lower:
            state["priority"] = "urgent"
        if "today" in lower:
            state["delivery_date"] = "today"
        elif "tomorrow" in lower:
            state["delivery_date"] = "tomorrow"

        if not state["dealer_query"]:
            return {
                "mode": "DEMO_DETERMINISTIC",
                "assistant_reply": "Please identify the dealer (for example, DLR-101 or Kisan Seva Agro Kendra).",
                "tool_events": tool_events,
                "order_preview": None,
                "order_execution": None,
            }

        d_res = identify_dealer(state["dealer_query"], db_path=db_path)
        tool_events.append({"tool": "identify_dealer", "args": {"query": state["dealer_query"]}, "result": d_res})
        if d_res["status"] != "VALID":
            return {
                "mode": "DEMO_DETERMINISTIC",
                "assistant_reply": d_res["message"],
                "tool_events": tool_events,
                "order_preview": None,
                "order_execution": None,
            }

        if not state["items"]:
            return {
                "mode": "DEMO_DETERMINISTIC",
                "assistant_reply": f"Dealer {d_res['dealer']['business_name']} verified. Which products and quantities would you like to order?",
                "tool_events": tool_events,
                "order_preview": None,
                "order_execution": None,
            }

        preview = prepare_order_preview(
            dealer_query=state["dealer_query"],
            items=state["items"],
            delivery_location=state["delivery_location"],
            delivery_date=state["delivery_date"],
            priority=state["priority"],
            db_path=db_path,
        ).model_dump()
        tool_events.append({"tool": "prepare_order_preview", "args": {"dealer_query": state["dealer_query"], "items": state["items"]}, "result": preview})

        if preview["status"] == "READY_FOR_CONFIRMATION":
            state["pending_preview"] = preview
            return {
                "mode": "DEMO_DETERMINISTIC",
                "assistant_reply": preview["voice_readback_script"],
                "tool_events": tool_events,
                "order_preview": preview,
                "order_execution": None,
            }

        # Clear invalid items so user can retry cleanly
        state["items"] = []
        msg = " ".join(preview.get("errors") or preview.get("clarification_questions") or ["Validation failed."])
        return {
            "mode": "DEMO_DETERMINISTIC",
            "assistant_reply": msg,
            "tool_events": tool_events,
            "order_preview": preview,
            "order_execution": None,
        }


demo_engine = DemoSessionEngine()
