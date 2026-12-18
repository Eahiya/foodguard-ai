"""Data contracts: good tables pass unchanged, broken ones fail with a readable message."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from foodguard_ml import demo
from foodguard_ml.ingest.base import save_interim
from foodguard_ml.validation import DataValidationError, validate_harmonised, validate_source


def _weather(**overrides: Any) -> pd.DataFrame:
    df = pd.DataFrame(
        {
            "iso3": ["BGD", "BGD"],
            "month": pd.to_datetime(["2024-01-15", "2024-02-15"]),
            "precip_mm": [12.0, 30.5],
            "temp_c": [18.2, 21.0],
            "weather_source": ["open_meteo", "open_meteo"],
        }
    )
    return df.assign(**overrides)


def test_good_table_passes_unchanged() -> None:
    df = _weather()
    out = validate_source(df, "weather_monthly")
    assert out is df


def test_every_broken_rule_is_reported_with_examples() -> None:
    bad = _weather(iso3=["bgd", "BGD"], precip_mm=[-4.0, 30.5])
    with pytest.raises(DataValidationError) as exc:
        validate_source(bad, "weather_monthly")
    msg = str(exc.value)
    assert msg.startswith("weather_monthly:")
    assert "iso3" in msg and "bgd" in msg
    assert "precip_mm" in msg and "-4.0" in msg


def test_duplicate_country_month_is_rejected() -> None:
    dup = _weather(month=pd.to_datetime(["2024-01-15", "2024-01-15"]))
    with pytest.raises(DataValidationError, match="weather_monthly"):
        validate_source(dup, "weather_monthly")


def test_future_month_is_rejected() -> None:
    nxt = (pd.Timestamp(date.today()) + pd.DateOffset(months=2)).to_period("M")
    later = nxt.start_time + pd.Timedelta(days=14)
    with pytest.raises(DataValidationError, match="current month"):
        validate_source(_weather(month=[pd.Timestamp("2024-01-15"), later]), "weather_monthly")


def test_missing_column_is_rejected_even_when_empty() -> None:
    with pytest.raises(DataValidationError, match="missing columns"):
        validate_source(pd.DataFrame(columns=["iso3", "month"]), "weather_monthly")


def test_table_without_schema_is_left_alone() -> None:
    df = pd.DataFrame({"anything": [1]})
    assert validate_source(df, "not_a_known_table") is df


def test_save_interim_does_not_write_a_broken_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from foodguard_ml import config

    monkeypatch.setattr(config, "INTERIM_DIR", tmp_path)
    with pytest.raises(DataValidationError):
        save_interim(_weather(temp_c=[18.0, 99.0]), "weather_monthly")
    assert not (tmp_path / "weather_monthly.parquet").exists()


def test_demo_build_meets_the_harmonised_contracts() -> None:
    for name, table in demo.generate_demo().items():
        validate_harmonised(table, name)
