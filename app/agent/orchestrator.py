from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.config import DEFAULT_DB_PATH
from app.db.connection import db_transaction, get_connection, new_id, utc_now_iso
from app.services.audit_service import record_audit_event
from app.services.dealer_service import identify_dealer
from app.services.gemini_service import (
    ExtractedOrderPayload,
    detect_language_from_text,
    extract_order_with_gemini,
)
from app.services.inventory_service import check_stock_for_distributor
from app.services.order_service import (
    approve_or_reject_order,
    validate_and_stage_order,
)
from app.services.pricing_service import calculate_order_quote
from app.services.product_resolution_service import resolve_product_phrase, validate_quantity_and_unit

LOCALIZED_MESSAGES: dict[str, dict[str, str]] = {
    "en-IN": {
        "ask_dealer": "Please identify the dealer code or registered retailer name.",
        "ask_items": "Which agricultural inputs and quantities would you like to order?",
        "ask_qty": "Please specify the quantity for {product}.",
        "ambiguous_sku": "Multiple products match '{query}'. Please select one: {options}.",
        "partial_stock": "Only {avail:g} {unit} of {name} available (requested {req:g}). Shall I stage a partial order for {avail:g} {unit} with {short:g} {unit} backordered?",
        "approved": "Order {order_ref} approved and confirmed. Stock reserved and fulfilment scheduled.",
        "rejected_partial": "Partial order was not staged. Please adjust quantities or contact depot manager.",
    },
    "te-IN": {
        "ask_dealer": "దయచేసి డీలర్ కోడ్ లేదా రిటైలర్ పేరును తెలపండి.",
        "ask_items": "మీకు ఏ ఉత్పత్తులు మరియు ఎంత పరిమాణం కావాలో చెప్పండి.",
        "ask_qty": "{product} కోసం పరిమాణం తెలపండి.",
        "ambiguous_sku": "'{query}' కు ఒకటి కంటే ఎక్కువ ఉత్పత్తులు సరిపోలుతున్నాయి. దయచేసి ఎంచుకోండి: {options}.",
        "partial_stock": "{name} స్టాక్ {avail:g} {unit} మాత్రమే అందుబాటులో ఉంది (మీరు {req:g} అడిగారు). అందుబాటులో ఉన్న {avail:g} {unit} తో పాక్షిక ఆర్డర్ సిద్ధం చేయాలా?",
        "approved": "ఆర్డర్ {order_ref} ఆమోదించబడింది మరియు నిర్ధారించబడింది. స్టాక్ రిజర్వ్ చేయబడింది.",
        "rejected_partial": "పాక్షిక ఆర్డర్ నిలిపివేయబడింది.",
    },
    "ta-IN": {
        "ask_dealer": "தயவுசெய்து டீலர் குறியீடு அல்லது கடை பெயரை குறிப்பிடவும்.",
        "ask_items": "எந்த பொருட்கள் மற்றும் எவ்வளவு அளவு தேவை என்பதை தெரிவிக்கவும்.",
        "ask_qty": "{product} எவ்வளவு அளவு தேவை?",
        "ambiguous_sku": "'{query}' க்கு பல தயாரிப்புகள் பொருந்துகின்றன. ஒன்றை தேர்ந்தெடுக்கவும்: {options}.",
        "partial_stock": "{name} கையிருப்பு {avail:g} {unit} மட்டுமே உள்ளது (கேட்டது {req:g}). {avail:g} {unit} பகுதி ஆர்டராக பதிவு செய்யலாமா?",
        "approved": "ஆர்டர் {order_ref} அங்கீகரிக்கப்பட்டு உறுதி செய்யப்பட்டது.",
        "rejected_partial": "பகுதி ஆர்டர் நிறுத்தப்பட்டது.",
    },
    "hi-IN": {
        "ask_dealer": "कृपया डीलर कोड या पंजीकृत दुकान का नाम बताएं।",
        "ask_items": "कृपया बताएं कि आपको कौन सा उत्पाद और कितनी मात्रा में चाहिए।",
        "ask_qty": "{product} की मात्रा बताएं।",
        "ambiguous_sku": "'{query}' से कई उत्पाद मेल खाते हैं। कृपया सही पैक चुनें: {options}।",
        "partial_stock": "{name} का केवल {avail:g} {unit} स्टॉक उपलब्ध है (मांग: {req:g} {unit})। क्या मैं उपलब्ध {avail:g} {unit} का आंशिक ऑर्डर तैयार करूं ({short:g} {unit} बैकऑर्डर रहेगा)?",
        "approved": "ऑर्डर {order_ref} स्वीकृत और कन्फर्म हो गया है। स्टॉक आरक्षित कर दिया गया है।",
        "rejected_partial": "आंशिक ऑर्डर आगे नहीं बढ़ाया गया।",
    },
    "mr-IN": {
        "ask_dealer": "कृपया डीलर कोड किंवा नोंदणीकृत दुकानाचे नाव सांगा.",
        "ask_items": "तुम्हाला कोणती उत्पादने आणि किती प्रमाणात हवी आहेत ते सांगा.",
        "ask_qty": "{product} चे प्रमाण सांगा.",
        "ambiguous_sku": "'{query}' साठी एकापेक्षा जास्त उत्पादने जुळतात. कृपया अचूक उत्पादन निवडा: {options}.",
        "partial_stock": "{name} चा फक्त {avail:g} {unit} साठा उपलब्ध आहे (मागणी {req:g} {unit}). उपलब्ध {avail:g} {unit} साठी आंशिक ऑर्डर तयार करू का?",
        "approved": "ऑर्डर {order_ref} मंजूर व निश्चित झाली आहे. साठा राखीव ठेवला आहे.",
        "rejected_partial": "आंशिक ऑर्डर पुढे पाठवली नाही.",
    },
}


def _msg(lang: str, key: str, **kwargs: Any) -> str:
    table = LOCALIZED_MESSAGES.get(lang, LOCALIZED_MESSAGES["en-IN"])
    tmpl = table.get(key, LOCALIZED_MESSAGES["en-IN"][key])
    return tmpl.format(**kwargs)


def run_agent_turn(
    *,
    distributor_id: str,
    utterance: str,
    ui_language: str = "en-IN",
    state_code: str = "MH",
    dealer_code: str | None = None,
    conversation_id: str | None = None,
    idempotency_key: str | None = None,
    allow_partial_fulfilment: bool = False,
    channel: str = "TEXT",
    audio_bytes: bytes | None = None,
    audio_mime_type: str = "audio/wav",
    image_bytes: bytes | None = None,
    image_mime_type: str = "image/jpeg",
    actor_user_id: str | None = None,
    actor_role: str | None = None,
    correlation_id: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """
    Explicit 13-node agentic orchestration workflow:
    ConversationInputNode -> LanguageDetectionNode -> IntentRecognitionNode ->
    OrderExtractionNode -> ProductResolutionNode -> MissingFieldDetectionNode ->
    DealerPolicyValidationNode -> InventoryValidationNode -> PricingValidationNode ->
    ClarificationNode / ApprovalNode / OrderExecutionNode -> AuditNode.
    """
    conv_id = conversation_id or new_id("CONV")
    now = utc_now_iso()
    node_trace: list[dict[str, Any]] = []

    # Load or initialize conversation state (ensure row exists before any order FK references it)
    with db_transaction(db_path) as conn:
        conv_row = conn.execute(
            "SELECT * FROM conversations WHERE conversation_id = ?", (conv_id,)
        ).fetchone()
        if conv_row:
            wf_state = json.loads(conv_row["workflow_state_json"])
        else:
            wf_state = {}
            conn.execute(
                """
                INSERT INTO conversations (
                    conversation_id, distributor_id, dealer_code, user_id, ui_language,
                    detected_language, state_code, channel, current_node, workflow_state_json,
                    status, created_at, updated_at
                ) VALUES (?, ?, NULL, ?, ?, ?, ?, ?, 'ConversationInputNode', '{}', 'ACTIVE', ?, ?)
                """,
                (conv_id, distributor_id, actor_user_id, ui_language, ui_language, state_code, channel, now, now),
            )

    if dealer_code and not wf_state.get("dealer_query"):
        wf_state["dealer_query"] = dealer_code

    # Node 1: ConversationInputNode
    node_trace.append({"node": "ConversationInputNode", "status": "OK", "channel": channel})

    # Node 2: LanguageDetectionNode (preserve active conversation language on ASCII SKU/confirmation replies)
    prev_conv_lang = conv_row["detected_language"] if conv_row else None
    is_short_sku_or_ack = bool(
        re.fullmatch(r"[A-Z0-9-]+", utterance.strip(), re.IGNORECASE)
        or wf_state.get("awaiting_clarification")
        or wf_state.get("awaiting_partial_confirmation")
    )
    detected_lang = (
        prev_conv_lang
        if (is_short_sku_or_ack and prev_conv_lang and not re.search(r"[\u0900-\u0CFF]", utterance))
        else detect_language_from_text(utterance, fallback=prev_conv_lang or ui_language)
    )
    node_trace.append({"node": "LanguageDetectionNode", "status": "OK", "ui_language": ui_language, "detected_language": detected_lang})

    # Handle clarification reply or partial confirmation continuation before fresh extraction
    if wf_state.get("awaiting_partial_confirmation"):
        lower = utterance.strip().lower()
        affirmatives = {"yes", "ok", "okay", "proceed", "partial", "confirm", "हाँ", "हां", "होय", "అవును", "ஆம்"}
        negatives = {"no", "cancel", "नहीं", "नको", "వద్దు", "வேண்டாம்"}
        words = set(re.split(r"[\s,!.।?]+", lower))
        if words & affirmatives or re.search(r"\b(yes|ok|okay|proceed|partial|confirm)\b", lower):
            allow_partial_fulfilment = True
            wf_state["awaiting_partial_confirmation"] = False
            extracted = ExtractedOrderPayload(
                detected_language=detected_lang,  # type: ignore[arg-type]
                intent="NEW_ORDER",
                dealer_query=wf_state.get("dealer_query"),
                items=[],
            )
            extraction_source = "STATE_CONTINUATION"
        elif words & negatives or re.search(r"\b(no|cancel)\b", lower):
            wf_state.clear()
            reply = _msg(detected_lang, "rejected_partial")
            _persist_turn(db_path, conv_id, distributor_id, dealer_code, actor_user_id, ui_language, detected_lang, state_code, channel, "AuditNode", wf_state, utterance, reply, node_trace, correlation_id)
            return {
                "conversation_id": conv_id,
                "detected_language": detected_lang,
                "current_node": "AuditNode",
                "assistant_reply": reply,
                "node_trace": node_trace,
                "order": None,
            }
        else:
            extracted, extraction_source = extract_order_with_gemini(
                utterance,
                ui_language=ui_language,
                audio_bytes=audio_bytes,
                audio_mime_type=audio_mime_type,
                image_bytes=image_bytes,
                image_mime_type=image_mime_type,
                correlation_id=correlation_id,
            )
    elif wf_state.get("awaiting_clarification"):
        extracted = ExtractedOrderPayload(
            detected_language=detected_lang,  # type: ignore[arg-type]
            intent="CLARIFICATION_REPLY",
            dealer_query=wf_state.get("dealer_query"),
            items=[],
        )
        extraction_source = "CLARIFICATION_CONTINUATION"
    else:
        extracted, extraction_source = extract_order_with_gemini(
            utterance,
            ui_language=ui_language,
            audio_bytes=audio_bytes,
            audio_mime_type=audio_mime_type,
            image_bytes=image_bytes,
            image_mime_type=image_mime_type,
            correlation_id=correlation_id,
        )

    if extracted.transcript_text and not utterance.strip():
        utterance = extracted.transcript_text
    if (audio_bytes or image_bytes) and extracted.detected_language:
        detected_lang = extracted.detected_language

    # Node 3: IntentRecognitionNode
    node_trace.append({"node": "IntentRecognitionNode", "status": "OK", "intent": extracted.intent})

    # Node 4: OrderExtractionNode
    node_trace.append({
        "node": "OrderExtractionNode",
        "status": "OK",
        "source": extraction_source,
        "extracted_items_count": len(extracted.items),
    })

    if extracted.dealer_query:
        wf_state["dealer_query"] = extracted.dealer_query
    if extracted.crop_hint:
        wf_state["crop_code"] = extracted.crop_hint

    # Handle pending ambiguous product clarification reply
    if wf_state.get("awaiting_clarification"):
        pending = wf_state["awaiting_clarification"]
        cand_pick = None
        q_norm = utterance.strip().lower()
        for c in pending["candidates"]:
            if c["sku"].lower() in q_norm or (
                "500" in q_norm and "500" in c["sku"].lower()
            ) or (
                ("1l" in q_norm or "1 l" in q_norm or "1 लिटर" in q_norm or "1 लीटर" in q_norm) and "1l" in c["sku"].lower()
            ):
                cand_pick = c["sku"]
                break
        if cand_pick:
            wf_state.setdefault("resolved_items", []).append({
                "sku_query": cand_pick,
                "quantity": pending["quantity"],
                "unit": pending["unit"],
            })
            wf_state["awaiting_clarification"] = None
        else:
            # Re-attempt resolution directly against user's clarification text
            wf_state.setdefault("resolved_items", []).append({
                "sku_query": utterance.strip(),
                "quantity": pending["quantity"],
                "unit": pending["unit"],
            })
            wf_state["awaiting_clarification"] = None

    # Handle approval decision if an order is already staged in PENDING_APPROVAL
    if extracted.intent == "APPROVE_ORDER" and wf_state.get("pending_order_id"):
        if actor_role not in {"PLATFORM_ADMIN", "DISTRIBUTOR_ADMIN", "DISTRIBUTOR_MANAGER"}:
            reply = "Authorized manager/admin approval is required to commit this order. Please review in the Orders or Approval panel."
            node_trace.append({"node": "ApprovalNode", "status": "BLOCKED_UNAUTHORIZED_ROLE", "actor_role": actor_role})
            node_trace.append({"node": "AuditNode", "status": "LOGGED"})
            _persist_turn(db_path, conv_id, distributor_id, wf_state.get("dealer_query"), actor_user_id, ui_language, detected_lang, state_code, channel, "ApprovalNode", wf_state, utterance, reply, node_trace, correlation_id)
            return {
                "conversation_id": conv_id,
                "detected_language": detected_lang,
                "current_node": "ApprovalNode",
                "assistant_reply": reply,
                "node_trace": node_trace,
                "order_id": wf_state["pending_order_id"],
                "approval_required": True,
            }
        approved_order = approve_or_reject_order(
            order_id=wf_state["pending_order_id"],
            distributor_id=distributor_id,
            decision="APPROVED",
            notes="Approved via conversational workflow",
            approver_user_id=actor_user_id or "USR-WEST-MGR",
            approver_role=actor_role,
            correlation_id=correlation_id,
            db_path=db_path,
        )
        wf_state["pending_order_id"] = None
        wf_state["resolved_items"] = []
        reply = _msg(detected_lang, "approved", order_ref=approved_order["order_ref"])
        node_trace.append({"node": "ApprovalNode", "status": "APPROVED"})
        node_trace.append({"node": "OrderExecutionNode", "status": "CONFIRMED", "order_id": approved_order["order_id"]})
        node_trace.append({"node": "AuditNode", "status": "LOGGED"})
        _persist_turn(db_path, conv_id, distributor_id, approved_order["dealer_code"], actor_user_id, ui_language, detected_lang, state_code, channel, "OrderExecutionNode", wf_state, utterance, reply, node_trace, correlation_id)
        return {
            "conversation_id": conv_id,
            "detected_language": detected_lang,
            "current_node": "OrderExecutionNode",
            "assistant_reply": reply,
            "node_trace": node_trace,
            "order": approved_order,
        }

    # Node 5: ProductResolutionNode for newly extracted items
    resolved_items: list[dict[str, Any]] = list(wf_state.get("resolved_items") or [])
    for item in extracted.items:
        res = resolve_product_phrase(item.product_phrase, language_code=detected_lang, db_path=db_path)
        if res["status"] == "AMBIGUOUS":
            node_trace.append({"node": "ProductResolutionNode", "status": "AMBIGUOUS", "query": item.product_phrase, "candidates": [c["sku"] for c in res["candidates"]]})
            node_trace.append({"node": "ClarificationNode", "status": "TRIGGERED"})
            wf_state["awaiting_clarification"] = {
                "query": item.product_phrase,
                "quantity": item.quantity or 1,
                "unit": item.unit or res["candidates"][0]["unit"],
                "candidates": [{"sku": c["sku"], "name": c["name"], "pack_size": c["pack_size"], "unit": c["unit"]} for c in res["candidates"]],
            }
            options = ", ".join(f"{c['name']} ({c['sku']})" for c in res["candidates"])
            reply = _msg(detected_lang, "ambiguous_sku", query=item.product_phrase, options=options)
            _persist_turn(db_path, conv_id, distributor_id, wf_state.get("dealer_query"), actor_user_id, ui_language, detected_lang, state_code, channel, "ClarificationNode", wf_state, utterance, reply, node_trace, correlation_id)
            return {
                "conversation_id": conv_id,
                "detected_language": detected_lang,
                "current_node": "ClarificationNode",
                "assistant_reply": reply,
                "clarification": wf_state["awaiting_clarification"],
                "node_trace": node_trace,
                "order": None,
            }
        if res["status"] != "RESOLVED":
            node_trace.append({"node": "ProductResolutionNode", "status": res["status"], "query": item.product_phrase})
            node_trace.append({"node": "ClarificationNode", "status": "NOT_FOUND"})
            _persist_turn(db_path, conv_id, distributor_id, wf_state.get("dealer_query"), actor_user_id, ui_language, detected_lang, state_code, channel, "ClarificationNode", wf_state, utterance, res["message"], node_trace, correlation_id)
            return {
                "conversation_id": conv_id,
                "detected_language": detected_lang,
                "current_node": "ClarificationNode",
                "assistant_reply": res["message"],
                "node_trace": node_trace,
                "order": None,
            }
        if item.quantity is None:
            reply = _msg(detected_lang, "ask_qty", product=res["product"]["name"])
            node_trace.append({"node": "MissingFieldDetectionNode", "status": "MISSING_QUANTITY", "sku": res["sku"]})
            _persist_turn(db_path, conv_id, distributor_id, wf_state.get("dealer_query"), actor_user_id, ui_language, detected_lang, state_code, channel, "ClarificationNode", wf_state, utterance, reply, node_trace, correlation_id)
            return {
                "conversation_id": conv_id,
                "detected_language": detected_lang,
                "current_node": "ClarificationNode",
                "assistant_reply": reply,
                "node_trace": node_trace,
                "order": None,
            }
        resolved_items.append({
            "sku_query": res["sku"],
            "quantity": item.quantity,
            "unit": item.unit or res["product"]["unit"],
            "confidence": res["confidence"],
            "matched_alias": res["matched_alias"],
        })

    if extracted.items:
        node_trace.append({"node": "ProductResolutionNode", "status": "RESOLVED", "items": resolved_items})

    # Node 6: MissingFieldDetectionNode
    if not wf_state.get("dealer_query"):
        reply = _msg(detected_lang, "ask_dealer")
        wf_state["resolved_items"] = resolved_items
        node_trace.append({"node": "MissingFieldDetectionNode", "status": "MISSING_DEALER"})
        _persist_turn(db_path, conv_id, distributor_id, None, actor_user_id, ui_language, detected_lang, state_code, channel, "ClarificationNode", wf_state, utterance, reply, node_trace, correlation_id)
        return {
            "conversation_id": conv_id,
            "detected_language": detected_lang,
            "current_node": "ClarificationNode",
            "assistant_reply": reply,
            "node_trace": node_trace,
            "order": None,
        }
    if not resolved_items:
        reply = _msg(detected_lang, "ask_items")
        node_trace.append({"node": "MissingFieldDetectionNode", "status": "MISSING_ITEMS"})
        _persist_turn(db_path, conv_id, distributor_id, wf_state.get("dealer_query"), actor_user_id, ui_language, detected_lang, state_code, channel, "ClarificationNode", wf_state, utterance, reply, node_trace, correlation_id)
        return {
            "conversation_id": conv_id,
            "detected_language": detected_lang,
            "current_node": "ClarificationNode",
            "assistant_reply": reply,
            "node_trace": node_trace,
            "order": None,
        }
    node_trace.append({"node": "MissingFieldDetectionNode", "status": "COMPLETE"})

    # Node 7: DealerPolicyValidationNode
    d_res = identify_dealer(wf_state["dealer_query"], distributor_id=distributor_id, db_path=db_path)
    node_trace.append({"node": "DealerPolicyValidationNode", "status": d_res["status"]})
    if d_res["status"] != "VALID":
        _persist_turn(db_path, conv_id, distributor_id, wf_state.get("dealer_query"), actor_user_id, ui_language, detected_lang, state_code, channel, "DealerPolicyValidationNode", wf_state, utterance, d_res["message"], node_trace, correlation_id)
        return {
            "conversation_id": conv_id,
            "detected_language": detected_lang,
            "current_node": "DealerPolicyValidationNode",
            "assistant_reply": d_res["message"],
            "node_trace": node_trace,
            "order": None,
        }

    # Nodes 8, 9, 11, 13 via deterministic stage order
    wf_state["resolved_items"] = resolved_items
    stage_res = validate_and_stage_order(
        distributor_id=distributor_id,
        dealer_query=wf_state["dealer_query"],
        items=resolved_items,
        source_language=detected_lang,
        delivery_date=extracted.delivery_date,
        priority=extracted.priority,
        crop_code=wf_state.get("crop_code"),
        idempotency_key=idempotency_key,
        allow_partial_fulfilment=allow_partial_fulfilment,
        conversation_id=conv_id,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        correlation_id=correlation_id,
        db_path=db_path,
    )

    if stage_res["status"] == "PARTIAL_STOCK_PROPOSAL":
        prop = stage_res["partial_proposals"][0]
        wf_state["awaiting_partial_confirmation"] = True
        reply = _msg(
            detected_lang,
            "partial_stock",
            name=prop["product_name"],
            avail=prop["available_qty"],
            unit=prop["unit"],
            req=prop["requested_qty"],
            short=prop["shortage_qty"],
        )
        node_trace.append({"node": "InventoryValidationNode", "status": "PARTIAL_STOCK", "proposal": prop})
        node_trace.append({"node": "ClarificationNode", "status": "PARTIAL_OFFERED"})
        _persist_turn(db_path, conv_id, distributor_id, d_res["dealer"]["dealer_code"], actor_user_id, ui_language, detected_lang, state_code, channel, "ClarificationNode", wf_state, utterance, reply, node_trace, correlation_id)
        return {
            "conversation_id": conv_id,
            "detected_language": detected_lang,
            "current_node": "ClarificationNode",
            "assistant_reply": reply,
            "partial_proposals": stage_res["partial_proposals"],
            "node_trace": node_trace,
            "order": None,
        }

    if stage_res["status"] == "DUPLICATE_PREVENTED":
        node_trace.append({"node": "OrderExecutionNode", "status": "DUPLICATE_PREVENTED"})
        node_trace.append({"node": "AuditNode", "status": "LOGGED"})
        _persist_turn(db_path, conv_id, distributor_id, d_res["dealer"]["dealer_code"], actor_user_id, ui_language, detected_lang, state_code, channel, "AuditNode", wf_state, utterance, stage_res["message"], node_trace, correlation_id)
        return {
            "conversation_id": conv_id,
            "detected_language": detected_lang,
            "current_node": "AuditNode",
            "status": "DUPLICATE_PREVENTED",
            "assistant_reply": stage_res["message"],
            "node_trace": node_trace,
            "order": stage_res.get("order"),
        }

    if stage_res["status"] != "PENDING_APPROVAL":
        node_trace.append({"node": "InventoryValidationNode", "status": stage_res["status"]})
        wf_state["resolved_items"] = []
        _persist_turn(db_path, conv_id, distributor_id, d_res["dealer"]["dealer_code"], actor_user_id, ui_language, detected_lang, state_code, channel, "ClarificationNode", wf_state, utterance, stage_res["message"], node_trace, correlation_id)
        return {
            "conversation_id": conv_id,
            "detected_language": detected_lang,
            "current_node": "ClarificationNode",
            "assistant_reply": stage_res["message"],
            "node_trace": node_trace,
            "order": None,
        }

    staged_order = stage_res["order"]
    wf_state["pending_order_id"] = staged_order["order_id"]
    wf_state["resolved_items"] = []
    node_trace.append({"node": "InventoryValidationNode", "status": "VALIDATED"})
    node_trace.append({"node": "PricingValidationNode", "status": "CALCULATED", "grand_total_inr": staged_order["grand_total_inr"]})
    node_trace.append({"node": "ApprovalNode", "status": "PENDING_APPROVAL", "order_id": staged_order["order_id"]})
    node_trace.append({"node": "AuditNode", "status": "LOGGED"})

    _persist_turn(db_path, conv_id, distributor_id, staged_order["dealer_code"], actor_user_id, ui_language, detected_lang, state_code, channel, "ApprovalNode", wf_state, utterance, stage_res["readback_script"], node_trace, correlation_id)
    return {
        "conversation_id": conv_id,
        "detected_language": detected_lang,
        "current_node": "ApprovalNode",
        "status": "PENDING_APPROVAL",
        "assistant_reply": stage_res["readback_script"],
        "readback_script": stage_res["readback_script"],
        "extraction_source": extraction_source,
        "node_trace": node_trace,
        "order": staged_order,
    }


def _persist_turn(
    db_path: Path | str,
    conversation_id: str,
    distributor_id: str,
    dealer_code: str | None,
    user_id: str | None,
    ui_language: str,
    detected_language: str,
    state_code: str,
    channel: str,
    current_node: str,
    wf_state: dict[str, Any],
    user_utterance: str,
    assistant_reply: str,
    node_trace: list[dict[str, Any]],
    correlation_id: str | None,
) -> None:
    now = utc_now_iso()
    valid_dealer = dealer_code if (dealer_code and dealer_code.startswith("DLR-")) else None
    with db_transaction(db_path) as conn:
        if valid_dealer:
            exists_d = conn.execute("SELECT 1 FROM dealers WHERE dealer_code = ?", (valid_dealer,)).fetchone()
            if not exists_d:
                valid_dealer = None
        existing = conn.execute("SELECT 1 FROM conversations WHERE conversation_id = ?", (conversation_id,)).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE conversations
                SET dealer_code = COALESCE(?, dealer_code), detected_language = ?, ui_language = ?,
                    state_code = ?, current_node = ?, workflow_state_json = ?, updated_at = ?
                WHERE conversation_id = ?
                """,
                (valid_dealer, detected_language, ui_language, state_code, current_node, json.dumps(wf_state, ensure_ascii=False), now, conversation_id),
            )
        else:
            conn.execute(
                """
                INSERT INTO conversations (
                    conversation_id, distributor_id, dealer_code, user_id, ui_language,
                    detected_language, state_code, channel, current_node, workflow_state_json,
                    status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?)
                """,
                (conversation_id, distributor_id, valid_dealer, user_id, ui_language, detected_language, state_code, channel, current_node, json.dumps(wf_state, ensure_ascii=False), now, now),
            )
        conn.execute(
            "INSERT INTO conversation_messages (conversation_id, role, language_code, content, metadata_json, created_at) VALUES (?, 'retailer', ?, ?, '{}', ?)",
            (conversation_id, detected_language, user_utterance, now),
        )
        conn.execute(
            "INSERT INTO conversation_messages (conversation_id, role, language_code, content, metadata_json, created_at) VALUES (?, 'assistant', ?, ?, ?, ?)",
            (conversation_id, detected_language, assistant_reply, json.dumps({"node_trace": node_trace}, ensure_ascii=False), now),
        )
        record_audit_event(
            conn,
            action="CONVERSATION_TURN",
            entity_type="CONVERSATION",
            entity_id=conversation_id,
            status=current_node,
            distributor_id=distributor_id,
            conversation_id=conversation_id,
            correlation_id=correlation_id,
            actor_user_id=user_id,
            details={"detected_language": detected_language, "current_node": current_node},
            provenance="USER_ENTERED",
        )


def get_conversation_history(
    conversation_id: str,
    *,
    distributor_id: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any] | None:
    conn = get_connection(db_path)
    try:
        conv = conn.execute(
            "SELECT * FROM conversations WHERE conversation_id = ? AND distributor_id = ?",
            (conversation_id, distributor_id),
        ).fetchone()
        if not conv:
            return None
        msgs = conn.execute(
            "SELECT * FROM conversation_messages WHERE conversation_id = ? ORDER BY id ASC",
            (conversation_id,),
        ).fetchall()
        out = dict(conv)
        out["workflow_state"] = json.loads(conv["workflow_state_json"] or "{}")
        out["messages"] = [
            {**dict(m), "metadata": json.loads(m["metadata_json"] or "{}")}
            for m in msgs
        ]
        return out
    finally:
        conn.close()
