"""Pipeline command line (PROMPT.md §5.7).

    python -m foodguard_ml.pipeline ingest   --sources all
    python -m foodguard_ml.pipeline build    # harmonise + features + labels
    python -m foodguard_ml.pipeline train    --models all      (Phase 3)
    python -m foodguard_ml.pipeline evaluate                   (Phase 3)
    python -m foodguard_ml.pipeline publish                    (Phase 3)
    python -m foodguard_ml.pipeline all

Demo Mode (``DEMO_MODE=true`` or ``--demo``) needs no network or credentials.
Real mode uses the candidate countries in ``FOODGUARD_COUNTRIES`` (comma-separated ISO3)
or ``config.CANDIDATE_COUNTRIES``; the modelled set is whatever passes the coverage rule.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Callable, Sequence

import pandas as pd

from foodguard_ml import config
from foodguard_ml.db import get_engine
from foodguard_ml.harmonise.build import build_demo, build_real, write_outputs
from foodguard_ml.ingest import acled, faostat, fpma, fx, pinksheet, weather, wfp_hdx
from foodguard_ml.ingest.base import SourceUnavailableError, ingestion_run
from foodguard_ml.loader import load_build

logger = logging.getLogger("foodguard_ml.pipeline")

# Order matters: WFP prices are required; the others degrade gracefully.
SOURCES: dict[str, Callable[[list[str]], object]] = {
    "wfp": lambda c: wfp_hdx.ingest(c),
    "pinksheet": lambda c: pinksheet.ingest(),
    "faostat": lambda c: faostat.ingest(c),
    "fx": lambda c: fx.fetch_wdi(c),
    "weather": lambda c: weather.ingest(c),
    "acled": lambda c: acled.ingest(c),
    "fpma": lambda c: fpma.ingest(),
}


def demo_mode(flag: bool | None) -> bool:
    """``--demo``/``--real`` win; otherwise the DEMO_MODE env var (default true)."""
    if flag is not None:
        return flag
    return os.getenv("DEMO_MODE", "true").strip().lower() in {"1", "true", "yes"}


def countries() -> list[str]:
    """Candidate countries for real-data ingestion."""
    env = os.getenv("FOODGUARD_COUNTRIES")
    if env:
        return [c.strip().upper() for c in env.split(",") if c.strip()]
    return list(config.CANDIDATE_COUNTRIES)


def cmd_ingest(demo: bool, sources: str) -> None:
    """Download raw data from each source (real mode) or record a demo run."""
    if demo:
        with ingestion_run("demo") as run:
            run.details["note"] = "synthetic data generated at build time; nothing downloaded"
        logger.info("Demo Mode: nothing to download")
        return
    chosen = list(SOURCES) if sources == "all" else [s.strip() for s in sources.split(",")]
    unknown = set(chosen) - set(SOURCES)
    if unknown:
        raise SystemExit(f"Unknown sources: {sorted(unknown)}; choose from {sorted(SOURCES)}")
    targets = countries()
    for name in chosen:
        try:
            SOURCES[name](targets)
        except SourceUnavailableError as exc:
            if name == "wfp":
                raise
            logger.warning("%s unavailable: %s", name, exc)
        except Exception:
            if name == "wfp":
                raise
            logger.exception("%s failed; continuing without it", name)


def cmd_build(demo: bool, load_db: bool) -> None:
    """Harmonise into the monthly panel, write outputs, optionally load into Postgres."""
    result = build_demo() if demo else build_real()
    write_outputs(result)
    qualifying = result.coverage[result.coverage["qualifies"]]
    print(
        f"Built {len(result.coverage)} series; {len(qualifying)} qualify across "
        f"{qualifying['iso3'].nunique()} countries ({'demo' if demo else 'real'} data)"
    )
    spike = result.labels["spike_3m"].dropna() if not result.labels.empty else pd.Series()
    print(
        f"Features: {len(result.features)} rows × {result.features.shape[1] - 3} features; "
        f"labels: {len(spike)} with a known 3-month spike label ({spike.mean():.0%} positive)"
        if len(spike)
        else f"Features: {len(result.features)} rows; no spike labels yet (history too short)"
    )
    if load_db:
        engine = get_engine()
        if engine is None:
            raise SystemExit("--load-db given but DATABASE_URL is not reachable")
        counts = load_build(engine, result)
        print(f"Loaded into Postgres: {counts}")


def _not_yet(step: str) -> None:
    print(f"`{step}` is implemented in Phase 3 (models and evaluation).", file=sys.stderr)
    raise SystemExit(2)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="foodguard_ml.pipeline", description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", dest="demo", action="store_true", default=None)
    mode.add_argument("--real", dest="demo", action="store_false")
    sub = parser.add_subparsers(dest="command", required=True)
    p_ingest = sub.add_parser("ingest", help="download raw data")
    p_ingest.add_argument("--sources", default="all", help=f"all or {','.join(SOURCES)}")
    p_build = sub.add_parser("build", help="harmonise + leakage-safe features + labels")
    p_build.add_argument("--load-db", action="store_true", help="also load into Postgres")
    p_train = sub.add_parser("train")
    p_train.add_argument("--models", default="all")
    sub.add_parser("evaluate")
    sub.add_parser("publish")
    p_all = sub.add_parser("all", help="ingest → build → train → evaluate → publish")
    p_all.add_argument("--sources", default="all")
    p_all.add_argument("--load-db", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    demo = demo_mode(args.demo)
    if args.command == "ingest":
        cmd_ingest(demo, args.sources)
    elif args.command == "build":
        cmd_build(demo, args.load_db)
    elif args.command == "all":
        cmd_ingest(demo, args.sources)
        cmd_build(demo, args.load_db)
        logger.info("train/evaluate/publish arrive in Phase 3")
    else:
        _not_yet(args.command)


if __name__ == "__main__":
    main()
