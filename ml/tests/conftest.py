"""Shared test setup: isolate every test from real data folders and any database."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from foodguard_ml import config, db
from foodguard_ml.ingest import base

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def isolated_data_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Point raw/interim/processed/manual dirs and the run log at a temp folder."""
    for name in ("RAW_DIR", "INTERIM_DIR", "PROCESSED_DIR", "MANUAL_DIR", "DOCS_DIR"):
        folder = tmp_path / name.lower()
        folder.mkdir()
        monkeypatch.setattr(config, name, folder)
    monkeypatch.setattr(base, "RUN_LOG", tmp_path / "runs.jsonl")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    db.get_engine.cache_clear()
    yield tmp_path
    db.get_engine.cache_clear()


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES
