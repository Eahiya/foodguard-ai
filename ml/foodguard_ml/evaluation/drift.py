"""Data drift: has what the model sees lately moved away from what it learnt from?

For each feature, the Population Stability Index (PSI) compares its distribution in the
most recent months with the earlier reference period, binned at the reference deciles.
Levels that trend by nature (log prices, log Brent, …) and the calendar are left out:
they always "drift" and say nothing about whether the model still fits. A change in how
often a feature is missing (a source going quiet) is reported alongside.

Conventional reading: PSI < 0.1 stable, 0.1–0.25 a moderate shift, ≥ 0.25 a major shift.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from foodguard_ml.features.registry import feature_specs

MODERATE, MAJOR = 0.1, 0.25
RECENT_MONTHS = 12
MIN_ROWS = 30  # per period, else the feature is not scored
_EPS = 1e-4


def monitored_features() -> list[tuple[str, str, str]]:
    """(name, family, description) of the features drift is measured on."""
    return [
        (s.name, s.family, s.description)
        for s in feature_specs()
        if s.family != "Seasonality" and "logp_l" not in s.name and "_log_l" not in s.name
    ]


def psi(reference: np.ndarray, recent: np.ndarray, bins: int = 10) -> float:
    """Population Stability Index of ``recent`` against ``reference`` (finite values)."""
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)))
    if len(edges) < 2:  # constant in the reference: any change is a shift
        same = np.isclose(recent, edges[0]).mean() if len(recent) else 1.0
        return float((1 - same) * np.log((1 - same + _EPS) / _EPS)) if same < 1 else 0.0
    inner = edges[1:-1]
    ref = np.bincount(np.searchsorted(inner, reference, side="right"), minlength=len(edges) - 1)
    rec = np.bincount(np.searchsorted(inner, recent, side="right"), minlength=len(edges) - 1)
    p = np.clip(ref / ref.sum(), _EPS, None)
    q = np.clip(rec / rec.sum(), _EPS, None)
    return float(np.sum((q - p) * np.log(q / p)))


def status(value: float | None) -> str:
    if value is None:
        return "not_scored"
    return "major" if value >= MAJOR else "moderate" if value >= MODERATE else "stable"


def drift_report(features: pd.DataFrame, recent_months: int = RECENT_MONTHS) -> dict[str, Any]:
    """Drift of every monitored feature: recent ``recent_months`` vs all earlier months.

    ``features`` has a ``month`` column and one column per feature (one row per series
    and month).
    """
    months = pd.to_datetime(features["month"])
    if months.empty:
        return {
            "status": "not_scored",
            "features": [],
            "reference": None,
            "recent": None,
            "counts": {},
        }
    last = months.max()
    start = (last.to_period("M") - (recent_months - 1)).to_timestamp()
    is_recent = months >= start
    ref, rec = features.loc[~is_recent], features.loc[is_recent]
    rows: list[dict[str, Any]] = []
    for name, family, description in monitored_features():
        if name not in features:
            continue
        r = pd.to_numeric(ref[name], errors="coerce").to_numpy(dtype=float)
        c = pd.to_numeric(rec[name], errors="coerce").to_numpy(dtype=float)
        rf, cf = r[np.isfinite(r)], c[np.isfinite(c)]
        value = psi(rf, cf) if len(rf) >= MIN_ROWS and len(cf) >= MIN_ROWS else None
        rows.append(
            {
                "feature": name,
                "family": family,
                "description": description,
                "psi": None if value is None else round(value, 4),
                "status": status(value),
                "reference_median": float(np.median(rf)) if len(rf) else None,
                "recent_median": float(np.median(cf)) if len(cf) else None,
                "missing_reference": float(1 - len(rf) / len(r)) if len(r) else None,
                "missing_recent": float(1 - len(cf) / len(c)) if len(c) else None,
            }
        )
    rows.sort(key=lambda x: -1.0 if x["psi"] is None else -x["psi"])
    scored = [x for x in rows if x["psi"] is not None]
    worst = "not_scored"
    if scored:
        worst = status(max(x["psi"] for x in scored))
    return {
        "status": worst,
        "reference": {
            "start": months[~is_recent].min().date().isoformat() if (~is_recent).any() else None,
            "end": months[~is_recent].max().date().isoformat() if (~is_recent).any() else None,
            "rows": int(len(ref)),
        },
        "recent": {
            "start": months[is_recent].min().date().isoformat(),
            "end": last.date().isoformat(),
            "rows": int(len(rec)),
        },
        "counts": {
            s: sum(1 for x in rows if x["status"] == s)
            for s in ("stable", "moderate", "major", "not_scored")
        },
        "features": rows,
    }
