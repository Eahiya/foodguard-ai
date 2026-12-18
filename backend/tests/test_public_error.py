"""Run errors shown on the Data page carry no tracebacks or server paths."""

from __future__ import annotations

from app.services.data_status import public_error


def test_a_traceback_becomes_its_last_line_without_paths() -> None:
    tb = (
        "Traceback (most recent call last):\n"
        '  File "/home/user/foodguard-ai/ml/foodguard_ml/ingest/wdi.py", line 40, in fetch\n'
        "    raise IngestError(...)\n"
        "IngestError: HTTP 503 from api.worldbank.org\n"
    )
    assert public_error(tb) == "IngestError: HTTP 503 from api.worldbank.org"


def test_paths_are_cut_to_the_file_name() -> None:
    assert public_error("No FPMA exports in /srv/ml/data/manual/fpma") == "No FPMA exports in fpma"
    url = "For more information check: https://httpstatuses.com/502"
    assert public_error(url) == url
    assert public_error(None) is None
    assert public_error("ACLED_EMAIL / ACLED_PASSWORD not set") == (
        "ACLED_EMAIL / ACLED_PASSWORD not set"
    )
