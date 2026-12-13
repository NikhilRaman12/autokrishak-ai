from __future__ import annotations

import json
import logging
import sqlite3
import time
import uuid
from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from app.config import BASE_DIR, DEFAULT_DB_PATH, LOG_LEVEL

logger = logging.getLogger("autokirshak")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.setLevel(getattr(logging, LOG_LEVEL.upper(), logging.INFO))


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log_structured(
    level: str,
    event: str,
    *,
    correlation_id: str | None = None,
    conversation_id: str | None = None,
    order_id: str | None = None,
    **fields: object,
) -> None:
    record = {
        "timestamp": utc_now_iso(),
        "level": level.upper(),
        "event": event,
        "correlation_id": correlation_id,
        "conversation_id": conversation_id,
        "order_id": order_id,
        **fields,
    }
    # Never log API keys, passwords, or raw tokens
    for secret_key in ("api_key", "password", "password_hash", "token", "refresh_token", "authorization"):
        record.pop(secret_key, None)
    log_fn = getattr(logger, level.lower(), logger.info)
    log_fn(json.dumps(record, default=str, ensure_ascii=False))


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=20.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def db_transaction(db_path: Path | str = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def run_migrations(db_path: Path | str = DEFAULT_DB_PATH) -> list[str]:
    """Apply pending SQLite migrations from migrations/sqlite in lexical order."""
    migrations_dir = BASE_DIR / "migrations" / "sqlite"
    applied: list[str] = []
    conn = get_connection(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL
            );
            """
        )
        existing = {
            r["version"]
            for r in conn.execute("SELECT version FROM schema_migrations").fetchall()
        }
        for sql_file in sorted(migrations_dir.glob("*.sql")):
            version = sql_file.stem
            if version in existing:
                continue
            sql = sql_file.read_text(encoding="utf-8")
            conn.executescript(sql)
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (version, utc_now_iso()),
            )
            conn.commit()
            applied.append(version)
    finally:
        conn.close()
    return applied


class SlidingWindowRateLimiter:
    """Thread-safe / async-friendly in-memory sliding-window rate limiter per client IP."""

    def __init__(self, max_requests: int = 240, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, client_key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        q = self._hits[client_key]
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= self.max_requests:
            retry_after = max(1, int(self.window_seconds - (now - q[0])))
            return False, retry_after
        q.append(now)
        return True, 0


class CircuitBreaker:
    """Simple circuit breaker for external Gemini API calls."""

    def __init__(self, failure_threshold: int = 4, recovery_seconds: int = 45) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_seconds = recovery_seconds
        self.failures = 0
        self.opened_at: float | None = None

    def state(self) -> str:
        if self.opened_at is None:
            return "CLOSED"
        if time.monotonic() - self.opened_at >= self.recovery_seconds:
            return "HALF_OPEN"
        return "OPEN"

    def allow_call(self) -> bool:
        return self.state() != "OPEN"

    def record_success(self) -> None:
        self.failures = 0
        self.opened_at = None

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.opened_at = time.monotonic()


def new_id(prefix: str, length: int = 10) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:length].upper()}"
