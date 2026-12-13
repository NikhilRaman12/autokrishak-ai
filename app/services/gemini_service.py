from __future__ import annotations

import json
import re
import unicodedata
from typing import Any, Literal, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.config import (
    DEFAULT_TEXT_MODEL,
    GEMINI_MAX_RETRIES,
    GEMINI_TIMEOUT_SECONDS,
    get_gemini_api_key,
)
from app.db.connection import CircuitBreaker, log_structured

gemini_circuit_breaker = CircuitBreaker(failure_threshold=4, recovery_seconds=45)


class ExtractedOrderItem(BaseModel):
    product_phrase: str = Field(..., description="Product name or alias in original or English script.")
    quantity: Optional[float] = Field(default=None, description="Numeric quantity requested.")
    unit: Optional[str] = Field(default=None, description="Unit such as bags, packets, bottles.")


class ExtractedOrderPayload(BaseModel):
    detected_language: Literal["en-IN", "hi-IN", "te-IN", "ta-IN", "mr-IN"]
    intent: Literal["NEW_ORDER", "CLARIFICATION_REPLY", "APPROVE_ORDER", "CANCEL_ORDER", "STATUS_INQUIRY", "OTHER"]
    dealer_query: Optional[str] = Field(default=None, description="Dealer code or business name if mentioned.")
    crop_hint: Optional[str] = Field(default=None, description="Crop mentioned such as RICE, WHEAT, COTTON, CHILLI, BANANA.")
    delivery_date: Optional[str] = Field(default=None)
    priority: Literal["standard", "urgent", "scheduled"] = "standard"
    transcript_text: Optional[str] = Field(default=None, description="Verbatim transcript or visual slip summary extracted from audio/image.")
    items: list[ExtractedOrderItem] = Field(default_factory=list)


MARATHI_MARKERS = {"गोण्या", "गोणी", "बाटल्या", "बाटली", "पाठवा", "द्या", "बियाणे", "बुरशीनाशक", "तणनाशक", "कीटकनाशक", "आहेत", "साठी", "मिली", "लिटर", "मिरची", "कापूस", "गहू", "भात", "केळी"}
HINDI_MARKERS = {"बोरी", "बोरियां", "बोरियाँ", "बस्ता", "भेज", "भेजिए", "दीजिए", "चाहिए", "फफूंदनाशक", "कीटनाशक", "खरपतवारनाशी", "बीज", "गेहूं", "धान", "कपास", "मिर्च", "बोतल", "बोतलें"}


def detect_language_from_text(text: str, fallback: str = "en-IN") -> str:
    """Detect script/language independently of UI selection."""
    norm = unicodedata.normalize("NFC", text or "")
    if re.search(r"[\u0C00-\u0C7F]", norm):
        return "te-IN"
    if re.search(r"[\u0B80-\u0BFF]", norm):
        return "ta-IN"
    if re.search(r"[\u0900-\u097F]", norm):
        tokens = set(re.findall(r"[\u0900-\u097F]+", norm))
        mr_score = len(tokens & MARATHI_MARKERS)
        hi_score = len(tokens & HINDI_MARKERS)
        if mr_score > hi_score:
            return "mr-IN"
        if hi_score > mr_score:
            return "hi-IN"
        return fallback if fallback in {"mr-IN", "hi-IN"} else "hi-IN"
    if re.search(r"[A-Za-z]", norm):
        return "en-IN"
    return fallback


KNOWN_PRODUCT_PHRASES = [
    # English + SKU codes (require trailing boundary so pat_prod_first cannot backtrack inside SKU digits)
    r"FERT-[A-Z0-9-]+\b",
    r"SEED-[A-Z0-9-]+\b",
    r"CROP-[A-Z0-9-]+\b",
    r"MICRO-[A-Z0-9-]+\b",
    r"OTHER-[A-Z0-9-]+\b",
    r"npk\s*19:19:19",
    r"19:19:19",
    r"npk",
    r"neem\s*urea",
    r"urea",
    r"dap",
    r"mop",
    r"potash",
    r"zinc(?:\s*sulphate)?",
    r"paddy\s*seed",
    r"rice\s*seed",
    r"wheat\s*seed",
    r"cotton\s*seed",
    r"chilli\s*seed",
    r"fungicide(?:\s*500\s*ml|\s*1\s*l)?",
    r"imidacloprid",
    r"insecticide",
    r"glyphosate",
    r"herbicide",
    r"banana\s*booster\s*kit",
    # Telugu
    r"యూరియా",
    r"డిఎపి|డీఏపీ",
    r"పొటాష్",
    r"ఎన్‌పికె\s*19:19:19",
    r"జింక్",
    r"వరి\s*విత్తనాలు",
    r"మిరప\s*విత్తనాలు",
    r"పత్తి\s*విత్తనాలు",
    r"ఫంగిసైడ్(?:\s*500ml|\s*1l)?",
    r"పురుగుమందు",
    r"కలుపు\s*మందు",
    r"అరటి\s*బూస్టర్\s*కిట్",
    # Tamil
    r"யூரியா",
    r"டிஏபி",
    r"பொட்டாஷ்",
    r"என்பிகே\s*19:19:19",
    r"துத்தநாகம்",
    r"நெல்\s*விதை",
    r"மிளகாய்\s*விதை",
    r"பருத்தி\s*விதை",
    r"பூஞ்சாணக்\s*கொல்லி(?:\s*500ml|\s*1l)?",
    r"பூச்சிக்கொல்லி",
    r"களைக்கொல்லி",
    r"வாழை\s*பூஸ்டர்\s*கிட்",
    # Hindi
    r"नीम\s*यूरिया|यूरिया",
    r"डीएपी",
    r"पोटाश",
    r"एनपीके\s*19:19:19|एनपीके",
    r"जिंक",
    r"धान\s*बीज",
    r"गेहूं\s*बीज",
    r"कपास\s*बीज",
    r"मिर्च\s*बीज",
    r"फफूंदनाशक(?:\s*500ml|\s*1l)?",
    r"कीटनाशक",
    r"खरपतवारनाशी",
    r"केला\s*बूस्टर\s*किट",
    # Marathi
    r"कडुलिंब\s*युरिया|युरिया",
    r"पोटॅश",
    r"झिंक",
    r"भात\s*बियाणे",
    r"गहू\s*बियाणे",
    r"कापूस\s*बियाणे",
    r"मिरची\s*बियाणे",
    r"बुरशीनाशक(?:\s*500\s*मिली|\s*1\s*लिटर|\s*500ml|\s*1l)?",
    r"कीटकनाशक",
    r"तणनाशक",
    r"केळी\s*बूस्टर\s*किट",
]

UNIT_TOKENS_RE = r"(?:bags?|sacks?|packets?|pkts?|bottles?|btls?|बोरियां|बोरियाँ|बोरी|बस्ता|बस्ते|पैकेट|बोतलें|बोतल|गोण्या|गोणी|बाटल्या|बाटली|पुड्या|पुडी|బస్తాలు|బస్తా|సంచులు|ప్యాకెట్లు|ప్యాకెట్|సీసాలు|సీసా|மூட்டைகள்|மூட்டை|பாக்கெட்டுகள்|பாக்கெட்|பாட்டில்கள்|பாட்டில்)"
PROD_GROUP_RE = "(?:" + "|".join(KNOWN_PRODUCT_PHRASES) + ")"


def deterministic_extract_order(utterance: str, ui_language: str = "en-IN") -> ExtractedOrderPayload:
    """Deterministic multilingual extractor used when Gemini API key is absent, offline, or mocked in tests."""
    text = unicodedata.normalize("NFC", utterance or "").strip()
    detected_lang = detect_language_from_text(text, fallback=ui_language)
    lower = text.lower()

    dealer_match = re.search(r"\b(DLR-\d{3,6})\b", text, re.IGNORECASE)
    dealer_query = dealer_match.group(1).upper() if dealer_match else None
    text_for_items = re.sub(r"\bDLR-\d{3,6}\b", " ", text, flags=re.IGNORECASE)

    words = set(re.split(r"[\s,!.।?]+", lower))
    if words & {"yes", "confirm", "approve", "हाँ", "हां", "होय", "అవును", "ஆம்"} or re.search(r"\b(yes|confirm|approve|go ahead|place order)\b", lower):
        intent: Literal["NEW_ORDER", "CLARIFICATION_REPLY", "APPROVE_ORDER", "CANCEL_ORDER", "STATUS_INQUIRY", "OTHER"] = "APPROVE_ORDER"
    elif words & {"cancel", "reject", "रद्द", "नको", "వద్దు", "வேண்டாம்"} or re.search(r"\b(cancel|reject)\b", lower):
        intent = "CANCEL_ORDER"
    else:
        intent = "NEW_ORDER"

    items: list[ExtractedOrderItem] = []
    seen_spans: list[tuple[int, int]] = []

    # Pattern A: "<qty> <unit?> (of/की/च्या)? <product>"
    pat_qty_first = re.compile(
        rf"(\d+(?:\.\d+)?)\s*({UNIT_TOKENS_RE})?\s*(?:of|की|के|च्या)?\s*({PROD_GROUP_RE})",
        re.IGNORECASE | re.UNICODE,
    )
    # Pattern B: "<product>(च्या)? <qty> <unit?>" — require whitespace before quantity
    pat_prod_first = re.compile(
        rf"({PROD_GROUP_RE})(?:\s*(?:च्या|की|के))?\s+(\d+(?:\.\d+)?)\s*({UNIT_TOKENS_RE})?",
        re.IGNORECASE | re.UNICODE,
    )

    for m in pat_qty_first.finditer(text_for_items):
        seen_spans.append(m.span())
        items.append(
            ExtractedOrderItem(
                product_phrase=m.group(3).strip(),
                quantity=float(m.group(1)),
                unit=m.group(2).strip() if m.group(2) else None,
            )
        )

    for m in pat_prod_first.finditer(text_for_items):
        s, e = m.span()
        if any(not (e <= rs or s >= re_) for rs, re_ in seen_spans):
            continue
        seen_spans.append((s, e))
        items.append(
            ExtractedOrderItem(
                product_phrase=m.group(1).strip(),
                quantity=float(m.group(2)),
                unit=m.group(3).strip() if m.group(3) else None,
            )
        )

    # Fallback: product mentioned without quantity
    if not items:
        for m in re.finditer(PROD_GROUP_RE, text_for_items, re.IGNORECASE | re.UNICODE):
            items.append(ExtractedOrderItem(product_phrase=m.group(0).strip(), quantity=None, unit=None))

    priority: Literal["standard", "urgent", "scheduled"] = "urgent" if ("urgent" in lower or "तुरंत" in text or "तातडीने" in text) else "standard"
    delivery_date = "today" if "today" in lower else "tomorrow"

    return ExtractedOrderPayload(
        detected_language=detected_lang,  # type: ignore[arg-type]
        intent=intent,
        dealer_query=dealer_query,
        delivery_date=delivery_date,
        priority=priority,
        items=items,
    )


def extract_order_with_gemini(
    utterance: str,
    *,
    ui_language: str = "en-IN",
    audio_bytes: bytes | None = None,
    audio_mime_type: str = "audio/wav",
    image_bytes: bytes | None = None,
    image_mime_type: str = "image/jpeg",
    correlation_id: str | None = None,
) -> tuple[ExtractedOrderPayload, str]:
    """
    Use Google Gemini `google-genai` structured output when GEMINI_API_KEY is configured and circuit is closed.
    Supports text, uploaded audio recordings, and images (order slips / labels).
    Falls back cleanly to deterministic multilingual extractor without fabricating live Gemini responses.
    """
    api_key = get_gemini_api_key()
    if not api_key or not gemini_circuit_breaker.allow_call():
        return deterministic_extract_order(utterance, ui_language=ui_language), "DETERMINISTIC_ADAPTER"

    prompt = (
        "You are an agricultural input distributor order parser for India (languages: en-IN, hi-IN, te-IN, ta-IN, mr-IN). "
        "Extract ONLY what the user explicitly stated in speech, text, or attached image. Do NOT guess pack sizes (500ml vs 1L), prices, or stock. "
        "Preserve product phrases faithfully in their original script or English SKU name. "
        "If audio or image is provided, populate `transcript_text` with the faithful transcription or visible handwritten order items. "
        f"Utterance: {utterance or '[Inspect attached audio/image]'}"
    )

    client = genai.Client(api_key=api_key)
    parts: list[Any] = [prompt]
    if audio_bytes:
        parts.append(types.Part.from_bytes(data=audio_bytes, mime_type=audio_mime_type))
    if image_bytes:
        parts.append(types.Part.from_bytes(data=image_bytes, mime_type=image_mime_type))
    contents: Any = parts if len(parts) > 1 else prompt

    last_exc: Exception | None = None
    for attempt in range(GEMINI_MAX_RETRIES + 1):
        try:
            response = client.models.generate_content(
                model=DEFAULT_TEXT_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ExtractedOrderPayload,
                    temperature=0.0,
                    http_options=types.HttpOptions(timeout=int(GEMINI_TIMEOUT_SECONDS * 1000)),
                ),
            )
            payload = ExtractedOrderPayload.model_validate_json(response.text)
            gemini_circuit_breaker.record_success()
            return payload, f"GEMINI_STRUCTURED:{DEFAULT_TEXT_MODEL}"
        except Exception as exc:
            last_exc = exc
            log_structured(
                "warning",
                "gemini_extract_retry",
                correlation_id=correlation_id,
                attempt=attempt + 1,
                error=str(exc)[:180],
            )

    gemini_circuit_breaker.record_failure()
    log_structured(
        "error",
        "gemini_extract_fallback",
        correlation_id=correlation_id,
        error=str(last_exc)[:200] if last_exc else "unknown",
    )
    return deterministic_extract_order(utterance, ui_language=ui_language), "DETERMINISTIC_FALLBACK"
