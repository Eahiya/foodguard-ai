# FoodGuard AI — Architecture

## System overview

```mermaid
flowchart LR
    subgraph Sources["External data sources"]
        WFP["WFP Global Food Prices<br/>(HDX CKAN)"]
        PINK["World Bank<br/>Pink Sheet"]
        FAOSTAT["FAOSTAT<br/>+ FAO Food Price Index"]
        FPMA["FAO GIEWS FPMA<br/>(manual CSV)"]
        ERA5["ERA5 (CDS)<br/>or Open-Meteo"]
        ACLED["ACLED (OAuth)<br/>or HDX aggregates"]
    end

    subgraph ML["ml/foodguard_ml (shared Python package)"]
        ING["ingest/<br/>raw files + ingestion_runs"]
        HAR["harmonise/<br/>monthly panel"]
        FEAT["features/ + labels/<br/>leakage-safe, ALPS"]
        MOD["models/<br/>baselines, GBMs, classifier, anomaly"]
        EVAL["evaluation/<br/>rolling-origin backtest, crisis replay"]
        EXP["explain/<br/>SHAP + narratives"]
        REG["registry.py<br/>artefacts/"]
        DEMO["Demo Mode<br/>synthetic panel"]
    end

    subgraph Runtime["docker compose"]
        DB[("PostgreSQL 16")]
        REDIS[("Redis 7")]
        API["FastAPI<br/>/api/v1"]
        WORKER["Celery worker"]
        BEAT["Celery Beat"]
        MLF["MLflow UI"]
        WEB["Next.js 15<br/>frontend"]
    end

    Sources --> ING --> HAR --> FEAT --> MOD --> EVAL
    DEMO --> HAR
    MOD --> EXP --> REG
    EVAL -. metrics .-> MLF
    EVAL -- crisis replay<br/>episodes --> DB
    REG -- publish forecasts,<br/>explanations --> DB

    BEAT -- schedule --> REDIS
    REDIS -- tasks --> WORKER
    WORKER -- runs pipeline --> ING
    API <--> DB
    API <-- cache, rate limits,<br/>job queue --> REDIS
    WEB -- HTTPS + httpOnly cookies --> API
```

## Components

| Component | Responsibility | Tech |
|---|---|---|
| `frontend` | Dashboard, country detail, what-if, models, alerts, data status, admin, about | Next.js 15 App Router, TypeScript, Tailwind v4, shadcn/ui, TanStack Query, ECharts, MapLibre |
| `api` | Auth and roles, serving stored forecasts and explanations, what-if scoring, alert rules, reports, exports, job triggers | FastAPI, Pydantic v2, SQLAlchemy 2 async, Alembic |
| `worker` | Runs ingestion, panel build, training, evaluation and publishing jobs | Celery + `foodguard_ml` |
| `beat` | Monthly `ingest → build → publish`, quarterly `train → evaluate` | Celery Beat |
| `db` | System of record: reference data, panel, features, model versions, forecasts, explanations, forecast archive, crisis-replay episodes, alerts, audit log | PostgreSQL 16 |
| `redis` | Celery broker/results, response cache (invalidated on publish), rate-limit counters | Redis 7 |
| `mlflow` | Experiment tracking UI over `ml/mlruns` | MLflow |

## Key flows

**Publish.** The pipeline writes the latest forecasts (p10/p50/p90 per horizon, spike
probability, ALPS band, anomaly flag, model version) and per-forecast SHAP + narrative
to Postgres, and appends each forecast to `forecast_archive`, the append-only record the
Track record page scores against realised prices (a forecast already archived is never
changed; anticipatory-action triggers are judged on the same archive). It then invalidates the Redis cache and evaluates alert rules. The API only
reads these stored rows, so page loads never run a model.

**Crisis replay.** `pipeline evaluate` turns the back-test's out-of-sample spike
probabilities into one row per past spike episode (did the model warn, how early, the
months around it) and replaces the `replay_episodes` rows for its mode. `GET /replays`
serves them for the Replay page.

**What-if.** `POST /whatif` loads the active model version, copies the latest feature row
for the requested series, applies the user's driver shocks, re-scores, and returns the
new forecast and the change in SHAP. It is rate-limited.

**Leakage safety.** Every feature group has a publication lag in `foodguard_ml/config.py`.
The feature builder for origin month *t* only reads source rows dated ≤ *t − lag*, and a
unit test proves it (future values set to NaN must not change the features).

## Deployment shapes

- **Local / demo:** `docker compose up` runs everything; Demo Mode needs no credentials.
- **Hosted:** frontend on Vercel; API, worker, beat, Postgres and Redis on Railway or Render
  (step-by-step guide in the README from Phase 6).
