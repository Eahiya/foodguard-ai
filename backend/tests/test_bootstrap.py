"""The bootstrap reloads the image's build when the database does not match it."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.db import bootstrap


class _Conn:
    """Answers the two bootstrap queries: the forecast count, then the active model."""

    def __init__(self, forecasts: int, row: Any) -> None:
        self.answers = [
            SimpleNamespace(scalar=lambda: forecasts),
            SimpleNamespace(first=lambda: row),
        ]

    def execute(self, *_: Any, **__: Any) -> SimpleNamespace:
        return self.answers.pop(0)

    def commit(self) -> None:
        pass


def _model(tmp_path: Path, demo: bool, files: bool = True) -> SimpleNamespace:
    d = tmp_path / "foodguard-global" / "v1"
    if files:
        d.mkdir(parents=True)
        (d / "model.joblib").write_bytes(b"")
    return SimpleNamespace(version="v1", artefact_path=str(d), is_demo=demo)


def test_empty_database_is_loaded(tmp_path: Path) -> None:
    assert bootstrap._reload_reason(_Conn(0, None), demo=True) == "the database has no forecasts"  # type: ignore[arg-type]


def test_matching_model_with_files_is_left_alone(tmp_path: Path) -> None:
    conn = _Conn(96, _model(tmp_path, demo=False))
    assert bootstrap._reload_reason(conn, demo=False) is None  # type: ignore[arg-type]


def test_switching_demo_mode_off_reloads(tmp_path: Path) -> None:
    conn = _Conn(96, _model(tmp_path, demo=True))
    reason = bootstrap._reload_reason(conn, demo=False)  # type: ignore[arg-type]
    assert reason is not None and "DEMO_MODE says real-data" in reason


def test_missing_model_files_reload(tmp_path: Path) -> None:
    conn = _Conn(96, _model(tmp_path, demo=True, files=False))
    reason = bootstrap._reload_reason(conn, demo=True)  # type: ignore[arg-type]
    assert reason == "the active model's files are not in this image"


def test_image_mode_reads_the_build_notes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from foodguard_ml import config

    monkeypatch.setattr(config, "PROCESSED_DIR", tmp_path)
    assert bootstrap._image_mode() is None
    (tmp_path / "build_notes.json").write_text('{"mode": "real"}')
    assert bootstrap._image_mode() is False
    (tmp_path / "build_notes.json").write_text('{"mode": "demo"}')
    assert bootstrap._image_mode() is True
