"""Build step (demo and real), DB records and the pipeline CLI."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from foodguard_ml import config, reference
from foodguard_ml.harmonise.build import build_demo, build_real, load_processed, write_outputs
from foodguard_ml.loader import driver_records, feature_records, panel_records
from foodguard_ml.pipeline import main


def test_candidate_countries_exist_and_include_india() -> None:
    known = set(reference.countries()["iso3"])
    assert "IND" in config.CANDIDATE_COUNTRIES
    assert set(config.CANDIDATE_COUNTRIES) <= known
    assert 10 <= len(config.CANDIDATE_COUNTRIES) <= 69


def test_demo_build_writes_outputs_and_coverage() -> None:
    result = build_demo(end_month="2024-12")
    write_outputs(result)
    names = ("panel", "global_drivers", "country_drivers", "country_annual", "features", "labels")
    for name in names:
        assert (config.PROCESSED_DIR / f"{name}.parquet").exists()
    assert (config.PROCESSED_DIR / "coverage_demo.csv").exists()
    assert not (config.DOCS_DIR / "coverage.csv").exists()  # docs/ is for real data only
    assert result.coverage["qualifies"].all()
    assert result.panel["imputed"].any()  # demo gaps were forward-filled
    again = load_processed()
    assert again.demo and len(again.panel) == len(result.panel)
    assert len(again.features) == len(result.features) == len(result.panel)
    assert len(again.labels) >= len(result.panel)  # labels also cover gap months
    assert again.notes["feature_set"] == config.FEATURE_SET


def _write_interim_wfp(months: int) -> None:
    dates = pd.date_range("2015-01-15", periods=months, freq="MS") + pd.Timedelta(days=14)
    rows = []
    for d in dates:
        for market, price in (("A", 30.0), ("B", 34.0)):
            rows.append(
                ("KEN", d, "Nairobi", market, "Maize (white)", "KG", "Retail", "KES", price)
            )
    rows.append(("KEN", dates[0], "Nairobi", "A", "Rice", "KG", "Retail", "KES", 100.0))
    obs = pd.DataFrame(
        rows,
        columns=[
            "iso3",
            "date",
            "admin1",
            "market",
            "commodity",
            "unit",
            "pricetype",
            "currency",
            "price",
        ],
    )
    obs["usdprice"] = obs["price"] / 100
    for col in ("latitude", "longitude"):
        obs[col] = np.nan
    obs["category"] = "cereals"
    config.INTERIM_DIR.mkdir(exist_ok=True)
    obs.to_parquet(config.INTERIM_DIR / "wfp_observations.parquet")


def test_real_build_from_interim_files_degrades_gracefully() -> None:
    _write_interim_wfp(months=72)
    result = build_real()
    cov = result.coverage.set_index("commodity")
    assert cov.loc["maize", "qualifies"]
    assert not cov.loc["rice", "qualifies"]  # one month only
    assert set(result.qualified_panel["commodity"]) == {"maize"}
    assert result.notes["conflict"] == "unavailable: conflict features dropped"
    assert result.notes["pinksheet"] == "unavailable"
    fx = result.country_drivers["fx_implied"].dropna()
    assert fx.eq(100).all()
    # Features still build; missing sources are NaN, not invented.
    maize = result.features[result.features["commodity"] == "maize"]
    assert maize["logp_l0"].notna().all()
    assert maize["brent_log_l1"].isna().all() and maize["conflict_events_l1"].isna().all()
    write_outputs(result)
    assert (config.DOCS_DIR / "coverage.csv").exists()


def test_real_build_requires_wfp() -> None:
    with pytest.raises(FileNotFoundError):
        build_real()


def test_db_records_are_json_safe() -> None:
    result = build_demo(end_month="2012-12")
    panel = panel_records(result)
    drivers = driver_records(result)
    assert panel[0]["is_demo"] is True and panel[0]["qualifies"] is False  # < 60 months
    json.dumps(drivers[0]["driver_values"])  # no NaN / numpy types
    assert drivers[0]["sources"]["weather"] == "demo"
    expected = {"brent", "fx_implied", "precip_mm", "conflict_events"}
    assert set(drivers[0]["driver_values"]) >= expected
    assert min(d["month"] for d in drivers).isoformat() == "2010-01-15"  # no pre-2010 weather
    features = feature_records(result)
    assert len(features) == len(panel)
    json.dumps(features[-1]["features"])
    assert features[0]["feature_set"] == config.FEATURE_SET


def test_cli_demo_build(capsys: pytest.CaptureFixture[str], isolated_data_dirs: Path) -> None:
    main(["--demo", "ingest"])
    main(["--demo", "build"])
    out = capsys.readouterr().out
    assert "qualify across 6 countries (demo data)" in out
    assert "Features:" in out and "% positive" in out
    runs = [json.loads(x) for x in (isolated_data_dirs / "runs.jsonl").read_text().splitlines()]
    assert runs[-1]["source"] == "demo" and runs[-1]["status"] == "success"


def test_cli_later_phases_exit_cleanly() -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--demo", "train"])
    assert exc.value.code == 2
