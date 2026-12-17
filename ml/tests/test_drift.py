"""Data drift (PSI)."""

import numpy as np
import pandas as pd
import pytest

from foodguard_ml.evaluation.drift import drift_report, monitored_features, psi, status


def test_psi_is_small_for_the_same_distribution_and_large_for_a_shift() -> None:
    rng = np.random.default_rng(0)
    ref = rng.normal(0, 1, 5000)
    assert psi(ref, rng.normal(0, 1, 2000)) < 0.02
    assert psi(ref, rng.normal(1.5, 1, 2000)) > 0.25


def test_status_bands() -> None:
    assert [status(v) for v in (None, 0.05, 0.1, 0.3)] == [
        "not_scored",
        "stable",
        "moderate",
        "major",
    ]


def test_trending_levels_and_calendar_are_not_monitored() -> None:
    names = {n for n, _, _ in monitored_features()}
    assert "mom_3m" in names and "fx_chg_3m" in names
    assert not {"logp_l0", "brent_log_l1", "month_sin", "lean_season"} & names


def test_report_flags_the_shifted_feature_and_missingness() -> None:
    rng = np.random.default_rng(1)
    months = pd.date_range("2018-01-01", periods=60, freq="MS") + pd.Timedelta(days=14)
    rows = []
    for m in months:
        recent = m >= pd.Timestamp("2022-01-01")
        for _ in range(20):
            rows.append(
                {
                    "month": m,
                    "mom_3m": rng.normal(0.3 if recent else 0.0, 0.05),
                    "fx_chg_3m": rng.normal(0, 0.02),
                    "conflict_events_l1": np.nan if recent else rng.normal(2, 0.5),
                }
            )
    rep = drift_report(pd.DataFrame(rows))
    by = {f["feature"]: f for f in rep["features"]}
    assert rep["recent"]["start"] == "2022-01-15" and rep["recent"]["rows"] == 240
    assert by["mom_3m"]["status"] == "major" and by["fx_chg_3m"]["status"] == "stable"
    assert by["conflict_events_l1"]["status"] == "not_scored"
    assert by["conflict_events_l1"]["missing_recent"] == pytest.approx(1.0)
    assert rep["status"] == "major" and rep["features"][0]["feature"] == "mom_3m"
