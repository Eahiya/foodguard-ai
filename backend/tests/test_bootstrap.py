"""The bootstrap reloads the demo model when the active one's files are not in the image."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from app.db import bootstrap


class _Conn:
    def __init__(self, row: Any) -> None:
        self.row = row

    def execute(self, *_: Any, **__: Any) -> SimpleNamespace:
        return SimpleNamespace(first=lambda: self.row)

    def commit(self) -> None:
        pass


def test_no_active_demo_model_is_not_missing() -> None:
    assert bootstrap._active_demo_model_missing(_Conn(None)) is False  # type: ignore[arg-type]


def test_active_model_files_absent_is_missing(tmp_path: Path) -> None:
    row = SimpleNamespace(version="v-gone", artefact_path=str(tmp_path / "x" / "v-gone"))
    assert bootstrap._active_demo_model_missing(_Conn(row)) is True  # type: ignore[arg-type]


def test_active_model_files_present_is_not_missing(tmp_path: Path) -> None:
    d = tmp_path / "foodguard-global" / "v-here"
    d.mkdir(parents=True)
    (d / "model.joblib").write_bytes(b"")
    row = SimpleNamespace(version="v-here", artefact_path=str(d))
    assert bootstrap._active_demo_model_missing(_Conn(row)) is False  # type: ignore[arg-type]
