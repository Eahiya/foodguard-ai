"""ALPS-style price-spike indicator (PROMPT.md §5.1).

For each month *m* with an observed price:

1. Fit the expected seasonal trend on **past data only**: ordinary least squares of log
   price on a polynomial time trend and 12 calendar-month dummies, using the observed
   (not imputed) months in the ``window`` months before *m*.
2. Predict the trend value for *m*.
3. ALPS = (log p_m − trend_m) / residual standard deviation of that fit.

Bands (thresholds in ``config.ALPS``): Normal < 0.25 ≤ Stress < 1.0 ≤ Alert < 2.0 ≤ Crisis.

Because each fit stops before *m*, ALPS at *m* depends only on prices up to and including
*m*. That makes the current ALPS value a legitimate feature at origin *m*, and future ALPS
values the basis of the spike label.

A trend fitted on the whole series would use later prices to judge earlier ones, so the
fit here is rolling and past-only: the indicator can then be used in back-tests without
look-ahead. The thresholds and the trend form are still to be checked against WFP's 2014
ALPS Technical Guidance Note (see docs/FEATURES.md).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from foodguard_ml import config
from foodguard_ml.config import AlpsBands, AlpsFit


def alps_indicator(
    logp_obs: np.ndarray, calendar_month: np.ndarray, fit: AlpsFit = config.ALPS_FIT
) -> tuple[np.ndarray, np.ndarray]:
    """Expected seasonal trend and ALPS value for each position of one series.

    ``logp_obs`` must be on a complete monthly grid, NaN where there is no observed
    price. ``calendar_month`` is 1–12 for each position. Returns ``(trend, alps)``,
    NaN where there is too little history.
    """
    y = np.asarray(logp_obs, dtype=float)
    cal = np.asarray(calendar_month, dtype=int)
    n = len(y)
    trend = np.full(n, np.nan)
    alps = np.full(n, np.nan)
    observed = ~np.isnan(y)
    for i in range(n):
        if not observed[i]:
            continue
        lo = max(0, i - fit.window_months)
        idx = np.arange(lo, i)[observed[lo:i]]
        if len(idx) < fit.min_observations:
            continue
        cal_i = cal[i]
        if int((cal[idx] == cal_i).sum()) < fit.min_per_calendar_month:
            continue
        # Time in years relative to m, so the prediction is at t = 0.
        t = (idx - i) / 12.0
        trend_cols = [t**d for d in range(1, fit.trend_degree + 1)]
        dummies = (cal[idx][:, None] == np.arange(1, 13)[None, :]).astype(float)
        x = np.column_stack([*trend_cols, dummies])
        keep = x.any(axis=0)
        x = x[:, keep]
        coef, _, rank, _ = np.linalg.lstsq(x, y[idx], rcond=None)
        dof = len(idx) - rank
        if dof < 5:
            continue
        resid = y[idx] - x @ coef
        sd = float(np.sqrt((resid @ resid) / dof))
        if not np.isfinite(sd) or sd <= 1e-9:
            continue
        x_i = np.concatenate([np.zeros(fit.trend_degree), np.arange(1, 13) == cal_i])[keep]
        trend[i] = float(x_i @ coef)
        alps[i] = (y[i] - trend[i]) / sd
    return trend, alps


def alps_band(alps: np.ndarray | pd.Series, bands: AlpsBands = config.ALPS) -> np.ndarray:
    """Band code per value: 0 Normal, 1 Stress, 2 Alert, 3 Crisis; NaN stays NaN."""
    a = np.asarray(alps, dtype=float)
    code = np.select(
        [a >= bands.crisis, a >= bands.alert, a >= bands.stress, a < bands.stress],
        [3.0, 2.0, 1.0, 0.0],
        default=np.nan,
    )
    return code


def band_name(code: float) -> str | None:
    """Human-readable band for a code from :func:`alps_band`."""
    if code is None or np.isnan(code):
        return None
    return config.ALPS_BAND_NAMES[int(code)]


def alps_projection(
    logp_obs: np.ndarray,
    calendar_month: np.ndarray,
    horizon: int,
    target_logp: float,
    fit: AlpsFit = config.ALPS_FIT,
) -> float:
    """ALPS value a forecast log price would have ``horizon`` months after the series end.

    The trend is fitted exactly as in :func:`alps_indicator`, on the observed months in
    the window before the target month (so on data up to the origin only), and
    extrapolated to the target month. NaN when there is too little history.
    """
    y = np.asarray(logp_obs, dtype=float)
    cal = np.asarray(calendar_month, dtype=int)
    future_cal = (cal[-1] - 1 + np.arange(1, horizon + 1)) % 12 + 1
    y_ext = np.concatenate([y, np.full(horizon - 1, np.nan), [target_logp]])
    cal_ext = np.concatenate([cal, future_cal])
    start = max(0, len(y_ext) - fit.window_months - 1)
    _, alps = alps_indicator(y_ext[start:], cal_ext[start:], fit)
    return float(alps[-1])
