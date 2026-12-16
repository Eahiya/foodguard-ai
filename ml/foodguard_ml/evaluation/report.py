"""Summarise a back-test and write the evaluation report (PROMPT.md §5.4).

Real data → ``docs/EVALUATION.md``. Demo data → ``docs/EVALUATION_DEMO.md`` with a
synthetic-data banner, so demo numbers are never mistaken for real performance.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd

from foodguard_ml import config
from foodguard_ml.evaluation.backtest import INTERVAL_MODEL, BacktestResult
from foodguard_ml.evaluation.metrics import (
    classification_metrics,
    lead_times,
    per_series_metrics,
    point_metrics,
)

MODEL_LABELS = {
    "seasonal_naive": "Seasonal naive (baseline)",
    "elastic_net": "Elastic Net (baseline)",
    "random_forest": "Random Forest (baseline)",
    "xgboost": "XGBoost",
    "lightgbm": "LightGBM, global",
    "lightgbm_per_commodity": "LightGBM, one per commodity",
    INTERVAL_MODEL: "LightGBM quantile p50",
}
# Validated categorical slots (dataviz reference palette), in fixed order.
SLOTS = ("#257de0", "#f47230", "#00b894", "#f2a600")
INK, MUTED, GRID = "#1f2328", "#59636e", "#e6e8eb"


def _split(df: pd.DataFrame, name: str) -> pd.DataFrame:
    if name == "backtest":
        return df[~df["holdout"]]
    if name == "holdout":
        return df[df["holdout"]]
    return df


def summarise(res: BacktestResult) -> dict[str, Any]:
    """All report numbers as plain JSON-able data."""
    p = res.predictions
    horizons = sorted(p["horizon"].unique())
    models = list(dict.fromkeys(p["model"]))
    out: dict[str, Any] = {"pooled": {}, "by_commodity": {}, "by_country": {}}
    for split in ("backtest", "holdout"):
        s = _split(p, split)
        out["pooled"][split] = {
            f"h{h}": {m: point_metrics(g) for m, g in s[s["horizon"] == h].groupby("model")}
            for h in horizons
        }
    for dim, key in (("commodity", "by_commodity"), ("iso3", "by_country")):
        for h in horizons:
            g = p[p["horizon"] == h]
            out[key][f"h{h}"] = {
                str(v): {
                    m: {k: x[k] for k in ("n", "mae_log", "mase") if k in x}
                    for m, gg in sub.groupby("model")
                    if (x := point_metrics(gg))
                }
                for v, sub in g.groupby(dim)
            }
    out["over_time"] = [
        {
            "fold": int(cast(Any, f)),
            "origin": str(o),
            "holdout": bool(ho),
            "horizon": int(cast(Any, h)),
            "model": m,
            **{k: v for k, v in point_metrics(g).items() if k in ("n", "mae_log", "mase")},
        }
        for (f, o, ho, h, m), g in p.groupby(["fold", "origin", "holdout", "horizon", "model"])
    ]
    point = config.POINT_MODEL
    out["per_series"] = {
        f"h{h}": per_series_metrics(
            p[p["holdout"] & (p["model"] == point) & (p["horizon"] == h)]
        ).to_dict("records")
        for h in horizons
    }
    sp = res.spike
    out["classification"] = {
        split: classification_metrics(_split(sp, split)) for split in ("backtest", "holdout")
    }
    out["calibration_methods"] = (
        sp.drop_duplicates("fold")["calibration"].value_counts().to_dict() if len(sp) else {}
    )
    out["lead_time"] = lead_times(sp, res.bands)
    bt = out["pooled"]["backtest"]
    ranking = {
        m: float(np.mean([bt[f"h{h}"][m]["mase"] for h in horizons]))
        for m in models
        if m != INTERVAL_MODEL
    }
    out["ranking_backtest_mase"] = dict(sorted(ranking.items(), key=lambda kv: kv[1]))
    out["published_model"] = point
    out["settings"] = res.settings
    out["tuned_params"] = res.params
    out["tuning"] = res.tuning
    out["data_hash"] = res.data_hash
    out["timings_s"] = {k: round(v, 1) for k, v in res.timings.items()}
    out["folds"] = [
        {
            "fold": f.index,
            "origin": str(f.origin),
            "test_end": str(f.test_end),
            "train_end": str(f.train_end),
            "holdout": f.holdout,
        }
        for f in res.folds
    ]
    return out


# --------------------------------------------------------------------------- figures


def _style(ax: Any) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def plot_error_over_time(summary: dict[str, Any], path: Path, horizon: int) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    df = pd.DataFrame(summary["over_time"])
    df = df[df["horizon"] == horizon]
    show = ["seasonal_naive", "elastic_net", "xgboost", config.POINT_MODEL]
    fig, ax = plt.subplots(figsize=(8, 3.8), dpi=150)
    _style(ax)
    for colour, model in zip(SLOTS, show, strict=True):
        g = df[df["model"] == model].sort_values("fold")
        x = pd.PeriodIndex(g["origin"], freq="M").to_timestamp()
        ax.plot(
            x,
            100 * g["mae_log"],
            color=colour,
            linewidth=2,
            marker="o",
            markersize=4,
            label=MODEL_LABELS[model],
        )
    ho = df[df["holdout"]]
    if len(ho):
        start = pd.Period(ho["origin"].iloc[0], "M").to_timestamp()
        ax.axvline(start, color=MUTED, linewidth=1, linestyle="--")
        ax.text(start, ax.get_ylim()[1], " hold-out", color=MUTED, fontsize=9, va="top")
    ax.set_ylabel("MAE, % (log scale ×100)", color=MUTED, fontsize=9)
    ax.set_title(
        f"Forecast error by back-test fold, {horizon}-month horizon",
        loc="left",
        color=INK,
        fontsize=11,
    )
    ax.legend(frameon=False, fontsize=8, ncol=2, loc="upper left", bbox_to_anchor=(0, -0.12))
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_reliability(summary: dict[str, Any], res: BacktestResult, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from foodguard_ml.evaluation.metrics import reliability

    sp = res.spike.dropna(subset=["label"])
    y = sp["label"].to_numpy(float)
    fig, ax = plt.subplots(figsize=(4.8, 4.4), dpi=150)
    _style(ax)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.plot([0, 1], [0, 1], color=MUTED, linewidth=1, linestyle="--", label="Perfect calibration")
    for colour, col, label in (
        (SLOTS[1], "prob_raw", "Before calibration"),
        (SLOTS[0], "prob", "After calibration"),
    ):
        r = pd.DataFrame(reliability(y, sp[col].to_numpy(float)))
        ax.plot(
            r["mean_pred"],
            r["observed"],
            color=colour,
            linewidth=2,
            marker="o",
            markersize=5,
            label=label,
        )
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("Predicted spike probability", color=MUTED, fontsize=9)
    ax.set_ylabel("Observed share of spikes", color=MUTED, fontsize=9)
    ax.set_title(
        "Spike model reliability, all out-of-sample months", loc="left", color=INK, fontsize=10
    )
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# ---------------------------------------------------------------------------- markdown


def _f(x: Any, digits: int = 3) -> str:
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "–"
    if isinstance(x, int):
        return f"{x:,}"
    return f"{x:.{digits}f}"


def _params(params: dict[str, Any]) -> str:
    if not params:
        return "defaults"
    return json.dumps(
        {k: float(f"{v:.3g}") if isinstance(v, float) else v for k, v in params.items()}
    )


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def _point_table(block: dict[str, dict[str, Any]]) -> str:
    rows = []
    for model, m in block.items():
        rows.append(
            [
                MODEL_LABELS.get(model, model),
                _f(m.get("n")),
                _f(m.get("mae_log")),
                _f(m.get("rmse_log")),
                _f(m.get("mape"), 2),
                _f(m.get("smape"), 2),
                _f(m.get("mase")),
            ]
        )
    rows.sort(key=lambda r: float(r[-1]) if r[-1] != "–" else 9e9)
    return _table(["Model", "Rows", "MAE (log)", "RMSE (log)", "MAPE %", "sMAPE %", "MASE"], rows)


def _dim_table(block: dict[str, dict[str, dict[str, Any]]], models: list[str]) -> str:
    rows = []
    for value, by_model in block.items():
        n = max((v.get("n", 0) for v in by_model.values()), default=0)
        rows.append([value, _f(int(n))] + [_f(by_model.get(m, {}).get("mase")) for m in models])
    return _table(["", "Rows"] + [MODEL_LABELS[m] for m in models], rows)


def render_markdown(summary: dict[str, Any], demo: bool, figures: dict[str, str]) -> str:
    s = summary["settings"]
    point = summary["published_model"]
    horizons = [int(h) for h in s["horizons"]]
    pooled = summary["pooled"]
    ho = pooled["holdout"]
    parts: list[str] = []
    title = "Evaluation report (Demo Mode)" if demo else "Evaluation report"
    parts.append(f"# {title}\n")
    if demo:
        parts.append(
            "> [!WARNING]\n"
            "> **SYNTHETIC DATA. These numbers say nothing about real-world accuracy.**\n"
            "> This report was produced in Demo Mode from generated prices and drivers\n"
            "> (`foodguard_ml.demo`). It shows that the evaluation machinery works end to\n"
            "> end. The real report is `docs/EVALUATION.md`, written by\n"
            "> `python -m foodguard_ml.pipeline --real evaluate`.\n"
        )
    parts.append(
        f"Generated {datetime.now(UTC):%Y-%m-%d %H:%M} UTC by "
        f"`python -m foodguard_ml.pipeline {'--demo' if demo else '--real'} evaluate`. "
        "Do not edit by hand.\n"
    )

    # Headline numbers.
    parts.append("## Summary\n")
    bullets = []
    for h in horizons:
        m, sn = ho[f"h{h}"].get(point, {}), ho[f"h{h}"].get("seasonal_naive", {})
        bullets.append(
            f"- **{h}-month price forecast** ({MODEL_LABELS[point]}, hold-out): MASE "
            f"{_f(m.get('mase'), 2)} vs {_f(sn.get('mase'), 2)} for seasonal naive; "
            f"MAPE {_f(m.get('mape'), 1)}% vs {_f(sn.get('mape'), 1)}%."
        )
    for h in horizons:
        q = ho[f"h{h}"].get(INTERVAL_MODEL, {})
        bullets.append(
            f"- **80% interval, {h}-month**: covered {_f(100 * q.get('coverage_80', np.nan), 1)}% "
            f"of hold-out outcomes; mean width {_f(q.get('width_80_pct'), 1)}% of price."
        )
    c = summary["classification"]["holdout"]
    if c.get("n"):
        bullets.append(
            f"- **Spike risk** (hold-out): ROC-AUC {_f(c['roc_auc'], 2)}, PR-AUC "
            f"{_f(c['pr_auc'], 2)} (base rate {_f(c['base_rate'], 2)}); Brier "
            f"{_f(c['brier'])} after calibration vs {_f(c['brier_raw'])} before."
        )
    lt = summary["lead_time"]
    if lt.get("episodes"):
        bullets.append(
            f"- **Early warning**: {lt['warned']} of {lt['episodes']} Alert/Crisis episodes "
            f"({_f(100 * lt['warned_share'], 0)}%) had a spike probability ≥ "
            f"{s['spike_threshold']} in the 3 months before they began; median lead "
            f"{_f(lt['median_lead_months'], 0)} months."
        )
    best = next(iter(summary["ranking_backtest_mase"]))
    bullets.append(
        f"- **Model choice**: lowest mean back-test MASE: {MODEL_LABELS[best]}. The published "
        f"p50 is the {MODEL_LABELS[point]} forecast; p10 and p90 come from the LightGBM "
        "quantile models with the conformal correction, widened where needed so that "
        "p10 ≤ p50 ≤ p90 (widening can only raise the coverage reported below)."
    )
    parts.append("\n".join(bullets) + "\n")

    # Set-up.
    folds = summary["folds"]
    parts.append("## Set-up\n")
    parts.append(
        f"- Rolling origin: {len(folds) - 1} folds, origins every {s['step_months']} months "
        f"from {s['first_origin']}; each fold trains on rows dated up to "
        f"{s['gap_months']} months before its origin, so every training target was known "
        "at the origin.\n"
        f"- Hold-out: {s['holdout_start']} to {s['last_period']} "
        f"({s['holdout_months']} months), never used for tuning or model choice.\n"
        f"- Calibration: the last {s['validation_months']} months of each training window "
        "fit the conformal interval correction and the spike-probability calibration "
        f"(isotonic with ≥ {s['isotonic_min_positives']} positives, else Platt). Methods "
        f"used per fold: {summary['calibration_methods']}.\n"
        f"- Tuning: Optuna TPE, {summary['tuning'].get('trials', 0)} trials, on pre-hold-out "
        f"rows only (validation {summary['tuning'].get('validation', '–')}). Best LightGBM "
        f"settings: `{_params(summary['tuned_params'])}`.\n"
        f"- Seed {s['seed']}; feature set `{s['feature_set']}`; data hash "
        f"`{summary['data_hash'][:16]}…`. Fit time (s): `{json.dumps(summary['timings_s'])}`.\n"
    )

    parts.append("## Price forecasts\n")
    parts.append(
        "Errors are on the log price (MAE 0.05 ≈ 5%) and in price units (MAPE, sMAPE). "
        "MASE divides each error by the seasonal-naive in-sample error of the same series "
        "on the fold's training rows: below 1 beats the baseline.\n"
    )
    for split, name in (
        ("backtest", "Rolling back-test (all folds before the hold-out)"),
        ("holdout", "Hold-out"),
    ):
        for h in horizons:
            parts.append(f"### {name}, {h}-month horizon\n")
            parts.append(_point_table(pooled[split][f"h{h}"]) + "\n")

    parts.append("### Prediction intervals (80%, p10–p90)\n")
    rows = []
    for split in ("backtest", "holdout"):
        for h in horizons:
            q = pooled[split][f"h{h}"].get(INTERVAL_MODEL, {})
            rows.append(
                [
                    split,
                    f"{h} m",
                    _f(100 * q.get("coverage_80", np.nan), 1),
                    _f(q.get("width_80_pct"), 1),
                ]
            )
    parts.append(_table(["Split", "Horizon", "Coverage %", "Mean width, % of price"], rows))
    parts.append(
        "\nTarget coverage is 80%. The interval is the LightGBM 10th–90th quantile range "
        "widened or narrowed by the conformal (CQR) correction.\n"
    )

    compare = ["seasonal_naive", "elastic_net", "lightgbm", "lightgbm_per_commodity"]
    compare = [m for m in compare if m in summary["ranking_backtest_mase"]]
    for dim, key in (("commodity", "by_commodity"), ("country", "by_country")):
        parts.append(f"## MASE by {dim} (all out-of-sample months)\n")
        for h in horizons:
            parts.append(f"**{h}-month horizon**\n")
            parts.append(_dim_table(summary[key][f"h{h}"], compare) + "\n")
    g, pc = summary["ranking_backtest_mase"].get("lightgbm"), summary["ranking_backtest_mase"].get(
        "lightgbm_per_commodity"
    )
    if g is not None and pc is not None:
        verdict = "better" if g < pc else "worse"
        parts.append(
            f"Global vs per-commodity: the pooled LightGBM's mean back-test MASE is "
            f"{_f(g)} against {_f(pc)} for one model per commodity, so pooling does "
            f"{verdict}.\n"
        )

    parts.append("## Error over time\n")
    if "error_over_time" in figures:
        parts.append(f"![Error by fold]({figures['error_over_time']})\n")
    ot = pd.DataFrame(summary["over_time"])
    h = max(horizons)
    t = ot[(ot["horizon"] == h) & ot["model"].isin(["seasonal_naive", point])]
    t = t.pivot_table(index=["fold", "origin"], columns="model", values="mae_log").reset_index()
    parts.append(
        _table(
            [
                "Fold",
                "Origin",
                f"MAE {MODEL_LABELS['seasonal_naive']}",
                f"MAE {MODEL_LABELS[point]}",
            ],
            [
                [str(r.fold), str(r.origin), _f(r.seasonal_naive), _f(getattr(r, point))]
                for r in t.itertuples()
            ],
        )
        + f"\n\n({h}-month horizon, log scale.)\n"
    )

    parts.append("## Spike risk (Alert or Crisis within 3 months)\n")
    rows = []
    for split in ("backtest", "holdout"):
        c = summary["classification"][split]
        if c.get("n"):
            rows.append(
                [
                    split,
                    _f(c["n"]),
                    _f(c["base_rate"], 2),
                    _f(c["roc_auc"]),
                    _f(c["pr_auc"]),
                    _f(c["brier_raw"]),
                    _f(c["brier"]),
                    _f(c["precision"], 2),
                    _f(c["recall"], 2),
                ]
            )
    parts.append(
        _table(
            [
                "Split",
                "Rows",
                "Base rate",
                "ROC-AUC",
                "PR-AUC",
                "Brier before",
                "Brier after",
                f"Precision @{s['spike_threshold']}",
                f"Recall @{s['spike_threshold']}",
            ],
            rows,
        )
        + "\n"
    )
    if "reliability" in figures:
        parts.append(f"![Reliability]({figures['reliability']})\n")
    if lt.get("episodes"):
        counts = lt["lead_counts"]
        parts.append(
            "**Lead time.** An episode starts in the first month a series reaches Alert or "
            "Crisis. It counts as warned *k* months ahead if the forecast made *k* months "
            "earlier (k = 1–3) gave a probability at or above the threshold; *k* is the "
            "earliest such month.\n\n"
            + _table(
                ["Lead", "Episodes"],
                [["not warned", str(counts["0"])]]
                + [
                    [f"{k} month{'s' if k != '1' else ''}", str(counts[k])] for k in ("1", "2", "3")
                ],
            )
            + "\n"
        )

    parts.append(f"## Per series, hold-out ({MODEL_LABELS[point]})\n")
    parts.append(
        "Price-unit errors are in each country's local currency per kg (or per litre), "
        "so compare them with the mean price, not across countries.\n"
    )
    for h in horizons:
        recs = summary["per_series"][f"h{h}"]
        parts.append(f"**{h}-month horizon**\n")
        parts.append(
            _table(
                ["Country", "Commodity", "Rows", "Mean price", "MAE", "RMSE", "MAE (log)"],
                [
                    [
                        r["iso3"],
                        r["commodity"],
                        _f(int(r["n"])),
                        _f(r["mean_price"], 2),
                        _f(r["mae_price"], 2),
                        _f(r["rmse_price"], 2),
                        _f(r["mae_log"]),
                    ]
                    for r in recs
                ],
            )
            + "\n"
        )

    parts.append(
        "## Reproduce\n\n"
        "```bash\n"
        f"python -m foodguard_ml.pipeline {'--demo' if demo else '--real'} build\n"
        f"python -m foodguard_ml.pipeline {'--demo' if demo else '--real'} evaluate\n"
        "```\n\n"
        "Every run is logged to MLflow (`MLFLOW_TRACKING_URI`, default `ml/mlruns`) with its "
        "settings, seed, data hash and full metrics, and saved under "
        "`ml/artefacts/evaluation/`.\n"
    )
    return "\n".join(parts)


def report_paths(demo: bool) -> tuple[Path, Path]:
    """(markdown path, figure folder)."""
    name = "EVALUATION_DEMO.md" if demo else "EVALUATION.md"
    return config.DOCS_DIR / name, config.DOCS_DIR / "img"


def write_report(summary: dict[str, Any], res: BacktestResult, demo: bool) -> list[Path]:
    doc, img = report_paths(demo)
    img.mkdir(parents=True, exist_ok=True)
    tag = "demo" if demo else "real"
    figures = {
        "error_over_time": img / f"evaluation_{tag}_error_over_time.png",
        "reliability": img / f"evaluation_{tag}_reliability.png",
    }
    plot_error_over_time(summary, figures["error_over_time"], max(summary["settings"]["horizons"]))
    plot_reliability(summary, res, figures["reliability"])
    rel = {k: f"img/{v.name}" for k, v in figures.items()}
    doc.write_text(render_markdown(summary, demo, rel))
    return [doc, *figures.values()]
