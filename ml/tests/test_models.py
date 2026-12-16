"""Model interfaces, intervals, calibration, anomalies and SHAP (Phase 3)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from foodguard_ml import config
from foodguard_ml.harmonise.build import BuildResult, build_demo
from foodguard_ml.labels.alps import alps_indicator, alps_projection
from foodguard_ml.models.anomaly import AnomalyDetector, driver_columns, stl_zscore
from foodguard_ml.models.classifier import SpikeClassifier
from foodguard_ml.models.dataset import make_dataset, model_columns, target_change
from foodguard_ml.models.quantile import QuantileModel
from foodguard_ml.models.regressors import make_regressor

FAST = {"n_estimators": 60, "learning_rate": 0.1}


@pytest.fixture(scope="module")
def build() -> BuildResult:
    return build_demo(end_month="2019-12")


@pytest.fixture(scope="module")
def data(build: BuildResult) -> pd.DataFrame:
    cov = build.coverage
    return make_dataset(build.features, build.labels, cov[cov["qualifies"]])


def _split(data: pd.DataFrame, h: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = data.assign(y=target_change(data, h)).dropna(subset=["y"])
    cut = pd.Period("2017-12", "M")
    return d[d["period"] <= cut - 3], d[d["period"] > cut]


def test_dataset_has_targets_and_seasonal_naive(data: pd.DataFrame) -> None:
    assert set(model_columns()) <= set(data.columns)
    assert {"snaive_chg_h1", "snaive_chg_h3", "spike_3m", "period"} <= set(data.columns)
    row = data.dropna(subset=["y_logp_h3"]).iloc[50]
    assert target_change(data.loc[[row.name]], 3).iloc[0] == pytest.approx(
        row["y_logp_h3"] - row["logp_l0"]
    )
    # Seasonal naive change uses only prices dated at or before the origin.
    g = data[(data["iso3"] == row["iso3"]) & (data["commodity"] == row["commodity"])]
    logp = g.set_index("period")["logp_l0"]
    p = row["period"]
    if not np.isnan(row["snaive_chg_h3"]):
        assert row["snaive_chg_h3"] == pytest.approx(logp[p - 9] - logp[p - 12])


@pytest.mark.parametrize("name", config.BACKTEST.models)
def test_regressor_interface_and_additive_shap(name: str, data: pd.DataFrame) -> None:
    train, test = _split(data, 3)
    params = FAST if "lightgbm" in name else None
    model = make_regressor(name, 3, params).fit(train, train["y"])
    pred = model.predict(test)
    assert pred.shape == (len(test),) and np.isfinite(pred).all()
    c = model.explain(test.head(20))
    assert c.values.shape[0] == 20
    # SHAP values add up to the prediction (exactly for trees and the linear model).
    np.testing.assert_allclose(c.base + c.values.sum(axis=1), pred[:20], atol=1e-4)
    assert set(c.names) <= set(model_columns())


def test_learned_models_beat_seasonal_naive(data: pd.DataFrame) -> None:
    train, test = _split(data, 3)
    y = test["y"].to_numpy()
    mae = {
        name: float(
            np.mean(np.abs(make_regressor(name, 3, FAST).fit(train, train["y"]).predict(test) - y))
        )
        for name in ("seasonal_naive", "lightgbm")
    }
    assert mae["lightgbm"] < mae["seasonal_naive"]


def test_quantile_interval_is_ordered_and_conformal_widens_a_narrow_interval(
    data: pd.DataFrame,
) -> None:
    train, test = _split(data, 3)
    fit, cal = (
        train[train["period"] <= train["period"].max() - 12],
        train[train["period"] > train["period"].max() - 12],
    )
    q = QuantileModel(FAST).fit(fit, fit["y"]).calibrate(cal, cal["y"])
    iv = q.predict_interval(test)
    assert (iv[:, 0] <= iv[:, 1]).all() and (iv[:, 1] <= iv[:, 2]).all()
    assert q.calibration_size_ == len(cal.dropna(subset=["y"]))
    # Shrink the raw interval artificially: the correction must grow to compensate.
    narrow = QuantileModel(FAST, alpha=0.2)
    narrow.models_ = q.models_
    narrow_mid = q.raw_quantiles(cal)[:, 1]
    narrow.raw_quantiles = lambda X: np.column_stack(  # type: ignore[method-assign]
        [narrow_mid[: len(X)], narrow_mid[: len(X)], narrow_mid[: len(X)]]
    )
    narrow.calibrate(cal, cal["y"])
    assert narrow.correction_ > max(q.correction_, 0)
    covered = np.mean(np.abs(cal["y"].to_numpy() - narrow_mid) <= narrow.correction_)
    assert covered >= 0.8


def test_isotonic_calibration_never_raises_brier_on_its_calibration_rows(
    data: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Isotonic regression minimises squared error over monotone maps (identity included).

    Out-of-sample improvement is checked over the rolling back-test folds in
    test_evaluation.py, where a single window's base-rate shift cannot decide it.
    """
    d = data.dropna(subset=["spike_3m"])
    fit = d[d["period"] <= pd.Period("2016-12", "M")]
    cal = d[d["period"] > pd.Period("2016-12", "M")]
    monkeypatch.setattr(config, "ISOTONIC_MIN_POSITIVES", 1)
    clf = SpikeClassifier(FAST).fit(fit, fit["spike_3m"]).calibrate(cal, cal["spike_3m"])
    assert clf.method_ == "isotonic"
    y = cal["spike_3m"].to_numpy()
    raw, cal_p = clf.predict_proba_raw(cal), clf.predict_proba(cal)
    assert ((cal_p >= 0) & (cal_p <= 1)).all()
    assert np.mean((cal_p - y) ** 2) <= np.mean((raw - y) ** 2) + 1e-12


def test_calibration_method_follows_positive_count(
    data: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    d = data.dropna(subset=["spike_3m"])
    clf = SpikeClassifier(FAST).fit(d, d["spike_3m"])
    monkeypatch.setattr(config, "ISOTONIC_MIN_POSITIVES", 1)
    assert clf.calibrate(d, d["spike_3m"]).method_ == "isotonic"
    monkeypatch.setattr(config, "ISOTONIC_MIN_POSITIVES", 10**9)
    assert clf.calibrate(d, d["spike_3m"]).method_ == "platt"
    assert clf.calibrate(d.head(5), pd.Series([0] * 5)).method_ == "none"


def test_stl_flags_a_planted_jump() -> None:
    rng = np.random.default_rng(0)
    t = np.arange(72)
    logp = 3 + 0.002 * t + 0.05 * np.sin(2 * np.pi * t / 12) + rng.normal(0, 0.01, 72)
    assert abs(stl_zscore(logp)) < config.STL_Z_THRESHOLD
    jumped = logp.copy()
    jumped[-1] += 0.4
    assert stl_zscore(jumped) >= config.STL_Z_THRESHOLD
    assert np.isnan(stl_zscore(logp[:20]))  # too short


def test_isolation_forest_flags_an_extreme_driver_row(
    build: BuildResult, data: pd.DataFrame
) -> None:
    from foodguard_ml.series import series_grid

    det = AnomalyDetector().fit(data)
    odd = data.tail(3).copy()
    odd.loc[odd.index[0], driver_columns()] = 50.0
    out = det.detect(odd, series_grid(build.panel))
    assert bool(out["anomaly_flag"].iloc[0])
    assert out["anomaly_source"].iloc[0] in {"isolation_forest", "both"}
    assert set(out["anomaly_source"].dropna()) <= {"stl", "isolation_forest", "both"}


def test_alps_projection_matches_the_indicator() -> None:
    rng = np.random.default_rng(1)
    n = 90
    cal = (np.arange(n) % 12) + 1
    y = 4 + 0.003 * np.arange(n) + 0.04 * np.sin(2 * np.pi * np.arange(n) / 12)
    y = y + rng.normal(0, 0.02, n)
    _, alps = alps_indicator(y, cal)
    # Projecting the actual value at t+3 from data up to t gives the indicator at t+3
    # when the three months in between are unobserved.
    hidden = y.copy()
    hidden[-3:-1] = np.nan
    _, alps_hidden = alps_indicator(hidden, cal)
    proj = alps_projection(y[:-3], cal[:-3], 3, float(y[-1]))
    assert proj == pytest.approx(alps_hidden[-1])
    assert np.isfinite(alps[-1])
