from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from app.config import DEFAULT_DB_PATH
from app.db.connection import get_connection, new_id, utc_now_iso


def record_audit_event(
    conn: sqlite3.Connection,
    *,
    action: str,
    entity_type: str,
    entity_id: str,
    status: str,
    distributor_id: str | None = None,
    actor_user_id: str | None = None,
    actor_role: str | None = None,
    correlation_id: str | None = None,
    conversation_id: str | None = None,
    order_id: str | None = None,
    details: dict[str, Any] | None = None,
    provenance: str = "SYSTEM",
) -> str:
    event_id = new_id("AUD")
    safe_details = dict(details or {})
    for sensitive in ("api_key", "password", "password_hash", "token", "refresh_token"):
        safe_details.pop(sensitive, None)

    conn.execute(
        """
        INSERT INTO audit_events (
            event_id, correlation_id, conversation_id, order_id, distributor_id,
            actor_user_id, actor_role, action, entity_type, entity_id,
            status, details_json, provenance, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event_id,
            correlation_id,
            conversation_id,
            order_id,
            distributor_id,
            actor_user_id,
            actor_role,
            action,
            entity_type,
            entity_id,
            status,
            json.dumps(safe_details, default=str, ensure_ascii=False),
            provenance,
            utc_now_iso(),
        ),
    )
    return event_id


def query_audit_events(
    *,
    distributor_id: str | None = None,
    order_id: str | None = None,
    action: str | None = None,
    limit: int = 100,
    offset: int = 0,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> tuple[list[dict[str, Any]], int]:
    conn = get_connection(db_path)
    try:
        where = ["1=1"]
        params: list[Any] = []
        if distributor_id:
            where.append("distributor_id = ?")
            params.append(distributor_id)
        if order_id:
            where.append("order_id = ?")
            params.append(order_id)
        if action:
            where.append("action = ?")
            params.append(action)

        where_sql = " AND ".join(where)
        total = conn.execute(f"SELECT COUNT(*) FROM audit_events WHERE {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM audit_events WHERE {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        items = []
        for r in rows:
            item = dict(r)
            item["details"] = json.loads(r["details_json"] or "{}")
            items.append(item)
        return items, int(total)
    finally:
        conn.close()
