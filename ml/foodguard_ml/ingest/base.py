"""Shared plumbing for every connector.

* Raw files go to ``ml/data/raw/<source>/<YYYY-MM-DD>/`` and are never edited.
* Downloads are idempotent and resumable: a finished file is not fetched again, and a
  partial download (``*.part``) is retried from scratch.
* Every run is recorded in the ``ingestion_runs`` table (or, with no database, in
  ``ml/data/ingestion_runs.jsonl``).
"""

from __future__ import annotations

import json
import logging
import time
import traceback
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
from sqlalchemy import insert, update

from foodguard_ml import config
from foodguard_ml.db import get_engine, reflect
from foodguard_ml.validation import validate_source

logger = logging.getLogger(__name__)

RUN_LOG = config.DATA_DIR / "ingestion_runs.jsonl"


class SourceUnavailableError(RuntimeError):
    """A source cannot be used (no credentials, not reachable, access level too low)."""


def raw_dir(source: str, day: date | None = None, root: Path | None = None) -> Path:
    """The dated raw-file folder for a source, created if needed."""
    path = (root or config.RAW_DIR) / source / (day or date.today()).isoformat()
    path.mkdir(parents=True, exist_ok=True)
    return path


RETRY_STATUSES = frozenset({502, 503, 504})


class RetryingClient(httpx.Client):
    """An ``httpx.Client`` that retries on a gateway error or timeout, with backoff.

    Public APIs such as the World Bank's answer 502 or time out now and then; a retry
    usually succeeds. Other errors (4xx, other 5xx) are returned at once. The retry
    lives in the client, not a transport, so it also applies when httpx routes requests
    through a proxy taken from the environment.
    """

    def __init__(self, *args: Any, retries: int = 3, backoff_s: float = 2.0, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.retries = retries
        self.backoff_s = backoff_s

    def send(self, request: httpx.Request, **kwargs: Any) -> httpx.Response:
        for attempt in range(self.retries + 1):
            last = attempt == self.retries
            try:
                response = super().send(request, **kwargs)
            except (httpx.TimeoutException, httpx.RemoteProtocolError) as exc:
                if last:
                    raise
                logger.warning("%s %s failed (%s); retrying", request.method, request.url, exc)
            else:
                if response.status_code not in RETRY_STATUSES or last:
                    return response
                response.close()
                logger.warning(
                    "%s %s answered %d; retrying",
                    request.method,
                    request.url,
                    response.status_code,
                )
            time.sleep(self.backoff_s * 2**attempt)
        raise AssertionError("unreachable")


def http_client(**kwargs: Any) -> httpx.Client:
    """An HTTP client with the project's timeout, user agent and retries."""
    return RetryingClient(
        timeout=config.HTTP_TIMEOUT_S,
        follow_redirects=True,
        headers={"User-Agent": config.HTTP_USER_AGENT},
        **kwargs,
    )


def download(
    client: httpx.Client, url: str, dest: Path, params: dict[str, Any] | None = None
) -> Path:
    """Download ``url`` to ``dest`` unless it already exists (idempotent, resumable)."""
    if dest.exists() and dest.stat().st_size > 0:
        logger.info("Already downloaded: %s", dest)
        return dest
    part = dest.with_suffix(dest.suffix + ".part")
    with client.stream("GET", url, params=params) as resp:
        resp.raise_for_status()
        with part.open("wb") as f:
            for chunk in resp.iter_bytes():
                f.write(chunk)
    part.rename(dest)
    logger.info("Downloaded %s -> %s", url, dest)
    return dest


def write_json(dest: Path, payload: Any) -> Path:
    """Save an API response as a raw file (same never-edit rule as downloads)."""
    if not dest.exists():
        dest.write_text(json.dumps(payload, indent=1, default=str))
    return dest


@dataclass
class RunRecord:
    """Mutable record of one ingestion run; set ``rows`` and ``details`` while running."""

    source: str
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    rows: int = 0
    details: dict[str, Any] = field(default_factory=dict)
    run_id: int | None = None


@contextmanager
def ingestion_run(source: str, log_path: Path | None = None) -> Iterator[RunRecord]:
    """Record an ingestion run: ``running`` on entry, ``success``/``failed`` on exit.

    ``SourceUnavailableError`` is recorded as ``unavailable`` and re-raised so callers can fall
    back to another source.
    """
    record = RunRecord(source=source)
    engine = get_engine()
    table = reflect(engine, "ingestion_runs") if engine is not None else None
    if engine is not None and table is not None:
        with engine.begin() as conn:
            result = conn.execute(
                insert(table)
                .values(source=source, started_at=record.started_at, status="running")
                .returning(table.c.id)
            )
            record.run_id = int(result.scalar_one())

    status, error = "success", None
    try:
        yield record
    except SourceUnavailableError as exc:
        status, error = "unavailable", str(exc)
        raise
    except Exception:
        status, error = "failed", traceback.format_exc(limit=5)
        raise
    finally:
        finished = datetime.now(UTC)
        if engine is not None and table is not None and record.run_id is not None:
            with engine.begin() as conn:
                conn.execute(
                    update(table)
                    .where(table.c.id == record.run_id)
                    .values(
                        finished_at=finished,
                        status=status,
                        rows=record.rows,
                        error=error,
                        details=record.details,
                    )
                )
        else:
            path = log_path or RUN_LOG
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a") as f:
                f.write(
                    json.dumps(
                        {
                            "source": source,
                            "started_at": record.started_at.isoformat(),
                            "finished_at": finished.isoformat(),
                            "status": status,
                            "rows": record.rows,
                            "error": error,
                            "details": record.details,
                        },
                        default=str,
                    )
                    + "\n"
                )


def save_interim(df: pd.DataFrame, name: str) -> Path:
    """Check a parsed (not yet harmonised) table, then write it to
    ``ml/data/interim/<name>.parquet``. A table that breaks its data contract
    (``foodguard_ml.validation``) raises ``DataValidationError`` and is not written."""
    validate_source(df, name)
    config.INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    path = config.INTERIM_DIR / f"{name}.parquet"
    df.to_parquet(path, index=False)
    return path


def describe(df: pd.DataFrame, title: str) -> None:
    """Print the real schema of a parsed table (used by every ``--probe``)."""
    print(f"\n=== {title}: {len(df):,} rows × {df.shape[1]} columns")
    print(df.dtypes.to_string())
    with pd.option_context("display.width", 160, "display.max_columns", 30):
        print(df.head(5).to_string())
