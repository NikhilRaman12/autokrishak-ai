from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_DB_PATH = Path(os.environ.get("AUTO_KRISHAK_DB_PATH", str(DATA_DIR / "auto_krishak.db")))

# Verified official Gemini Live API native audio model (Google AI Studio / Gemini API v1beta)
DEFAULT_LIVE_MODEL = os.environ.get(
    "GEMINI_LIVE_MODEL",
    "gemini-2.5-flash-native-audio-preview-12-2025",
)
DEFAULT_VOICE_NAME = os.environ.get("GEMINI_LIVE_VOICE", "Aoede")


def get_gemini_api_key(override_key: str | None = None) -> str | None:
    """Return an explicit override key or configured GEMINI_API_KEY / GOOGLE_API_KEY."""
    if override_key and override_key.strip():
        return override_key.strip()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        return gemini_key
    google_key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if google_key:
        return google_key
    return None
