from __future__ import annotations

from pathlib import Path
import pytest

from app.db import init_db


@pytest.fixture()
def temp_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "test_auto_krishak.db"
    init_db(db_path=db_file, seed=True)
    return db_file
