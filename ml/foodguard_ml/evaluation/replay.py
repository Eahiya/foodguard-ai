"""Crisis replay: would the spike model have warned before each real episode?

The rolling-origin back-test scores every month from the first origin onwards with a
model trained only on rows known at that fold's origin (``backtest.py``). This module
turns those out-of-sample spike probabilities into one record per **episode**:

* an episode starts in month *s* when the ALPS band reaches Alert or above and the month
  before was below Alert (the definition ``metrics.lead_times`` uses), and lasts while
  the band stays at Alert or above;
* the model **warned** with lead *k* if the probability at *s − k* (k = 1…3, the spike
  label's window) was at least ``config.SPIKE_THRESHOLD``; the lead is the largest such
  *k*, 0 if none;
* the **path** holds the months from ``LOOKBACK`` before the onset to ``LOOKAHEAD``
  after it: probability (when that month was scored out of sample), ALPS band and price.

Only episodes whose three warning months were all scored out of sample are kept, so no
record leans on an in-sample prediction. Episodes are matched to a short curated list of
known shocks (``KNOWN_SHOCKS``) as context only: the match is by date, country and
commodity, and says nothing about cause.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from foodguard_ml import config

SERIES = ["iso3", "commodity"]
WARNING_LEADS = (3, 2, 1)
LOOKBACK = 6
LOOKAHEAD = 3
REPLAY_COLUMNS = [
    "iso3",
    "commodity",
    "onset",
    "end",
    "duration_months",
    "peak_band",
    "warned",
    "lead_months",
    "max_prob_before",
    "path",
    "shocks",
]


@dataclass(frozen=True)
class KnownShock:
    """A widely reported event that moved food prices, used to label episodes."""

    key: str
    title: str
    start: str  # first month of the shock, YYYY-MM
    window_months: int  # episodes starting up to this many months later are matched
    commodities: tuple[str, ...]
    countries: tuple[str, ...] = ()  # empty: any country (a world-market shock)


# Context only. Dates are the widely reported start months; the team should check each
# entry against FAO GIEWS country briefs before relying on it.
KNOWN_SHOCKS: tuple[KnownShock, ...] = (
    KnownShock(
        "ukraine-2022",
        "Russia's invasion of Ukraine disrupts Black Sea grain and sunflower-oil exports",
        "2022-02",
        6,
        ("wheat", "maize", "vegetable_oil"),
    ),
    KnownShock(
        "india-wheat-ban-2022",
        "India restricts wheat exports",
        "2022-05",
        4,
        ("wheat",),
    ),
    KnownShock(
        "indonesia-palm-oil-ban-2022",
        "Indonesia temporarily bans palm-oil exports",
        "2022-04",
        4,
        ("vegetable_oil",),
    ),
    KnownShock(
        "pakistan-floods-2022",
        "Severe monsoon floods in Pakistan",
        "2022-07",
        6,
        ("rice", "wheat", "maize", "vegetable_oil"),
        ("PAK",),
    ),
    KnownShock(
        "sri-lanka-crisis-2022",
        "Sri Lanka's economic and currency crisis",
        "2022-02",
        8,
        ("rice", "wheat", "maize", "vegetable_oil"),
        ("LKA",),
    ),
    KnownShock(
        "india-rice-ban-2023",
        "India bans exports of non-basmati white rice",
        "2023-07",
        4,
        ("rice",),
    ),
    KnownShock(
        "nigeria-naira-2023",
        "Nigeria unifies its exchange-rate windows; the naira depreciates sharply",
        "2023-06",
        8,
        ("rice", "wheat", "maize", "vegetable_oil"),
        ("NGA",),
    ),
)


def matching_shocks(iso3: str, commodity: str, onset: pd.Period) -> list[dict[str, str]]:
    """Known shocks whose window contains the onset and that cover this series."""
    out = []
    for s in KNOWN_SHOCKS:
        start = pd.Period(s.start, "M")
        if not start <= onset <= start + s.window_months:
            continue
        if commodity not in s.commodities or (s.countries and iso3 not in s.countries):
            continue
        out.append({"key": s.key, "title": s.title, "start": s.start})
    return out


def _finite(v: Any) -> float | None:
    return float(v) if v is not None and np.isfinite(v) else None


def build_replays(
    probs: pd.DataFrame,
    history: pd.DataFrame,
    threshold: float = config.SPIKE_THRESHOLD,
    known_shocks: bool = True,
) -> pd.DataFrame:
    """One row per out-of-sample episode (columns ``REPLAY_COLUMNS``).

    ``known_shocks=False`` (Demo Mode) leaves ``shocks`` empty: real events must not be
    attached to synthetic prices.

    ``probs``: iso3, commodity, period, prob (out-of-sample spike probabilities).
    ``history``: iso3, commodity, period, alps_band, logp_l0 (log price at the month).
    """
    alert = config.ALPS_BAND_NAMES.index("Alert")
    prob = probs.set_index([*SERIES, "period"])["prob"]
    rows: list[dict[str, Any]] = []
    hist = history.dropna(subset=["alps_band"]).sort_values([*SERIES, "period"])
    for (iso3, commodity), g in hist.groupby(SERIES, sort=True):
        g = g.set_index("period")
        band = g["alps_band"]
        high = band >= alert
        prev = high.shift(1)
        starts = band.index[high & (prev == False)]  # noqa: E712 (NaN must not count)
        for s in starts:
            before = [prob.get((iso3, commodity, s - k)) for k in WARNING_LEADS]
            if any(_finite(v) is None for v in before):
                continue  # a warning month was not scored out of sample
            vals = [float(v) for v in before if v is not None]
            warned = [k for k, v in zip(WARNING_LEADS, vals, strict=True) if v >= threshold]
            # The episode lasts while the band stays at Alert or above (gaps end it).
            end = s
            while (end + 1) in band.index and band.get(end + 1, -1) >= alert:
                end = end + 1
            span = band.loc[s:end]
            path = []
            for k in range(-LOOKBACK, LOOKAHEAD + 1):
                p = s + k
                b = band.get(p)
                logp = g["logp_l0"].get(p) if "logp_l0" in g else None
                lp = _finite(logp)
                path.append(
                    {
                        "month": str(p),
                        "offset": k,
                        "prob": _finite(prob.get((iso3, commodity, p))),
                        "band": int(b) if b is not None and np.isfinite(b) else None,
                        "price": None if lp is None else round(float(np.exp(lp)), 4),
                    }
                )
            rows.append(
                {
                    "iso3": iso3,
                    "commodity": commodity,
                    "onset": str(s),
                    "end": str(end),
                    "duration_months": int(len(span)),
                    "peak_band": config.ALPS_BAND_NAMES[int(span.max())],
                    "warned": bool(warned),
                    "lead_months": max(warned) if warned else 0,
                    "max_prob_before": max(vals),
                    "path": path,
                    "shocks": (
                        matching_shocks(str(iso3), str(commodity), s) if known_shocks else []
                    ),
                }
            )
    out = pd.DataFrame(rows, columns=REPLAY_COLUMNS)
    return out.sort_values(["onset", "iso3", "commodity"]).reset_index(drop=True)


def replay_summary(replays: pd.DataFrame) -> dict[str, Any]:
    """Headline numbers for the replay page and the report."""
    if replays.empty:
        return {"episodes": 0}
    leads = replays["lead_months"].to_numpy()
    shock = replays[replays["shocks"].map(len) > 0]
    return {
        "episodes": int(len(replays)),
        "warned": int(replays["warned"].sum()),
        "warned_share": float(replays["warned"].mean()),
        "lead_counts": {str(k): int((leads == k).sum()) for k in (0, *sorted(WARNING_LEADS))},
        "known_shock_episodes": int(len(shock)),
        "known_shock_warned": int(shock["warned"].sum()) if len(shock) else 0,
        "threshold": config.SPIKE_THRESHOLD,
    }
