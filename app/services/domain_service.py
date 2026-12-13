from __future__ import annotations

from pathlib import Path
from typing import Any

from app.config import DEFAULT_DB_PATH
from app.db.connection import db_transaction, get_connection, new_id
from app.services.audit_service import record_audit_event


def list_languages(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM languages WHERE is_active = 1 ORDER BY code").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_states(db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT s.*, pl.name AS primary_language_name, pl.native_name AS primary_language_native,
                   al.name AS additional_language_name
            FROM states s
            JOIN languages pl ON pl.code = s.primary_language_code
            JOIN languages al ON al.code = s.additional_language_code
            WHERE s.is_active = 1
            ORDER BY s.name
            """
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_districts(state_code: str | None = None, db_path: Path | str = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        if state_code:
            rows = conn.execute(
                "SELECT * FROM districts WHERE state_code = ? ORDER BY name",
                (state_code.upper(),),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM districts ORDER BY state_code, name").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_crops_with_profiles(
    state_code: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    conn = get_connection(db_path)
    try:
        crops = [dict(r) for r in conn.execute("SELECT * FROM crops ORDER BY name").fetchall()]
        where = "WHERE scp.state_code = ?" if state_code else ""
        params = (state_code.upper(),) if state_code else ()
        profiles = [
            dict(r)
            for r in conn.execute(
                f"""
                SELECT scp.*, s.name AS state_name, c.name AS crop_name,
                       sr.title AS source_title, sr.publisher AS source_publisher, sr.url_or_citation AS source_url
                FROM state_crop_profiles scp
                JOIN states s ON s.code = scp.state_code
                JOIN crops c ON c.code = scp.crop_code
                JOIN source_references sr ON sr.id = scp.source_reference_id
                {where}
                ORDER BY scp.state_code, scp.crop_code
                """,
                params,
            ).fetchall()
        ]
        sources = [dict(r) for r in conn.execute("SELECT * FROM source_references ORDER BY id").fetchall()]
        return {
            "crops": crops,
            "state_crop_profiles": profiles,
            "source_references": sources,
        }
    finally:
        conn.close()


def update_state_crop_profile(
    *,
    state_code: str,
    crop_code: str,
    is_supported: bool,
    significance_level: str,
    notes: str,
    actor_user_id: str,
    actor_role: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    with db_transaction(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM state_crop_profiles WHERE state_code = ? AND crop_code = ?",
            (state_code.upper(), crop_code.upper()),
        ).fetchone()
        if not row:
            raise ValueError(f"State-crop profile {state_code}/{crop_code} not found.")
        conn.execute(
            """
            UPDATE state_crop_profiles
            SET is_supported = ?, significance_level = ?, notes = ?,
                verification_status = 'CONFIGURED', provenance = 'USER_ENTERED'
            WHERE state_code = ? AND crop_code = ?
            """,
            (1 if is_supported else 0, significance_level, notes, state_code.upper(), crop_code.upper()),
        )
        record_audit_event(
            conn,
            action="UPDATE_STATE_CROP_CONFIG",
            entity_type="STATE_CROP_PROFILE",
            entity_id=row["id"],
            status="UPDATED",
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            details={"state_code": state_code.upper(), "crop_code": crop_code.upper(), "is_supported": is_supported, "significance_level": significance_level},
            provenance="USER_ENTERED",
        )
        updated = conn.execute(
            "SELECT * FROM state_crop_profiles WHERE state_code = ? AND crop_code = ?",
            (state_code.upper(), crop_code.upper()),
        ).fetchone()
        return dict(updated)


def list_crop_calendars(
    state_code: str | None = None,
    crop_code: str | None = None,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        where = ["1=1"]
        params: list[Any] = []
        if state_code:
            where.append("cc.state_code = ?")
            params.append(state_code.upper())
        if crop_code:
            where.append("cc.crop_code = ?")
            params.append(crop_code.upper())
        rows = conn.execute(
            f"""
            SELECT cc.*, s.name AS state_name, c.name AS crop_name,
                   sr.title AS source_title, sr.publisher AS source_publisher
            FROM crop_calendars cc
            JOIN states s ON s.code = cc.state_code
            JOIN crops c ON c.code = cc.crop_code
            JOIN source_references sr ON sr.id = cc.source_reference_id
            WHERE {' AND '.join(where)}
            ORDER BY cc.state_code, cc.crop_code, cc.season
            """,
            params,
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def create_crop_calendar(
    *,
    state_code: str,
    crop_code: str,
    season: str,
    sowing_window: str,
    growing_window: str,
    harvest_window: str,
    notes: str,
    actor_user_id: str,
    actor_role: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    cal_id = new_id("CAL")
    with db_transaction(db_path) as conn:
        conn.execute(
            """
            INSERT INTO crop_calendars (
                id, state_code, district_id, crop_code, season, sowing_window,
                growing_window, harvest_window, source_reference_id, source_publication_year,
                data_confidence, verification_status, notes, provenance
            ) VALUES (?, ?, NULL, ?, ?, ?, ?, ?, 'SRC-ICAR-CAL', 2024, 'MEDIUM', 'CONFIGURED', ?, 'USER_ENTERED')
            """,
            (cal_id, state_code.upper(), crop_code.upper(), season, sowing_window, growing_window, harvest_window, notes),
        )
        record_audit_event(
            conn,
            action="CREATE_CROP_CALENDAR",
            entity_type="CROP_CALENDAR",
            entity_id=cal_id,
            status="CREATED",
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            details={"state_code": state_code, "crop_code": crop_code, "season": season},
            provenance="USER_ENTERED",
        )
        row = conn.execute("SELECT * FROM crop_calendars WHERE id = ?", (cal_id,)).fetchone()
        return dict(row)
