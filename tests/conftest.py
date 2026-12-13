from __future__ import annotations

from pathlib import Path
import pytest

from app.db import init_db
from app.services.gemini_service import gemini_circuit_breaker


@pytest.fixture(autouse=True)
def _reset_gemini_test_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    gemini_circuit_breaker.record_success()


@pytest.fixture()
def temp_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "test_auto_krishak.db"
    init_db(db_path=db_file, seed=True)
    return db_file
