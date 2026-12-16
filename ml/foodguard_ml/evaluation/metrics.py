"""Forecast and classification metrics (PROMPT.md §5.4).

Point errors are computed on two scales:

* **log scale**: ``e = predicted log change − actual log change`` (equal to the error in
  log price). MAE and RMSE here are scale-free across countries and currencies.
* **price units**: ``price = exp(logp_l0 + change)``. MAPE and sMAPE (in %) and the
  per-series MAE/RMSE in local currency use this scale.

**MASE** divides each absolute log error by the seasonal-naive in-sample MAE of the same
series and horizon on that fold's *training* rows, then averages. Below 1 means better
than the seasonal-naive forecast the model would have been compared with at the time.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from foodguard_ml import config

SERIES = ["iso3", "commodity"]


def _finite(*arrays: np.ndarray) -> np.ndarray:
    ok = np.ones(len(arrays[0]), dtype=bool)
    for a in arrays:
        ok &= np.isfinite(a)
    return ok


def point_metrics(df: pd.DataFrame) -> dict[str, float]:
    """Pooled metrics for rows with ``y_true``, ``y_pred``, ``logp_l0`` and ``mase_scale``."""
    y = df["y_true"].to_numpy(float)
    p = df["y_pred"].to_numpy(float)
    ok = _finite(y, p)
    if not ok.any():
        return {"n": 0}
    err = p[ok] - y[ok]
    base = df["logp_l0"].to_numpy(float)[ok]
    actual, forecast = np.exp(base + y[ok]), np.exp(base + p[ok])
    out: dict[str, float] = {
        "n": int(ok.sum()),
        "mae_log": float(np.mean(np.abs(err))),
        "rmse_log": float(np.sqrt(np.mean(err**2))),
        "bias_log": float(np.mean(err)),
        "mape": float(100 * np.mean(np.abs(forecast - actual) / actual)),
        "smape": float(
            100 * np.mean(2 * np.abs(forecast - actual) / (np.abs(actual) + np.abs(forecast)))
        ),
    }
    scale = df["mase_scale"].to_numpy(float)[ok]
    good = np.isfinite(scale) & (scale > 1e-9)
    out["mase"] = float(np.mean(np.abs(err[good]) / scale[good])) if good.any() else float("nan")
    if {"p10", "p90"} <= set(df.columns):
        lo, hi = df["p10"].to_numpy(float)[ok], df["p90"].to_numpy(float)[ok]
        have = _finite(lo, hi)
        if have.any():
            inside = (y[ok][have] >= lo[have]) & (y[ok][have] <= hi[have])
            out["coverage_80"] = float(inside.mean())
            out["width_80_log"] = float(np.mean(hi[have] - lo[have]))
            # Width as a share of the forecast price, easier to read than log units.
            out["width_80_pct"] = float(100 * np.mean(np.exp(hi[have]) - np.exp(lo[have])))
    return out


def per_series_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """MAE and RMSE in price units (local currency) and log MAE, per series."""
    d = df.dropna(subset=["y_true", "y_pred"]).copy()
    d["actual"] = np.exp(d["logp_l0"] + d["y_true"])
    d["err_price"] = np.exp(d["logp_l0"] + d["y_pred"]) - d["actual"]
    d["abs_log"] = (d["y_pred"] - d["y_true"]).abs()
    g = d.groupby(SERIES)
    return pd.DataFrame(
        {
            "n": g.size(),
            "mae_price": g["err_price"].apply(lambda e: float(np.mean(np.abs(e)))),
            "rmse_price": g["err_price"].apply(lambda e: float(np.sqrt(np.mean(e**2)))),
            "mean_price": g["actual"].mean(),
            "mae_log": g["abs_log"].mean(),
        }
    ).reset_index()


def mase_scales(train: pd.DataFrame, horizon: int) -> pd.Series:
    """Seasonal-naive in-sample MAE per series on a fold's training rows (log scale)."""
    err = (train[f"snaive_chg_h{horizon}"] - train["y_chg"]).abs()
    return err.groupby([train["iso3"], train["commodity"]]).mean().rename("mase_scale")


def _auc(y: np.ndarray, p: np.ndarray) -> tuple[float, float]:
    from sklearn.metrics import average_precision_score, roc_auc_score

    if len(np.unique(y)) < 2:
        return float("nan"), float("nan")
    return float(roc_auc_score(y, p)), float(average_precision_score(y, p))


def reliability(y: np.ndarray, p: np.ndarray, bins: int = 10) -> list[dict[str, float]]:
    """Mean predicted vs observed frequency in equal-width probability bins."""
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    out = []
    for b in range(bins):
        m = idx == b
        if m.any():
            out.append(
                {
                    "bin_lo": float(edges[b]),
                    "bin_hi": float(edges[b + 1]),
                    "n": int(m.sum()),
                    "mean_pred": float(p[m].mean()),
                    "observed": float(y[m].mean()),
                }
            )
    return out


def classification_metrics(
    df: pd.DataFrame, threshold: float = config.SPIKE_THRESHOLD
) -> dict[str, Any]:
    """Spike-model metrics for rows with ``label``, ``prob_raw`` and ``prob``."""
    d = df.dropna(subset=["label", "prob"])
    if d.empty:
        return {"n": 0}
    y = d["label"].to_numpy(int)
    p = d["prob"].to_numpy(float)
    raw = d["prob_raw"].to_numpy(float)
    roc, pr = _auc(y, p)
    pred = p >= threshold
    tp = int((pred & (y == 1)).sum())
    return {
        "n": len(d),
        "positives": int(y.sum()),
        "base_rate": float(y.mean()),
        "roc_auc": roc,
        "pr_auc": pr,
        "brier": float(np.mean((p - y) ** 2)),
        "brier_raw": float(np.mean((raw - y) ** 2)),
        "precision": float(tp / pred.sum()) if pred.any() else float("nan"),
        "recall": float(tp / (y == 1).sum()) if (y == 1).any() else float("nan"),
        "threshold": threshold,
        "reliability": reliability(y.astype(float), p),
    }


def lead_times(
    probs: pd.DataFrame,
    bands: pd.DataFrame,
    tested: pd.PeriodIndex | None = None,
    threshold: float = config.SPIKE_THRESHOLD,
) -> dict[str, Any]:
    """How early the spike model warned of each Alert/Crisis episode.

    An episode starts in month *s* when the ALPS band reaches Alert or above and the
    month before was below Alert. The model "warned" with lead *k* if the forecast made
    at origin *s − k* (k = 1…3, the spike_3m window) had probability ≥ threshold; the lead
    time is the largest such *k*. Only episodes whose three preceding origins were all
    forecast out of sample are counted.

    ``probs``: iso3, commodity, period, prob. ``bands``: iso3, commodity, period, alps_band.
    """
    alert = config.ALPS_BAND_NAMES.index("Alert")
    b = bands.dropna(subset=["alps_band"]).sort_values([*SERIES, "period"])
    prob = probs.set_index([*SERIES, "period"])["prob"]
    leads: list[int] = []
    for key, g in b.groupby(SERIES):
        band = g.set_index("period")["alps_band"]
        high = band >= alert
        prev = high.shift(1)
        starts = band.index[high & (prev == False)]  # noqa: E712 (NaN must not count)
        for s in starts:
            if tested is not None and s not in tested:
                continue
            ps = [prob.get((*key, s - k)) for k in (3, 2, 1)]
            if any(v is None or not np.isfinite(v) for v in ps):
                continue
            vals = [float(v) for v in ps if v is not None]
            warned = [k for k, v in zip((3, 2, 1), vals, strict=True) if v >= threshold]
            leads.append(max(warned) if warned else 0)
    arr = np.asarray(leads)
    if not len(arr):
        return {"episodes": 0}
    hit = arr[arr > 0]
    return {
        "episodes": int(len(arr)),
        "warned": int(len(hit)),
        "warned_share": float(len(hit) / len(arr)),
        "median_lead_months": float(np.median(hit)) if len(hit) else float("nan"),
        "lead_counts": {str(k): int((arr == k).sum()) for k in (0, 1, 2, 3)},
    }
