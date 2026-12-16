"""Pipeline command line (PROMPT.md §5.7).

    python -m foodguard_ml.pipeline ingest   --sources all
    python -m foodguard_ml.pipeline build    # harmonise + features + labels
    python -m foodguard_ml.pipeline train    --models all     # fit + save the model bundle
    python -m foodguard_ml.pipeline evaluate                    # rolling back-test + report
    python -m foodguard_ml.pipeline publish                     # write forecasts to the DB
    python -m foodguard_ml.pipeline all      --load-db

Demo Mode (``DEMO_MODE=true`` or ``--demo``) needs no network or credentials.
Real mode uses the candidate countries in ``FOODGUARD_COUNTRIES`` (comma-separated ISO3)
or ``config.CANDIDATE_COUNTRIES``; the modelled set is whatever passes the coverage rule.
"""

from __future__ import annotations

import argparse
import dataclasses
import logging
import os
from collections.abc import Callable, Sequence

import pandas as pd

from foodguard_ml import config
from foodguard_ml.db import get_engine
from foodguard_ml.harmonise.build import (
    BuildResult,
    build_demo,
    build_real,
    load_processed,
    write_outputs,
)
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


def cmd_build(demo: bool, load_db: bool) -> BuildResult:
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
    return result


def current_build(demo: bool) -> BuildResult:
    """The last build on disk if it matches the mode and has features; else build now."""
    try:
        result = load_processed()
    except FileNotFoundError:
        result = None
    if result is None or result.demo != demo or result.features.empty:
        logger.info("No matching %s build on disk: building now", "demo" if demo else "real")
        result = cmd_build(demo, load_db=False)
    return result


def _backtest_config(trials: int | None) -> config.BacktestConfig:
    if trials is None:
        return config.BACKTEST
    return dataclasses.replace(config.BACKTEST, tune_trials=trials)


def cmd_train(demo: bool, models: str, trials: int | None) -> None:
    """Fit the production bundle (point, interval, spike, anomaly) and save it."""
    from foodguard_ml.evaluation.tracking import log_run
    from foodguard_ml.models import registry
    from foodguard_ml.models.bundle import train_bundle

    point = None if models == "all" else models
    if point is not None and point not in config.BACKTEST.models:
        raise SystemExit(f"Unknown model {point!r}; choose from {config.BACKTEST.models}")
    build = current_build(demo)
    bundle = train_bundle(build, _backtest_config(trials), point_model=point)
    path = registry.save(bundle)
    meta = bundle.metadata
    log_run(
        experiment="foodguard-train",
        run_name=meta["version"],
        params={
            "point_model": meta["point_model"],
            "seed": meta["seed"],
            "feature_set": meta["feature_set"],
            **{f"lgbm.{k}": v for k, v in meta["lightgbm_params"].items()},
        },
        metrics={
            **{f"cqr_correction.{k}": v for k, v in meta["cqr_correction"].items()},
            **{f"training_rows.{k}": float(v) for k, v in meta["training_rows"].items()},
        },
        tags={
            "version": meta["version"],
            "data_hash": meta["data_hash"],
            "mode": "demo" if demo else "real",
            "artefact_path": str(path),
        },
        documents={"config.json": {k: v for k, v in meta.items() if k != "global_importance"}},
    )
    print(f"Trained {meta['name']} {meta['version']} → {path}")


def cmd_evaluate(demo: bool, trials: int | None, write_docs: bool = True) -> None:
    """Rolling-origin back-test, report in docs/, metrics in ml/artefacts, MLflow run.

    Afterwards, saved model versions trained on the same data get these metrics (also in
    the database when it is reachable).
    """
    from foodguard_ml.evaluation import evaluate
    from foodguard_ml.evaluation.report import report_paths
    from foodguard_ml.evaluation.run import store_replays
    from foodguard_ml.models import registry

    _, summary = evaluate(
        current_build(demo), _backtest_config(trials), write_docs=write_docs, progress=logger.info
    )
    engine = get_engine()
    refreshed = registry.refresh_metrics(demo, engine)
    replays = store_replays(engine, demo)
    if replays:
        print(f"Crisis replay: {replays} episode(s) stored in the database")
    if refreshed:
        print(f"Metrics attached to {len(refreshed)} saved version(s): {', '.join(refreshed)}")
    ho = summary["pooled"]["holdout"]
    for h in config.HORIZONS_MONTHS:
        m = ho[f"h{h}"].get(config.POINT_MODEL, {})
        sn = ho[f"h{h}"].get("seasonal_naive", {})
        print(
            f"Hold-out h={h}: MASE {m.get('mase', float('nan')):.3f} "
            f"(seasonal naive {sn.get('mase', float('nan')):.3f})"
        )
    if write_docs:
        print(f"Report: {report_paths(demo)[0]}")


def cmd_publish(demo: bool, activate: bool) -> None:
    """Publish the newest saved bundle of this mode to the database."""
    from foodguard_ml.models import registry
    from foodguard_ml.publish import publish

    engine = get_engine()
    if engine is None:
        raise SystemExit("publish needs the database: DATABASE_URL is not reachable")
    path = registry.latest(demo=demo)
    if path is None:
        raise SystemExit("No trained model of this mode: run `pipeline train` first")
    summary = publish(engine, registry.load(path), current_build(demo), path, activate)
    print(
        f"Published {summary['forecasts']} forecasts for {summary['series']} series "
        f"as {summary['version']} (active: {summary['active']})"
    )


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
    p_train = sub.add_parser("train", help="fit and save the model bundle")
    p_train.add_argument(
        "--models",
        default="all",
        help="point model for the p50 forecast; `all` = FOODGUARD_POINT_MODEL "
        f"({config.POINT_MODEL}). Choices: {', '.join(config.BACKTEST.models)}",
    )
    p_train.add_argument("--trials", type=int, default=None, help="Optuna trials (0 = defaults)")
    p_eval = sub.add_parser("evaluate", help="rolling-origin back-test and report")
    p_eval.add_argument("--trials", type=int, default=None, help="Optuna trials (0 = defaults)")
    p_pub = sub.add_parser("publish", help="write forecasts and explanations to the DB")
    p_pub.add_argument("--activate", action="store_true", help="make this version active")
    p_all = sub.add_parser("all", help="ingest → build → train → evaluate → publish")
    p_all.add_argument("--sources", default="all")
    p_all.add_argument("--load-db", action="store_true", help="also load and publish to the DB")
    p_all.add_argument("--skip-evaluate", action="store_true", help="skip the back-test")
    p_all.add_argument("--trials", type=int, default=None, help="Optuna trials (0 = defaults)")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    demo = demo_mode(args.demo)
    if args.command == "ingest":
        cmd_ingest(demo, args.sources)
    elif args.command == "build":
        cmd_build(demo, args.load_db)
    elif args.command == "train":
        cmd_train(demo, args.models, args.trials)
    elif args.command == "evaluate":
        cmd_evaluate(demo, args.trials)
    elif args.command == "publish":
        cmd_publish(demo, args.activate)
    elif args.command == "all":
        cmd_ingest(demo, args.sources)
        cmd_build(demo, args.load_db)
        cmd_train(demo, "all", args.trials)
        if not args.skip_evaluate:
            cmd_evaluate(demo, args.trials)
        if args.load_db:
            cmd_publish(demo, activate=False)


if __name__ == "__main__":
    main()
