"""ALPS-style labels on synthetic series with known spikes (PROMPT.md §10)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from foodguard_ml import config
from foodguard_ml.labels import alps_band, alps_indicator, band_name, build_labels


def _num(value: object) -> float:
    """A pandas scalar as float (keeps mypy happy about .loc lookups)."""
    return float(str(value))


def _series(n: int = 120, seed: int = 0, spikes: dict[int, float] | None = None) -> pd.DataFrame:
    """Trend + seasonality + small noise, with log-price jumps at given positions."""
    rng = np.random.default_rng(seed)
    months = pd.period_range("2010-01", periods=n, freq="M")
    t = np.arange(n)
    logp = (
        np.log(30)
        + 0.004 * t
        + 0.05 * np.sin(2 * np.pi * months.month.to_numpy() / 12)
        + rng.normal(0, 0.02, n)
    )
    for pos, size in (spikes or {}).items():
        logp[pos] += size
    return pd.DataFrame(
        {
            "iso3": "IND",
            "commodity": "rice",
            "month": months.to_timestamp() + pd.Timedelta(days=14),
            "price_local": np.exp(logp),
            "price_usd": np.exp(logp) / 70,
            "currency": "INR",
            "unit": "KG",
            "pricetype": "Retail",
            "source_commodity": "Rice",
            "n_markets": 5,
            "imputed": False,
            "source": "demo",
        }
    )


def test_band_edges_follow_config() -> None:
    b = config.ALPS
    values = [b.stress - 1e-9, b.stress, b.alert - 1e-9, b.alert, b.crisis - 1e-9, b.crisis]
    assert alps_band(np.array(values)).tolist() == [0, 1, 1, 2, 2, 3]
    assert np.isnan(alps_band(np.array([np.nan]))[0])
    assert [band_name(c) for c in (0.0, 1.0, 2.0, 3.0)] == ["Normal", "Stress", "Alert", "Crisis"]
    assert band_name(float("nan")) is None


def test_calm_series_is_mostly_normal_or_stress() -> None:
    labels = build_labels(_series())
    bands = labels["alps_band"].dropna()
    assert len(bands) > 60
    # Gaussian noise: Alert or worse should be rare (about 16% in theory for z >= 1).
    assert (bands >= 2).mean() < 0.25
    assert (bands == 3).mean() < 0.06


def test_known_spike_is_crisis_and_labelled_ahead() -> None:
    spike_at = 80
    labels = build_labels(_series(spikes={spike_at: 0.35}))
    assert labels.loc[spike_at, "alps_band"] == 3
    assert _num(labels.loc[spike_at, "alps"]) > 5
    # Origins 1–3 months before the spike see it inside the 3-month horizon.
    for origin in (spike_at - 3, spike_at - 2, spike_at - 1):
        assert labels.loc[origin, "spike_3m"] == 1
        assert labels.loc[origin, "band_max_3m"] == 3
    # The month of the spike itself does not count for its own label.
    assert _num(labels.loc[spike_at - 4, "band_max_3m"]) < 3


def test_targets_are_never_imputed() -> None:
    panel = _series()
    panel.loc[50, "imputed"] = True  # a forward-filled month
    panel = panel.drop(index=60)  # a month with no data at all
    labels = build_labels(panel).set_index("month")
    month = panel["month"]
    filled, gap = month.loc[50], month.loc[59] + pd.DateOffset(months=1)
    before_filled = month.loc[49]
    assert np.isnan(labels.loc[before_filled, "y_logp_h1"])
    assert np.isnan(labels.loc[gap - pd.DateOffset(months=3), "y_logp_h3"])
    assert np.isnan(labels.loc[filled, "alps"])  # no ALPS on an imputed price
    assert labels.loc[filled, "imputed"]
    assert len(labels) == 120  # the gap month is back on the grid
    # Targets equal the observed log price h months ahead.
    assert labels["y_logp_h1"].iloc[10] == pytest.approx(labels["logp"].iloc[11])
    assert labels["y_logp_h3"].iloc[10] == pytest.approx(labels["logp"].iloc[13])


def test_spike_label_is_unknown_without_enough_future() -> None:
    labels = build_labels(_series(n=100))
    assert labels["spike_3m"].iloc[-1:].isna().all()
    assert labels["spike_3m"].iloc[-3:].isna().all()
    known = labels["spike_3m"].dropna()
    assert set(known.unique()) <= {0.0, 1.0}


def test_alps_uses_no_later_prices() -> None:
    base = _series(n=110, seed=3)
    cut = 90
    changed = base.copy()
    changed.loc[cut + 1 :, "price_local"] *= 3.0
    a = build_labels(base)["alps"].iloc[: cut + 1]
    b = build_labels(changed)["alps"].iloc[: cut + 1]
    pd.testing.assert_series_equal(a, b)


def test_short_history_gives_no_alps() -> None:
    fit = config.ALPS_FIT
    labels = build_labels(_series(n=fit.min_observations))
    assert labels["alps"].isna().all()


def test_alps_indicator_matches_hand_fit() -> None:
    """One month checked against a direct least-squares fit."""
    rng = np.random.default_rng(7)
    n = 72
    cal = (np.arange(n) % 12) + 1
    y = 0.01 * np.arange(n) + 0.1 * (cal == 7) + rng.normal(0, 0.03, n)
    trend, alps = alps_indicator(y, cal)
    i = 70
    idx = np.arange(i - config.ALPS_FIT.window_months, i)
    x = np.column_stack([(idx - i) / 12.0, cal[idx][:, None] == np.arange(1, 13)])
    coef, *_ = np.linalg.lstsq(x.astype(float), y[idx], rcond=None)
    resid = y[idx] - x.astype(float) @ coef
    sd = np.sqrt(resid @ resid / (len(idx) - 13))
    expected_trend = coef[1 + cal[i] - 1]
    assert trend[i] == pytest.approx(expected_trend)
    assert alps[i] == pytest.approx((y[i] - expected_trend) / sd)
