"""Crisis replay: episodes, warnings, paths and known-shock matching."""

from __future__ import annotations

import numpy as np
import pandas as pd

from foodguard_ml import config
from foodguard_ml.evaluation.replay import (
    LOOKAHEAD,
    LOOKBACK,
    build_replays,
    matching_shocks,
    replay_summary,
)

ALERT = config.ALPS_BAND_NAMES.index("Alert")
CRISIS = config.ALPS_BAND_NAMES.index("Crisis")


def _series(
    iso3: str, commodity: str, start: str, bands: list[int], probs: list[float | None]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    periods = pd.period_range(start, periods=len(bands), freq="M")
    history = pd.DataFrame(
        {
            "iso3": iso3,
            "commodity": commodity,
            "period": periods,
            "alps_band": np.asarray(bands, dtype=float),
            "logp_l0": np.log(np.linspace(100, 130, len(bands))),
        }
    )
    keep = [i for i, p in enumerate(probs) if p is not None]
    prob = pd.DataFrame(
        {
            "iso3": iso3,
            "commodity": commodity,
            "period": periods[keep],
            "prob": [probs[i] for i in keep],
        }
    )
    return prob, history


def test_episode_lead_duration_peak_and_path() -> None:
    # Months 0..11: Normal, then Alert at 6, Crisis at 7, Alert at 8, back to Normal at 9.
    bands = [0, 0, 0, 1, 1, 1, ALERT, CRISIS, ALERT, 0, 0, 0]
    # Onset is month 6; warning months are 3, 4, 5 (leads 3, 2, 1).
    probs: list[float | None] = [0.1, 0.1, 0.1, 0.2, 0.6, 0.7, 0.8, 0.8, 0.5, 0.2, 0.1, 0.1]
    prob, history = _series("KEN", "maize", "2021-01", bands, probs)
    r = build_replays(prob, history)
    assert len(r) == 1
    e = r.iloc[0]
    assert e["onset"] == "2021-07" and e["end"] == "2021-09"
    assert e["duration_months"] == 3 and e["peak_band"] == "Crisis"
    assert e["warned"] and e["lead_months"] == 2  # month 4 (lead 2) is the earliest ≥ 0.5
    assert e["max_prob_before"] == 0.7
    assert len(e["path"]) == LOOKBACK + 1 + LOOKAHEAD
    first, onset = e["path"][0], e["path"][LOOKBACK]
    assert first["month"] == "2021-01" and first["offset"] == -LOOKBACK
    assert onset["offset"] == 0 and onset["band"] == ALERT and onset["prob"] == 0.8
    assert onset["price"] > first["price"]


def test_missed_episode_has_lead_zero() -> None:
    bands = [0, 0, 0, 0, 0, ALERT, 0]
    probs: list[float | None] = [0.1] * 7
    r = build_replays(*_series("KEN", "maize", "2021-01", bands, probs))
    assert len(r) == 1 and not r.iloc[0]["warned"] and r.iloc[0]["lead_months"] == 0


def test_episode_without_out_of_sample_warning_months_is_skipped() -> None:
    bands = [0, 0, 0, 0, 0, ALERT, 0]
    probs: list[float | None] = [None, None, None, 0.9, 0.9, 0.9, 0.9]  # month 2 unscored
    r = build_replays(*_series("KEN", "maize", "2021-01", bands, probs))
    assert r.empty
    assert replay_summary(r) == {"episodes": 0}


def test_missing_month_ends_an_episode_and_nan_band_never_starts_one() -> None:
    bands: list[float] = [0, 0, 0, 0, ALERT, np.nan, ALERT, 0]
    probs: list[float | None] = [0.6] * 8
    prob, history = _series("KEN", "maize", "2021-01", [0] * 8, probs)
    history["alps_band"] = bands
    r = build_replays(prob, history)
    # The NaN month is dropped, so 4 and 6 are one high run with a gap: the gap is not a
    # month below Alert, so month 6 is not a new onset, and the first episode ends at 4.
    assert r["onset"].tolist() == ["2021-05"]
    assert r.iloc[0]["end"] == "2021-05"


def test_known_shocks_match_by_window_country_and_commodity() -> None:
    hit = matching_shocks("IND", "rice", pd.Period("2023-08", "M"))
    assert [s["key"] for s in hit] == ["india-rice-ban-2023"]
    assert matching_shocks("IND", "rice", pd.Period("2024-06", "M")) == []  # too late
    assert matching_shocks("IND", "maize", pd.Period("2023-08", "M")) == []  # other item
    nga = [s["key"] for s in matching_shocks("NGA", "maize", pd.Period("2023-09", "M"))]
    assert nga == ["nigeria-naira-2023"]
    assert matching_shocks("KEN", "maize", pd.Period("2023-09", "M")) == []  # other country


def test_demo_mode_attaches_no_real_shocks() -> None:
    bands = [0, 0, 0, 0, 0, ALERT, 0]
    probs: list[float | None] = [0.6] * 7
    prob, history = _series("IND", "rice", "2023-03", bands, probs)  # onset 2023-08
    assert build_replays(prob, history).iloc[0]["shocks"][0]["key"] == "india-rice-ban-2023"
    assert build_replays(prob, history, known_shocks=False).iloc[0]["shocks"] == []


def test_summary_counts() -> None:
    a = build_replays(*_series("KEN", "maize", "2021-01", [0, 0, 0, 0, ALERT], [0.9] * 5))
    b = build_replays(*_series("KEN", "rice", "2021-01", [0, 0, 0, 0, ALERT], [0.1] * 5))
    s = replay_summary(pd.concat([a, b], ignore_index=True))
    assert s["episodes"] == 2 and s["warned"] == 1 and s["warned_share"] == 0.5
    assert s["lead_counts"] == {"0": 1, "1": 0, "2": 0, "3": 1}
