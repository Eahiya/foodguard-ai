"""SHAP explanations for published forecasts (PROMPT.md §5.3).

For every forecast we store:

* ``shap``: the top 10 features by |SHAP| with their values, plus the base value and the
  model output, for the price model (units: log price change) and the spike model
  (units: log-odds, before calibration; calibration is monotone, so the ranking holds);
* ``grouped``: SHAP summed by driver family (``features.FAMILIES``; country and
  commodity identity form their own group);
* ``narrative``: a short plain-language summary built from templates (no LLM), which
  only states what the numbers show.

SHAP shows what the model relied on for this forecast. It is not proof of cause, and the
narrative says so.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from foodguard_ml import config
from foodguard_ml.features import feature_family
from foodguard_ml.models.base import Contributions

IDENTITY = "Country and commodity"
TOP_K = 10


def families() -> dict[str, str]:
    fam = feature_family()
    fam.update({"iso3": IDENTITY, "commodity": IDENTITY})
    return fam


def _jsonable(v: Any) -> Any:
    if isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, float) and not np.isfinite(v):
        return None
    return v


def top_features(
    contrib: Contributions, X: pd.DataFrame, row: int, k: int = TOP_K
) -> list[dict[str, Any]]:
    fam = families()
    vals = contrib.values[row]
    order = np.argsort(-np.abs(vals))[:k]
    xrow = X.iloc[row]
    return [
        {
            "feature": contrib.names[i],
            "family": fam.get(contrib.names[i], "Other"),
            "value": _jsonable(xrow.get(contrib.names[i])),
            "shap": float(vals[i]),
        }
        for i in order
    ]


def grouped(contrib: Contributions, row: int) -> dict[str, float]:
    fam = families()
    out: dict[str, float] = {}
    for name, v in zip(contrib.names, contrib.values[row], strict=True):
        key = fam.get(name, "Other")
        out[key] = out.get(key, 0.0) + float(v)
    return dict(sorted(out.items(), key=lambda kv: -abs(kv[1])))


def global_importance(contrib: Contributions) -> dict[str, Any]:
    """Mean |SHAP| per feature and per family over the rows explained."""
    fam = families()
    mean_abs = np.abs(contrib.values).mean(axis=0)
    by_feature = dict(
        sorted(
            ((n, float(v)) for n, v in zip(contrib.names, mean_abs, strict=True)),
            key=lambda kv: -kv[1],
        )
    )
    per_family = (
        pd.DataFrame(contrib.values, columns=contrib.names)
        .T.groupby(lambda n: fam.get(n, "Other"))
        .sum()
        .T.abs()
        .mean()
    )
    return {
        "features": by_feature,
        "families": {k: float(v) for k, v in per_family.sort_values(ascending=False).items()},
    }


def explanation_record(
    contrib: Contributions, X: pd.DataFrame, row: int, units: str, output: float
) -> dict[str, Any]:
    return {
        "units": units,
        "base": float(contrib.base[row]),
        "output": float(output),
        "top": top_features(contrib, X, row),
    }


# ------------------------------------------------------------------------- narrative


def risk_word(prob: float) -> str:
    for threshold, word in config.RISK_WORDS:
        if prob >= threshold:
            return word
    return config.RISK_WORDS[-1][1]


def _change(log_change: float) -> str:
    pct = 100 * (np.exp(log_change) - 1)
    if abs(pct) < 0.5:
        return "close to the latest price"
    return f"{pct:+.0f}% from the latest price"


def _pct(log_change: float) -> str:
    return f"{100 * (np.exp(log_change) - 1):+.0f}%"


NARRATIVE_MIN_SHAP = 0.05  # log-odds; smaller family effects are not mentioned


def _move(v: float) -> str:
    """'rose 5%' / 'fell 3%' / 'held steady' for a log change."""
    pct = 100 * (np.exp(v) - 1)
    if abs(pct) < 1:
        return "held steady"
    return f"{'rose' if v >= 0 else 'fell'} {abs(pct):.0f}%"


def _lag(feature: str) -> int:
    tail = feature.rsplit("_l", 1)[-1]
    return int(tail) if tail.isdigit() else 1


def _months_ago(k: int) -> str:
    return "last month" if k == 1 else f"{k} months ago"


def feature_phrase(feature: str, value: float | None, commodity: str) -> str | None:
    """What one input shows, in words; None if there is nothing clear to say."""
    label = config.COMMODITY_LABELS.get(commodity, commodity).lower()
    if value is None or not np.isfinite(value):
        return None
    v = float(value)
    if feature == "alps_now":
        side = "above" if v >= 0 else "below"
        return f"the {label} price is {side} its usual seasonal level (ALPS {v:+.1f})"
    if feature in ("mom_3m", "mom_6m"):
        months = feature[4]
        return f"local {label} prices {_move(v)} over the last {months} months"
    if feature == "vol_6m":
        return f"local {label} prices have moved by about {100 * v:.0f}% a month recently"
    if feature == "dist_12m_max":
        return f"the {label} price is {abs(100 * (np.exp(v) - 1)):.0f}% below its 12-month high"
    if feature.startswith("logp_l"):
        return f"the recent level of {label} prices"
    if feature.startswith("intl_chg"):
        return f"world {label} prices {_move(v)} over 3 months"
    if feature.startswith("intl_logp") or feature.startswith("ffpi"):
        return f"the level of world {label} and food prices"
    if feature.startswith("brent_chg"):
        return f"crude oil {_move(v)} over 3 months"
    if feature.startswith("brent_log"):
        return "the level of crude oil prices"
    if feature.startswith("urea"):
        return "the level of fertiliser (urea) prices"
    if feature.startswith("fx_chg"):
        months = "1 month" if feature.endswith("1m") else "3 months"
        pct = abs(100 * (np.exp(v) - 1))
        if pct < 1:
            return f"the exchange rate against the US dollar held steady over {months}"
        verb = "weakened" if v >= 0 else "strengthened"
        return f"the local currency {verb} {pct:.0f}% against the US dollar over {months}"
    if feature.startswith("rain_anom"):
        side = "above" if v >= 0 else "below"
        pct = abs(100 * (np.exp(v) - 1))
        return f"rainfall {_months_ago(_lag(feature))} was {pct:.0f}% {side} normal"
    if feature.startswith("temp_anom"):
        side = "warmer" if v >= 0 else "cooler"
        return f"{_months_ago(_lag(feature))} was {abs(v):.1f}°C {side} than normal"
    if feature.startswith("conflict_events"):
        when = "in the last 3 months" if feature.endswith("_3m") else _months_ago(_lag(feature))
        return f"{np.expm1(v):,.0f} conflict events were recorded {when}"
    if feature.startswith("conflict_fatalities"):
        when = "in the last 3 months" if feature.endswith("_3m") else _months_ago(_lag(feature))
        return f"{np.expm1(v):,.0f} conflict deaths were recorded {when}"
    if feature == "lean_season":
        return "it is the lean season" if v >= 1 else "it is outside the lean season"
    if feature.startswith(("month_", "kharif", "rabi")):
        return "the time of year"
    if feature == "import_dependency":
        return f"about {100 * v:.0f}% of {label} supply is imported"
    if feature == "n_markets_log":
        return f"this month's price comes from {np.expm1(v):,.0f} markets"
    if feature == "imputed_now":
        return "this month's price is gap-filled, not observed" if v >= 1 else None
    return None


def family_drivers(
    contrib: Contributions, X: pd.DataFrame, row: int, commodity: str
) -> list[tuple[str, float, str]]:
    """(family, summed SHAP, phrase for its strongest feature), largest |SHAP| first."""
    fam = families()
    vals = pd.Series(contrib.values[row], index=contrib.names)
    out = []
    for key, group in vals.groupby(lambda n: fam.get(n, "Other")):
        family = str(key)
        if family == IDENTITY:
            continue
        top = group.abs().idxmax()
        phrase = feature_phrase(str(top), _num(X.iloc[row].get(top)), commodity)
        if phrase:
            out.append((family, float(group.sum()), phrase))
    return sorted(out, key=lambda t: -abs(t[1]))


def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if np.isfinite(f) else None


def narrative(
    commodity: str,
    country: str,
    spike_prob: float,
    drivers: list[tuple[str, float, str]],
    horizon: int,
    p10: float,
    p50: float,
    p90: float,
) -> str:
    """Plain-language summary of one forecast (p10/p50/p90 are log changes from now).

    ``drivers`` comes from :func:`family_drivers` on the spike model's SHAP values.
    """
    label = config.COMMODITY_LABELS.get(commodity, commodity)
    word = risk_word(spike_prob)
    text = (
        f"{label} in {country}: {word} risk of a price spike in the next "
        f"{config.SPIKE_HORIZON_MONTHS} months ({100 * spike_prob:.0f}%). "
        f"The {horizon}-month forecast is {_change(p50)} "
        f"(80% range {_pct(p10)} to {_pct(p90)})."
    )
    strong = [d for d in drivers if abs(d[1]) >= NARRATIVE_MIN_SHAP]
    up = [phrase for _, v, phrase in strong if v > 0][:2]
    down = [phrase for _, v, phrase in strong if v < 0][:2]
    if up:
        text += " Pushing the risk up: " + "; ".join(up) + "."
    if down:
        text += " Holding it down: " + "; ".join(down) + "."
    text += " These are the inputs the model relied on, not proven causes."
    return text
