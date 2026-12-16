"""Raw-file provenance, idempotent downloads and the ingestion run log."""

import json
from pathlib import Path

import httpx
import pytest

from foodguard_ml.ingest.base import SourceUnavailableError, download, ingestion_run, raw_dir


def test_raw_dir_is_dated_and_per_source(isolated_data_dirs: Path) -> None:
    path = raw_dir("wfp_hdx")
    assert path.parent.name == "wfp_hdx"
    assert len(path.name) == 10  # YYYY-MM-DD
    assert path.is_dir()


def test_download_is_idempotent(isolated_data_dirs: Path) -> None:
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url)
        return httpx.Response(200, content=b"hello")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    dest = raw_dir("x") / "file.csv"
    download(client, "https://example.org/file.csv", dest)
    download(client, "https://example.org/file.csv", dest)
    assert dest.read_bytes() == b"hello"
    assert len(calls) == 1
    assert not dest.with_suffix(".csv.part").exists()


def test_failed_download_leaves_no_final_file(isolated_data_dirs: Path) -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    dest = raw_dir("x") / "broken.csv"
    with pytest.raises(httpx.HTTPStatusError):
        download(client, "https://example.org/broken.csv", dest)
    assert not dest.exists()


def _runs(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_run_log_records_success_failure_and_unavailable(isolated_data_dirs: Path) -> None:
    log = isolated_data_dirs / "runs.jsonl"
    with ingestion_run("ok") as run:
        run.rows = 42
    with pytest.raises(ValueError), ingestion_run("boom"):
        raise ValueError("bad file")
    with pytest.raises(SourceUnavailableError), ingestion_run("nokey"):
        raise SourceUnavailableError("no credentials")

    runs = _runs(log)
    assert [r["status"] for r in runs] == ["success", "failed", "unavailable"]
    assert runs[0]["rows"] == 42
    assert "bad file" in str(runs[1]["error"])
    assert all(r["finished_at"] for r in runs)
