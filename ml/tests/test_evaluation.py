"""Back-test, metrics, report, explanations, bundle and CLI (Phase 3)."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast
from unittest import mock

import numpy as np
import pandas as pd
import pytest

from foodguard_ml import config
from foodguard_ml.evaluation.backtest import BacktestResult, make_folds, run_backtest
from foodguard_ml.evaluation.metrics import lead_times, point_metrics
from foodguard_ml.evaluation.report import render_markdown, summarise
from foodguard_ml.explain import family_drivers, feature_phrase, grouped, narrative, risk_word
from foodguard_ml.harmonise.build import BuildResult, build_demo
from foodguard_ml.models import regressors
from foodguard_ml.models.bundle import ModelBundle
from foodguard_ml.models.dataset import make_dataset
from foodguard_ml.pipeline import main

SMALL = dataclasses.replace(
    config.BACKTEST,
    first_origin="2016-01",
    step_months=12,
    holdout_months=12,
    tune_trials=0,
    models=("seasonal_naive", "elastic_net", "lightgbm"),
)
FAST_LGBM = {**regressors.LGBM_DEFAULTS, "n_estimators": 120, "learning_rate": 0.08}


@pytest.fixture(scope="module")
def build() -> BuildResult:
    return build_demo(end_month="2021-12")


@pytest.fixture(scope="module")
def data(build: BuildResult) -> pd.DataFrame:
    cov = build.coverage
    return make_dataset(build.features, build.labels, cov[cov["qualifies"]])


@pytest.fixture(scope="module")
def result(data: pd.DataFrame) -> Iterator[BacktestResult]:
    with mock.patch.dict(regressors.LGBM_DEFAULTS, FAST_LGBM):
        yield run_backtest(data, SMALL)


# ------------------------------------------------------------------------------- folds


def test_folds_respect_the_gap_and_end_with_the_holdout(data: pd.DataFrame) -> None:
    folds = make_folds(data["period"], SMALL)
    last = data["period"].max()
    assert folds[-1].holdout and folds[-1].test_end == last
    assert folds[-1].origin == last - (SMALL.holdout_months - 1)
    assert not any(f.holdout for f in folds[:-1])
    for f in folds:
        assert f.train_end == f.origin - SMALL.gap_months
        assert f.train_end + max(config.HORIZONS_MONTHS) <= f.origin  # targets were known
    for a, b in zip(folds, folds[1:], strict=False):
        assert a.test_end < b.origin  # test windows never overlap
    assert folds[-2].test_end < folds[-1].origin


def test_backtest_trains_only_on_rows_known_at_each_origin(result: BacktestResult) -> None:
    """Every prediction comes from a fold whose test window starts at or after the origin."""
    p = result.predictions
    origins = pd.PeriodIndex(p["origin"], freq="M")
    assert (pd.PeriodIndex(p["period"], freq="M") >= origins).all()
    by_fold = {f.index: f for f in result.folds}
    for fold_id, g in p.groupby("fold"):
        f = by_fold[int(cast(Any, fold_id))]
        assert g["period"].min() >= f.origin and g["period"].max() <= f.test_end


# ------------------------------------------------------------------------- smoke test


def test_advanced_model_beats_seasonal_naive_on_mase(result: BacktestResult) -> None:
    summary = summarise(result)
    for h in config.HORIZONS_MONTHS:
        block = summary["pooled"]["backtest"][f"h{h}"]
        assert block["lightgbm"]["mase"] < block["seasonal_naive"]["mase"]
        assert block["lightgbm"]["mae_log"] < block["seasonal_naive"]["mae_log"]


def test_interval_coverage_is_close_to_target(result: BacktestResult) -> None:
    q = result.predictions[result.predictions["model"] == "lightgbm_quantile"]
    inside = (q["y_true"] >= q["p10"]) & (q["y_true"] <= q["p90"])
    assert 0.7 <= inside.mean() <= 0.9
    assert (q["p10"] <= q["y_pred"]).all() and (q["y_pred"] <= q["p90"]).all()


def test_calibration_lowers_brier_out_of_sample(result: BacktestResult) -> None:
    s = result.spike.dropna(subset=["label"])
    y = s["label"].to_numpy()
    assert np.mean((s["prob"] - y) ** 2) <= np.mean((s["prob_raw"] - y) ** 2)
    assert set(s["calibration"]) <= {"isotonic", "platt", "none"}


def test_summary_and_report(result: BacktestResult) -> None:
    summary = summarise(result)
    assert set(summary["pooled"]) == {"backtest", "holdout"}
    assert summary["classification"]["backtest"]["n"] > 0
    assert len(summary["data_hash"]) == 64
    assert summary["settings"]["seed"] == config.RANDOM_SEED
    md = render_markdown(summary, demo=True, figures={})
    assert "SYNTHETIC DATA" in md and "MASE" in md and "Lead time" in md
    assert "SYNTHETIC" not in render_markdown(summary, demo=False, figures={})
    json.dumps(summary, default=str)  # JSON-able for metrics.json and MLflow


# ---------------------------------------------------------------------------- metrics


def test_point_metrics_on_known_numbers() -> None:
    df = pd.DataFrame(
        {
            "y_true": [0.0, 0.1],
            "y_pred": [0.1, 0.1],
            "logp_l0": [np.log(100.0), np.log(100.0)],
            "mase_scale": [0.05, 0.05],
            "p10": [-0.1, 0.0],
            "p90": [0.05, 0.05],
        }
    )
    m = point_metrics(df)
    assert m["mae_log"] == pytest.approx(0.05)
    assert m["rmse_log"] == pytest.approx(np.sqrt(0.005))
    assert m["mase"] == pytest.approx(1.0)
    assert m["coverage_80"] == pytest.approx(0.5)
    assert m["mape"] == pytest.approx(100 * (np.exp(0.1) - 1) / 2)


def test_lead_times_count_warnings_before_an_episode() -> None:
    periods = pd.period_range("2020-01", periods=12, freq="M")
    bands = pd.DataFrame(
        {
            "iso3": "AAA",
            "commodity": "rice",
            "period": periods,
            "alps_band": [0, 0, 0, 0, 0, 0, 2, 3, 2, 0, 0, 0],
        }
    )
    probs = bands[["iso3", "commodity", "period"]].assign(prob=0.1)
    probs.loc[probs["period"] == periods[4], "prob"] = 0.8  # 2 months before the episode
    out = lead_times(probs, bands)
    assert out["episodes"] == 1 and out["warned"] == 1
    assert out["lead_counts"]["2"] == 1 and out["median_lead_months"] == 2.0


# ------------------------------------------------------------------------- explanations


def test_feature_phrases_and_narrative() -> None:
    assert feature_phrase("mom_3m", np.log(1.12), "rice") == (
        "local rice prices rose 12% over the last 3 months"
    )
    assert "weakened 10%" in str(feature_phrase("fx_chg_3m", np.log(1.10), "wheat"))
    assert "below normal" in str(feature_phrase("rain_anom_l2", np.log(0.7), "maize"))
    assert feature_phrase("imputed_now", 0.0, "rice") is None
    assert risk_word(0.7) == "high" and risk_word(0.4) == "moderate" and risk_word(0.1) == "low"
    text = narrative(
        "rice",
        "Kenya",
        0.65,
        [
            ("Exchange rate", 0.4, "the local currency weakened 10% against the US dollar"),
            ("Weather", -0.2, "rainfall last month was 20% above normal"),
            ("Fuel", 0.01, "crude oil rose 1% over 3 months"),
        ],
        3,
        -0.05,
        0.04,
        0.12,
    )
    assert text.startswith("Rice in Kenya: high risk")
    assert "weakened 10%" in text and "above normal" in text
    assert "crude oil" not in text  # below the mention threshold
    assert "not proven causes" in text


# --------------------------------------------------------------- bundle and registry


@pytest.fixture(scope="module")
def bundle(build: BuildResult) -> ModelBundle:
    from foodguard_ml.models.bundle import train_bundle

    with mock.patch.dict(regressors.LGBM_DEFAULTS, FAST_LGBM):
        return train_bundle(build, SMALL, params={})


def test_bundle_forecasts_are_valid(bundle: ModelBundle, build: BuildResult) -> None:
    f = bundle.forecast(build)
    n_series = int(build.coverage["qualifies"].sum())
    assert len(f) == n_series * len(config.HORIZONS_MONTHS)
    assert (f["p10"] <= f["p50"]).all() and (f["p50"] <= f["p90"]).all()
    assert (f["p10"] > 0).all()
    assert f["spike_prob"].between(0, 1).all()
    assert set(f["alps_band"]) <= {"normal", "stress", "alert", "crisis"}
    assert set(f["anomaly_source"].dropna()) <= {"stl", "isolation_forest", "both"}
    assert (pd.to_datetime(f["data_as_of"]) <= pd.to_datetime(f["origin_month"])).all()
    row = f.iloc[0]
    assert len(row["shap"]["price"]["top"]) == 10 and len(row["shap"]["spike"]["top"]) == 10
    spike = row["shap"]["spike"]
    raw = bundle.spike.predict_proba_raw(_latest_row(bundle, build, row))[0]
    assert spike["output"] == pytest.approx(np.log(raw / (1 - raw)), abs=1e-6)
    assert spike["base"] + sum(row["grouped"]["spike"].values()) == pytest.approx(
        spike["output"], abs=1e-4
    )
    assert spike["probability"] == pytest.approx(row["spike_prob"])
    assert "risk of a price spike" in row["narrative"]
    json.dumps(row["shap"]), json.dumps(row["grouped"])  # stored as JSONB
    imp = bundle.metadata["global_importance"]
    assert {"price_h1", "price_h3", "spike"} <= set(imp)
    assert set(imp["spike"]["families"]) <= {*config_families(), "Country and commodity"}


def _latest_row(bundle: ModelBundle, build: BuildResult, row: pd.Series) -> pd.DataFrame:
    cov = build.coverage
    d = make_dataset(build.features, build.labels, cov[cov["qualifies"]])
    d = d[(d["iso3"] == row["iso3"]) & (d["commodity"] == row["commodity"])]
    return d.dropna(subset=["logp_l0"]).sort_values("period").tail(1)


def config_families() -> tuple[str, ...]:
    from foodguard_ml.features import FAMILIES

    return FAMILIES


def test_family_drivers_sum_to_the_shap_total(bundle: ModelBundle, build: BuildResult) -> None:
    latest = _latest_row(bundle, build, pd.Series({"iso3": "KEN", "commodity": "maize"}))
    c = bundle.spike.explain(latest)
    g = grouped(c, 0)
    assert sum(g.values()) == pytest.approx(float(c.values[0].sum()))
    drivers = family_drivers(c, latest, 0, "maize")
    assert all(isinstance(p, str) and p for _, _, p in drivers)


def test_registry_round_trip(
    bundle: ModelBundle, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from foodguard_ml.models import registry

    monkeypatch.setattr(config, "ARTEFACTS_DIR", tmp_path / "artefacts")
    path = registry.save(bundle)
    for name in (
        "model.joblib",
        "config.json",
        "metrics.json",
        "feature_list.json",
        "global_importance.json",
        "data_hash",
    ):
        assert (path / name).exists(), name
    assert registry.latest(demo=True) == path and registry.latest(demo=False) is None
    loaded = registry.load(path)
    assert loaded.metadata["version"] == bundle.metadata["version"]
    cfg = json.loads((path / "config.json").read_text())
    assert cfg["seed"] == config.RANDOM_SEED and cfg["data_hash"] == bundle.metadata["data_hash"]


def test_refresh_metrics_attaches_a_later_evaluation(
    bundle: ModelBundle, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from foodguard_ml.models import registry

    monkeypatch.setattr(config, "ARTEFACTS_DIR", tmp_path / "artefacts")
    path = registry.save(bundle)
    digest = (path / "data_hash").read_text().strip()
    out = tmp_path / "artefacts" / "evaluation" / "demo"
    out.mkdir(parents=True)
    (out / "metrics.json").write_text(json.dumps({"data_hash": "other", "pooled": {"x": 1}}))
    assert registry.refresh_metrics(demo=True) == []  # other data: left alone
    summary = {"data_hash": digest, "pooled": {"x": 1}, "over_time": [{"fold": 0}], "junk": 1}
    (out / "metrics.json").write_text(json.dumps(summary))
    assert registry.refresh_metrics(demo=True) == [path.name]
    assert registry.refresh_metrics(demo=False) == []
    saved = json.loads((path / "metrics.json").read_text())
    assert saved["pooled"] == {"x": 1} and saved["over_time"] == [{"fold": 0}]
    assert "junk" not in saved


# -------------------------------------------------------------------------------- CLI


def test_cli_train_saves_and_publish_needs_a_database(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from foodguard_ml.models import registry

    monkeypatch.setattr(config, "ARTEFACTS_DIR", tmp_path / "artefacts")
    monkeypatch.setattr(config, "MLFLOW_TRACKING_URI", (tmp_path / "mlruns").as_uri())
    monkeypatch.setattr(config, "BACKTEST", SMALL)
    monkeypatch.setattr("foodguard_ml.pipeline.build_demo", lambda: build_demo(end_month="2018-12"))
    with mock.patch.dict(regressors.LGBM_DEFAULTS, FAST_LGBM):
        main(["--demo", "train", "--trials", "0"])
    assert "Trained foodguard-global" in capsys.readouterr().out
    assert registry.latest(demo=True) is not None
    assert any((tmp_path / "mlruns").rglob("meta.yaml"))  # logged to MLflow
    with pytest.raises(SystemExit, match="DATABASE_URL"):
        main(["--demo", "publish"])
    with pytest.raises(SystemExit, match="Unknown model"):
        main(["--demo", "train", "--models", "prophet"])
