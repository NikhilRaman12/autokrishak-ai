from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_DB_PATH = Path(
    os.environ.get("AUTO_KRISHAK_DB_PATH", str(DATA_DIR / "auto_krishak.db"))
)
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    f"sqlite:///{DEFAULT_DB_PATH}",
)

# Configurable Gemini models (never hardcoded across modules)
DEFAULT_TEXT_MODEL = os.environ.get("GEMINI_TEXT_MODEL", "gemini-2.5-flash")
DEFAULT_LIVE_MODEL = os.environ.get(
    "GEMINI_LIVE_MODEL",
    "gemini-2.5-flash-native-audio-preview-12-2025",
)
DEFAULT_VOICE_NAME = os.environ.get("GEMINI_LIVE_VOICE", "Aoede")
GEMINI_LIVE_VAD_SILENCE_MS = int(os.environ.get("GEMINI_LIVE_VAD_SILENCE_MS", "1200"))
GEMINI_LIVE_VAD_PREFIX_MS = int(os.environ.get("GEMINI_LIVE_VAD_PREFIX_MS", "40"))
GEMINI_LIVE_MAX_RECONNECTS = int(os.environ.get("GEMINI_LIVE_MAX_RECONNECTS", "2"))
GEMINI_TIMEOUT_SECONDS = float(os.environ.get("GEMINI_TIMEOUT_SECONDS", "20.0"))
GEMINI_MAX_RETRIES = int(os.environ.get("GEMINI_MAX_RETRIES", "2"))

# Security & Auth configuration
APP_ENV = os.environ.get("APP_ENV", "development")
AUTH_SECRET_KEY = os.environ.get(
    "AUTH_SECRET_KEY",
    "dev-only-autokirshak-secret-change-in-production-32bytes",
)
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.environ.get("ACCESS_TOKEN_EXPIRE_MINUTES", "120"))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.environ.get("REFRESH_TOKEN_EXPIRE_DAYS", "7"))
CORS_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://127.0.0.1:8000,http://localhost:8000",
    ).split(",")
    if origin.strip()
]
RATE_LIMIT_RPM = int(os.environ.get("RATE_LIMIT_RPM", "240"))
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")


def get_gemini_api_key(override_key: str | None = None) -> str | None:
    """Return server-configured GEMINI_API_KEY / GOOGLE_API_KEY (or explicit test override)."""
    if override_key and override_key.strip():
        return override_key.strip()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key and gemini_key != "your_gemini_api_key_here":
        return gemini_key
    google_key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if google_key and google_key != "your_google_api_key_here":
        return google_key
    return None
