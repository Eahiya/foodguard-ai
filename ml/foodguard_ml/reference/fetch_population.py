"""Refresh ``population.csv`` from the World Bank World Development Indicators.

Run with ``python -m foodguard_ml.reference.fetch_population``. It writes, for every
country in ``countries.csv``, the most recent non-empty value of:

* ``SP.POP.TOTL`` — total population, and the year it refers to;
* ``SI.POV.DDAY`` — poverty headcount ratio at the World Bank's international poverty
  line (% of population), and its survey year. The line's definition is stored in
  ``poverty_line`` exactly as the API names it, since it changes between PPP rounds.

Countries with no value are kept with blanks: nothing is filled in.
Source: World Bank, World Development Indicators, CC BY 4.0.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pandas as pd

from foodguard_ml.reference import countries

API = "https://api.worldbank.org/v2/country/{codes}/indicator/{indicator}"
OUT = Path(__file__).with_name("population.csv")


def latest(indicator: str, iso3: list[str]) -> dict[str, tuple[float, int, str]]:
    """iso3 -> (value, year, indicator name) for the most recent non-empty value."""
    r = httpx.get(
        API.format(codes=";".join(iso3), indicator=indicator),
        params={"format": "json", "mrnev": 1, "per_page": 500},
        timeout=60,
    )
    r.raise_for_status()
    payload: list[Any] = r.json()
    if len(payload) < 2 or payload[1] is None:
        return {}
    out = {}
    for row in payload[1]:
        if row.get("value") is not None and row.get("countryiso3code"):
            out[row["countryiso3code"]] = (
                float(row["value"]),
                int(row["date"]),
                str(row["indicator"]["value"]),
            )
    return out


def main() -> None:
    codes = countries()["iso3"].tolist()
    pop = latest("SP.POP.TOTL", codes)
    pov = latest("SI.POV.DDAY", codes)
    rows = []
    for c in codes:
        p, v = pop.get(c), pov.get(c)
        rows.append(
            {
                "iso3": c,
                "population": int(p[0]) if p else None,
                "population_year": p[1] if p else None,
                "poverty_share": round(v[0] / 100, 4) if v else None,
                "poverty_year": v[1] if v else None,
                "poverty_line": v[2] if v else None,
            }
        )
    df = pd.DataFrame(rows).astype({"population": "Int64", "population_year": "Int64"})
    df["poverty_year"] = df["poverty_year"].astype("Int64")
    df["retrieved"] = datetime.now(UTC).date().isoformat()
    df.to_csv(OUT, index=False)
    print(
        f"{OUT}: {df['population'].notna().sum()} populations, "
        f"{df['poverty_share'].notna().sum()} poverty rates, of {len(df)} countries"
    )


if __name__ == "__main__":
    main()
