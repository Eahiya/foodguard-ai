<div align="center">

<img src="frontend/public/brand/logo-shield.svg" alt="FoodGuard AI shield logo" width="88" height="88">

# FoodGuard AI

**Predicting food price risks before they become crises.**

Explainable 1- and 3-month forecasts of staple food prices, with a calibrated
price-spike risk, for policy and humanitarian review.

[![CI](https://github.com/Eahiya/foodguard-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Eahiya/foodguard-ai/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Redis 7](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white)
![LightGBM](https://img.shields.io/badge/LightGBM-forecasts-9ACD32)
![SHAP](https://img.shields.io/badge/SHAP-explanations-FF0D57)
![Docker Compose](https://img.shields.io/badge/docker%20compose-one%20command-2496ED?logo=docker&logoColor=white)
![WCAG 2.1 AA](https://img.shields.io/badge/WCAG-2.1%20AA-1F6FEB)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[Quick start](#quick-start-demo-mode-in-under-5-minutes) ·
[Screenshots](#screenshots) ·
[How it works](#how-it-works) ·
[Model card](docs/MODEL_CARD.md) ·
[API](docs/API.md) ·
[Deployment](#deployment)

</div>

![Dashboard: world risk map, top risers and the spike-risk ranking](docs/screenshots/dashboard.png)

> [!IMPORTANT]
> FoodGuard AI is a **research prototype**. It **complements** FAO GIEWS and WFP market
> monitoring; it does not replace them. Every forecast is decision support, not a
> prediction to act on alone: read the [model card](docs/MODEL_CARD.md) first.
> All screenshots here show **Demo Mode**, whose data are synthetic, so the numbers in
> them say nothing about any real country.

## Contents

- [Why FoodGuard AI](#why-foodguard-ai)
- [Features](#features)
- [Screenshots](#screenshots)
- [Architecture](#architecture)
- [How it works](#how-it-works)
- [Tech stack](#tech-stack)
- [Quick start: Demo Mode in under 5 minutes](#quick-start-demo-mode-in-under-5-minutes)
- [Using real data](#using-real-data)
- [Local development](#local-development)
- [Models and evaluation](#models-and-evaluation)
- [API](#api)
- [Checks and tests](#checks-and-tests)
- [Configuration](#configuration)
- [Make targets](#make-targets)
- [Deployment](#deployment)
- [Troubleshooting](#troubleshooting)
- [Security](#security)
- [Responsible use](#responsible-use)
- [Project structure](#project-structure)
- [Documentation](#documentation)
- [Project status and roadmap](#project-status-and-roadmap)
- [Contributing](#contributing)
- [Team](#team)
- [Data sources and acknowledgements](#data-sources-and-acknowledgements)
- [Licence](#licence)

## Why FoodGuard AI

Sudden rises in the price of rice, wheat, maize or cooking oil hit the poorest
households first, and by the time a spike shows up in monthly market reports, the
window to act on it is short. Monitoring systems such as FAO GIEWS and WFP's Alert for
Price Spikes (ALPS) tell analysts where prices *are* abnormal. FoodGuard AI adds a
forward look: where prices are *likely to go* over the next one to three months, how
uncertain that is, and which drivers (fuel, the exchange rate, rainfall, conflict,
world prices) are pushing the risk up or down.

It is built for analysts in governments, NGOs and humanitarian agencies who need a
forecast they can question, not a black box: every number comes with its interval, its
model version, the date of the data behind it, and a plain-language explanation.

## Features

**Forecasting**
- Monthly price forecasts for **rice, wheat, maize and vegetable oil**, **1 and 3 months
  ahead**, with an **80% interval** (p10–p90) from quantile models with a conformal
  correction.
- A **calibrated spike probability**: the chance that a series reaches WFP's ALPS
  *Alert* or *Crisis* level within 3 months.
- An **anomaly flag** for prices that already look unusual.
- **Baselines first**: every advanced model is compared with seasonal naive, Elastic
  Net and Random Forest in a rolling-origin back-test, and the report says where it loses.

**Explanations**
- **SHAP** values for every forecast, grouped into driver families (price momentum,
  international prices, fuel, exchange rate, weather, conflict, seasonality,
  structural, data quality), with a **plain-language narrative**.
- A **what-if** tool: shock fuel, the exchange rate, rainfall, conflict or world prices
  and see how the forecast and spike risk move.

**For analysts**
- A world **risk map**, top risers, and a sortable spike-risk ranking.
- **Country pages** with the forecast fan chart, drivers on one time axis, and crop
  calendars as seasonal context.
- **Compare** up to 4 countries or commodities on one indexed chart.
- **Crisis replay**: every past price spike in the back-test, with the probability the
  model gave in the months before it. Did it warn, and how early? Real-data runs also
  mark well-known shocks such as the 2022 Ukraine war or the 2023 Indian rice export ban.
- **Data drift monitoring** on the Models page: which inputs have shifted, and which
  sources have stopped arriving.
- A public **track record**: every published forecast is archived unchanged and scored
  when the real price comes in, next to the back-test figures, so accuracy in use is
  visible and cannot be quietly revised.
- A **household food basket** on each country page: enter what a household buys in a
  month (for example a WFP minimum expenditure basket) and see what it costs now and
  in 1 and 3 months, with a range. FoodGuard never assumes the quantities for you.
- **Market-level detail** on each country page: how prices differ between markets (the
  spread each month and every market against the national median), with each market's
  likely price if it moves with the national forecast, clearly labelled as such.
- **People exposed** on the dashboard: how many people live in countries where a spike is
  forecast, and how many of them below the World Bank poverty line (latest WDI figures,
  with their years).
- **Anticipatory-action triggers**: thresholds agreed in advance ("3-month spike
  probability at or above 50% in 2 consecutive forecasts → release cash transfers"),
  each shown as met, watch or not met, judged only on forecasts that were actually
  published, with their history. Shared across the organisation and audited.
- **Text brief for low bandwidth**: each country's forecasts as a few lines of plain
  text in English, French, Spanish or Bengali, ready for SMS, WhatsApp or a radio script,
  with the 80% ranges, model version and data date kept in.
- **Feedback from the field**: under each forecast, users say whether it was useful, too
  high, too low, missing context or built on bad data. Analysts review the answers on
  the Feedback page before promoting a new model.
- **Alert rules** with an in-app inbox and optional email.
- **PDF country briefs** and **CSV export**, with sources, licences and data freshness.
- Every forecast shows its **model version, data freshness, interval and series
  coverage**, never a single bare number.

**Operations**
- **One command** (`docker compose up`) starts Postgres, Redis, the API, the Celery
  worker and scheduler, MLflow and the web app.
- **Demo Mode** works offline with synthetic data and no API keys.
- Monthly data refresh and quarterly retraining on a schedule; an admin **promotes** a
  candidate model after comparing its metrics.
- **Roles** (viewer, analyst, admin), an **audit log** of admin actions, light and dark
  themes, responsive down to phone width, and a WCAG 2.1 AA check in CI.

## Screenshots

Click any image to see it full size.

### Landing and sign-in

| Landing page | Sign in |
|---|---|
| ![Landing page with the project tagline and a summary of what the app does](docs/screenshots/landing.png) | ![Sign-in form](docs/screenshots/login.png) |

### Country analysis

| Forecast and interval | Why? SHAP drivers and narrative |
|---|---|
| ![Country page: price history, forecast median and 80% interval, spike-risk gauge](docs/screenshots/country.png) | ![SHAP driver panel and the plain-language explanation](docs/screenshots/country-why.png) |

| Drivers on one time axis | Seasonal context |
|---|---|
| ![Crude oil, exchange rate, rainfall anomaly and conflict events over three years](docs/screenshots/country-drivers.png) | ![Crop calendar for India showing Kharif and Rabi sowing and harvest months](docs/screenshots/country-seasonal.png) |

### Scenarios and comparison

| What-if scenario | Compare countries |
|---|---|
| ![What-if result after a fuel and rainfall shock](docs/screenshots/whatif.png) | ![Rice price index for Bangladesh, Ethiopia and India on one chart](docs/screenshots/compare.png) |

### Models and data

| Model comparison | Calibration, lead time and global SHAP |
|---|---|
| ![Back-test metrics of each model against the baselines](docs/screenshots/models.png) | ![Calibration curve, warning lead time, error over time and global SHAP importance](docs/screenshots/models-calibration.png) |

| Crisis replay: would FoodGuard have warned? | Replaying one episode |
|---|---|
| ![Crisis replay headline: spike episodes, share warned in advance and lead time](docs/screenshots/replay.png) | ![Price above and spike probability below for one episode, with the warning threshold and the episode months shaded](docs/screenshots/replay-episode.png) |

| Data freshness and coverage | Alerts |
|---|---|
| ![Data sources, latest ingestion runs and the coverage heat map](docs/screenshots/data.png) | ![Alert inbox and the form for a new alert rule](docs/screenshots/alerts.png) |

### Administration and reports

| Admin: jobs, users and audit log | PDF country brief |
|---|---|
| ![Admin page with the Run ingest and Retrain models buttons and the user list](docs/screenshots/admin.png) | ![First page of a PDF country brief for rice in Bangladesh](docs/screenshots/pdf-brief.png) |

| About: method and attribution | |
|---|---|
| ![About page describing the data, labels, features, models, evaluation and explanations](docs/screenshots/about.png) | |

### Dark mode and phone

| Dashboard, dark | Country page, dark | Phone (390 px) |
|---|---|---|
| ![Dashboard in dark mode](docs/screenshots/dashboard-dark.png) | ![Country page in dark mode](docs/screenshots/country-dark.png) | ![Country page at phone width](docs/screenshots/mobile-country.png) |

## Architecture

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
        EVAL["evaluation/<br/>rolling-origin backtest"]
        EXP["explain/<br/>SHAP + narratives"]
        REG["registry<br/>artefacts/"]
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
    REG -- publish forecasts,<br/>explanations --> DB

    BEAT -- schedule --> REDIS
    REDIS -- tasks --> WORKER
    WORKER -- runs pipeline --> ING
    API <--> DB
    API <-- cache, rate limits,<br/>job queue --> REDIS
    WEB -- HTTPS + httpOnly cookies --> API
```

| Service | Role |
|---|---|
| `db` | PostgreSQL 16: reference data, the monthly panel, forecasts, explanations, users, alerts, audit log |
| `redis` | Redis 7: response cache, rate-limit counters, Celery broker |
| `init` | one-shot: migrations, seed, and (Demo Mode) the first build, train and publish |
| `api` | FastAPI on :8000, under `/api/v1` |
| `worker`, `beat` | Celery: ingestion, retraining, back-tests and alert checks, on a schedule or on demand |
| `mlflow` | MLflow UI on :5000 for training and back-test runs |
| `web` | Next.js 15 on :3000 |

More detail, including the jobs and their schedule: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## How it works

1. **Ingest.** Connectors fetch prices (WFP via HDX, FAO GIEWS FPMA), world commodity
   prices (World Bank Pink Sheet), the FAO Food Price Index, production and trade
   (FAOSTAT), exchange rates (implied from WFP prices, cross-checked with World Bank
   WDI), weather (ERA5 or Open-Meteo) and conflict events (ACLED). Raw files are cached with their retrieval
   date, and every run is logged.
2. **Harmonise.** Everything becomes one monthly panel per country × commodity. Gaps
   stay gaps: nothing is invented. A coverage rule decides which series are modelled.
3. **Label.** Spikes follow WFP's **ALPS** indicator: the price's distance above its
   seasonal trend, in standard deviations.

   | ALPS band | Indicator |
   |---|---|
   | Normal | < 0.25 |
   | Stress | 0.25 – 1 |
   | Alert | 1 – 2 |
   | Crisis | ≥ 2 |

   A *spike event* is Alert or worse within the next 3 months.
4. **Features.** Lags and rolling statistics of prices, world prices, fuel, exchange
   rates, rainfall and temperature anomalies, conflict counts and seasonality. Every
   feature uses **only information available at the forecast month**, and leakage
   tests enforce it ([`docs/FEATURES.md`](docs/FEATURES.md) lists each one and its lag).
5. **Model.**
   - Point forecasts: seasonal naive, Elastic Net and Random Forest baselines; XGBoost
     and LightGBM (global and per commodity). LightGBM is published by default.
   - Intervals: LightGBM quantile models with a conformal correction for 80% coverage.
   - Spike risk: a calibrated classifier (isotonic or Platt).
   - Anomalies: an isolation-forest detector.
6. **Evaluate.** A rolling-origin back-test with a final hold-out that is never used
   for tuning, reporting MAE, RMSE, MAPE and MASE against the seasonal-naive baseline,
   ROC-AUC, PR-AUC, Brier score, calibration and warning lead time.
7. **Explain and publish.** SHAP values are grouped into driver families and turned
   into a short narrative. Forecasts, intervals, risks and explanations are written to
   Postgres with the model version, and the API serves them.

**Demo Mode back-test** (synthetic data, from
[`docs/EVALUATION_DEMO.md`](docs/EVALUATION_DEMO.md); this shows that the machinery
works, not how accurate it is on real prices; the real-data back-test is
[`docs/EVALUATION.md`](docs/EVALUATION.md): hold-out MASE 0.61 at 1 month and 0.65 at
3 months, against 0.88 and 0.95 for the seasonal-naive baseline):

| Back-test error over time | Spike-probability reliability |
|---|---|
| ![3-month forecast error at each back-test fold: seasonal naive, Elastic Net, XGBoost and LightGBM](docs/img/evaluation_demo_error_over_time.png) | ![Spike-probability reliability before and after calibration, on all out-of-sample months](docs/img/evaluation_demo_reliability.png) |

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS 4, Radix primitives in the shadcn/ui style, TanStack Query, Zod, ECharts, MapLibre GL |
| Backend | FastAPI, Pydantic 2, SQLAlchemy 2 (async) with asyncpg, Alembic, Celery with Redis, argon2, slowapi, reportlab |
| ML | pandas, scikit-learn, LightGBM, XGBoost, SHAP, Optuna, MLflow; xarray and cdsapi for ERA5 |
| Data | PostgreSQL 16, Redis 7 |
| Quality | pytest (with coverage), Vitest, Playwright with axe, ruff, black, mypy, ESLint, Prettier, pre-commit |
| Delivery | Docker Compose, GitHub Actions; Vercel plus Railway or Render for hosting |

## Quick start: Demo Mode in under 5 minutes

You need Docker with the Compose plugin (Docker Desktop, or Docker Engine 24+). Nothing
else: no Python, no Node, no API keys, no internet access after the images are built.

1. Get the code and create your settings file:

   ```bash
   git clone https://github.com/Eahiya/foodguard-ai.git
   ```

   ```bash
   cd foodguard-ai
   ```

   ```bash
   cp .env.example .env
   ```

   On Windows, use `copy .env.example .env` in Command Prompt (or `Copy-Item` in
   PowerShell), and install [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/)
   with the WSL 2 backend first. `make` is optional: every `make` target is a short
   command in the [`Makefile`](Makefile) that you can run directly.

   The defaults work as they are. Before anyone else can reach the app, change
   `JWT_SECRET` and the three passwords in `.env`.

2. Start everything:

   ```bash
   docker compose up --build
   ```

   The first build downloads the images and dependencies (a few minutes, depending on
   your connection). Then a one-shot `init` service applies the database migrations,
   seeds countries, commodities and three users, builds the synthetic panel, trains the
   models and publishes forecasts. That takes about a minute; later starts skip it.

3. Open http://localhost:3000 and sign in:

   | Account | Password (from `.env`) | Can |
   |---|---|---|
   | `admin@foodguard.local` (`ADMIN_EMAIL`) | `ADMIN_PASSWORD` | everything below, plus users, model promotion, pipeline jobs, audit log |
   | `analyst@foodguard.local` | `ANALYST_PASSWORD` | what-if scenarios, alert rules, CSV export |
   | `viewer@foodguard.local` | `VIEWER_PASSWORD` | read every page, download PDF briefs |

Other addresses:

| URL | What |
|---|---|
| http://localhost:8000/api/v1/health | API health (also reports the database and Redis) |
| http://localhost:8000/api/v1/docs | Interactive API docs |
| http://localhost:5000 | MLflow: training and back-test runs |

The Models page fills in a few minutes after the first start. The worker runs the
rolling-origin back-test in the background, and the page shows its progress.

`make up`, `make logs` and `make down` do the same as the compose commands. Run
`make help` for every target. `docker compose down -v` also deletes the database volume,
so the next start rebuilds the demo from scratch.

## Using real data

Demo Mode is on by default (`DEMO_MODE=true`). To use real data, you need two free
accounts and a machine with internet access to the sources listed in
[`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md). That file gives each source's licence,
publication lag and the exact columns used. The other sources (WFP VAM / HDX prices, FAO
GIEWS FPMA, the FAO Food Price Index, World Bank WDI and Pink Sheet, FAOSTAT) need
no account.

### 1. Copernicus Climate Data Store: ERA5 rainfall and temperature

1. Create an account at https://cds.climate.copernicus.eu and sign in.
2. Open the dataset page **"ERA5 monthly averaged data on single levels from 1940 to
   present"**. On its *Download* tab, scroll to **Terms of use** and accept the
   licence (*Licence to use Copernicus Products*). Requests fail with a 403 until you
   accept it, and you have to accept it once per dataset.
3. Copy your **Personal Access Token** from your profile page
   (https://cds.climate.copernicus.eu/profile).
4. In `.env`:

   ```
   CDSAPI_URL=https://cds.climate.copernicus.eu/api
   CDSAPI_KEY=<your personal access token>
   ```

### 2. ACLED: conflict events

1. Register a **myACLED** account at https://acleddata.com, accept ACLED's terms of
   use and confirm your email.
2. In `.env`, put the email and password you registered with:

   ```
   ACLED_EMAIL=<your myACLED email>
   ACLED_PASSWORD=<your myACLED password>
   ```

The connector exchanges them for a short-lived OAuth token; the password is not stored
anywhere else. Without them, it falls back to ACLED's monthly aggregates on HDX. If both
fail, the models are built without conflict features, and the build notes say why.

### 3. Run the pipeline

The pipeline runs on your machine against the database in Docker, so it needs the
Python environment from [Local development](#local-development): run `make install`
once. It includes the ERA5 packages; the Docker image has them too, for the worker's
monthly refresh.

1. In `.env`, set `DEMO_MODE=false`. Optionally also set:
   - `FOODGUARD_COUNTRIES`: an ISO3 list, to choose countries yourself. Leave it empty to
     use the countries `docs/coverage.csv` rates as having enough data.
   - `FAO_FFPI_URL`: only if FAO has moved the Food Price Index file. Leave it empty to
     use the built-in address.
2. Check that every source answers in the format the connectors expect:

   ```bash
   make probe
   ```

3. Ingest, harmonise, build features, train, back-test and publish:

   ```bash
   make pipeline
   ```

   This writes `docs/coverage.csv` and `docs/EVALUATION.md` (advanced models against
   the baselines, with honest notes where they lose). It also writes forecasts and their
   SHAP explanations to the database.
4. Restart the stack (`make down`, then `make up`). The Data page shows each source's
   freshness and coverage.

After that, the worker refreshes the data and forecasts every month (on day 5) and
trains a new candidate model every quarter. An admin promotes a candidate on the Models
page after comparing its metrics with the active model's. Admins can also start both
jobs from the Admin page (**Run ingest**, **Retrain models**).

Raw downloads are cached under `ml/data/raw/` with their retrieval date, and every run is
logged to MLflow.

Every table is checked before it is saved (`ml/foodguard_ml/validation.py`, using
[pandera](https://pandera.readthedocs.io)): each source's parsed download, and the four
harmonised tables. The checks reject values that cannot be right, such as a negative price,
a country code that is not three capital letters, a month in the future or two rows for one
country and month. A table that fails is not saved, and the run stops with a list of every
broken rule and a few offending values.

## Local development

You need Python 3.11, Node 22 and Docker (only for Postgres and Redis).

```bash
make install
```

```bash
make init
```

```bash
make dev
```

`make install` creates `.venv` with the backend and ML packages, and installs the
frontend dependencies. `make init` starts Postgres and Redis, applies the migrations,
seeds the database and loads Demo Mode data, once. `make dev` runs the API with
auto-reload on :8000 and the Next.js dev server on :3000.

After you change the API, run `make openapi`. It regenerates the frontend's typed client,
and a backend test fails if you forget.

## Models and evaluation

```bash
make train
```

```bash
make evaluate
```

```bash
make publish
```

- **`make train`** fits the forecasting bundle and saves it under `ml/artefacts/`. The
  bundle has LightGBM point and quantile models with conformal intervals, the calibrated
  spike classifier and the anomaly detector.
- **`make evaluate`** runs the rolling-origin back-test and writes the report. In Demo
  Mode that is [`docs/EVALUATION_DEMO.md`](docs/EVALUATION_DEMO.md); its data are
  synthetic, so its numbers say nothing about real accuracy. With real data it is
  `docs/EVALUATION.md`.
- **`make publish`** writes forecasts and their explanations to the database.

`make demo` and `make pipeline` run all of these steps in one go. Features are documented
in [`docs/FEATURES.md`](docs/FEATURES.md), and the intended use and limits in
[`docs/MODEL_CARD.md`](docs/MODEL_CARD.md).

## API

All endpoints are under `/api/v1`. [`docs/API.md`](docs/API.md) explains
authentication, CSRF, roles, errors and every endpoint. The interactive docs at
http://localhost:8000/api/v1/docs give the exact schemas.

## Checks and tests

```bash
make lint
```

```bash
make typecheck
```

```bash
make test
```

```bash
make e2e
```

- **`make lint`** runs ruff and black (Python), and ESLint and Prettier (frontend).
- **`make typecheck`** runs mypy and `tsc`.
- **`make test`** runs the backend tests (with Postgres, 80% coverage floor on
  services), the ML tests (including the leakage tests) and the frontend component tests.
- **`make e2e`** runs the Playwright journey and the WCAG 2.1 AA scan (axe) against a
  running stack, by default http://localhost:3000. Start the stack first with
  `make up`; set `E2E_BASE_URL` to test another address.

CI runs all of these on every push, plus Docker image builds and the e2e suite against
`docker compose` in Demo Mode. `make format` fixes formatting, and `make hooks` installs
the pre-commit hooks.

## Configuration

All settings come from `.env` (copy `.env.example`, which documents every variable).
The ones you are most likely to change:

| Variable | Default | What it does |
|---|---|---|
| `DEMO_MODE` | `true` | `true`: synthetic data, offline. `false`: real data from the sources |
| `ENVIRONMENT` | `development` | `production` turns on Secure cookies and HSTS, and refuses placeholder passwords |
| `JWT_SECRET` | placeholder | secret that signs session tokens: **change it** |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ANALYST_PASSWORD`, `VIEWER_PASSWORD` | `change-me-…` | the three seeded accounts: **change the passwords** |
| `SLOW_REQUEST_MS` | `1000` | Requests slower than this are logged as warnings |
| `SEED_RESET_PASSWORDS` | `false` | `true`: set those three accounts' passwords back to these values on every start (public demo sites) |
| `FRONTEND_ORIGIN` | `http://localhost:3000` | the only browser origin CORS allows |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | where the browser reaches the API (fixed at build time) |
| `ACCESS_TOKEN_MINUTES`, `REFRESH_TOKEN_DAYS` | `15`, `7` | session token lifetimes |
| `ALLOW_REGISTRATION` | `true` | lets visitors create viewer accounts |
| `ALLOW_GUEST` | `true` | lets visitors read the dashboard without an account, as a read-only guest (no feedback, alerts or admin) |
| `RATE_LIMIT_AUTH`, `RATE_LIMIT_WHATIF` | `10/minute`, `20/minute` | request limits per client |
| `FOODGUARD_COUNTRIES` | empty | ISO3 list for real data; empty uses the default candidates that pass the coverage rule |
| `FOODGUARD_PRICE_CURRENCY` | `local` | model prices in local currency or `usd` |
| `FOODGUARD_POINT_MODEL` | `lightgbm` | which model's forecast is published as the median |
| `FOODGUARD_TUNE_TRIALS` | `20` | Optuna trials for LightGBM tuning (0 uses the defaults) |
| `CDSAPI_KEY` | empty | Copernicus token for ERA5; empty falls back to Open-Meteo |
| `ACLED_EMAIL`, `ACLED_PASSWORD` | empty | myACLED account; empty falls back to ACLED's HDX aggregates |
| `SMTP_ENABLED` and `SMTP_*` | `false` | email delivery for alert rules |

## Make targets

Run `make help` for the full list.

| Target | What it does |
|---|---|
| `make up` / `make down` / `make logs` | start, stop and follow the Docker stack |
| `make install` | create `.venv` (backend + ML) and install the frontend dependencies |
| `make init` | Postgres and Redis in Docker, then migrations, seed and Demo Mode data |
| `make dev` | API with reload on :8000 and the Next.js dev server on :3000 |
| `make demo` | Demo Mode: synthetic panel → features → train → publish |
| `make probe` | show what each live source returns now |
| `make pipeline` | real data: ingest → build → train → evaluate → publish |
| `make train` / `make evaluate` / `make publish` | the pipeline steps one at a time |
| `make notebooks` | run the notebooks end to end and save their outputs |
| `make docs` | regenerate `docs/FEATURES.md` |
| `make openapi` | regenerate the frontend's typed API client |
| `make lint` / `make typecheck` / `make format` | code quality |
| `make test` / `make e2e` | unit tests / browser end-to-end tests |
| `make migrate` / `make seed` | database migrations / seed data |
| `make hooks` | install the pre-commit hooks |
| `make clean` | remove caches and build output (not data or the database volume) |

## Deployment

The recommended layout puts the **frontend on Vercel** and the **API, worker, Postgres
and Redis on Railway or Render**. The backend runs as **one service** in the `all` role:
the API, the Celery worker and its scheduler share one container, because the API reads
the model files the worker trains, and these platforms attach a disk to one service only.
Postgres and Redis are the platform's managed services.

### Before you start: one domain for both halves

Sign-in uses `SameSite=Lax` cookies. Browsers send those cookies only when the web app
and the API are on the **same site**, meaning the same registrable domain. Two
platform addresses, such as `*.vercel.app` and `*.up.railway.app`, are different sites,
so sign-in would not work between them. Use a domain you control, with two subdomains:

| Subdomain | Points to |
|---|---|
| `app.example.org` | Vercel (the frontend) |
| `api.example.org` | Railway or Render (the backend) |

Replace `example.org` with your domain in all the steps below.

### Backend variables (both platforms)

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` (turns on Secure cookies and HSTS) |
| `DATABASE_URL` | the platform's Postgres URL. `postgres://` and `postgresql://` URLs are accepted as given. |
| `REDIS_URL` | the platform's Redis URL |
| `JWT_SECRET` | a long random string, for example from `openssl rand -hex 32` |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ANALYST_PASSWORD`, `VIEWER_PASSWORD` | the seeded accounts. Use strong passwords: in production the seed refuses the `change-me` placeholders, and the service will not start with them. |
| `FRONTEND_ORIGIN` | `https://app.example.org` (the only origin CORS allows) |
| `COOKIE_DOMAIN` | `.example.org`, so the web app can read the CSRF cookie |
| `FOODGUARD_STATE_DIR` | `/var/lib/foodguard` (the disk's mount path) |
| `MLFLOW_TRACKING_URI` | `file:/srv/ml/mlruns` |
| `FORWARDED_ALLOW_IPS` | `*`, so rate limits see each user's address, not the platform's proxy |
| `DEMO_MODE` | `true` for a demo; `false` plus the CDS and ACLED variables for real data |
| `ALLOW_REGISTRATION` | `false` unless anyone may create a viewer account |
| `ALLOW_GUEST` | `true` to let anyone read the dashboard without signing in; `false` to require an account |
| `SMTP_*` | optional: alert emails (see `.env.example`) |

`.env.example` documents every other variable.

### All on Vercel

`vercel.json` deploys the whole app as one Vercel project with two
[Services](https://vercel.com/docs/services) (Beta): the Next.js **frontend**, and the
**backend** as a container built from `backend/Dockerfile.vercel`. Requests to `/api/*` go
to the backend, everything else to the frontend, so the browser talks to one origin.

1. Import the repository as a Vercel project (leave Root Directory empty).
2. In the project's **Storage** tab, add a **Neon** Postgres database. It sets
   `DATABASE_URL` and `DATABASE_URL_UNPOOLED`; the backend uses the unpooled one.
3. Add these environment variables: `ENVIRONMENT=production`, `DEMO_MODE=false` (real
   data; `true` for the synthetic demo),
   `NEXT_PUBLIC_API_URL=/`, `CACHE_BACKEND=memory`, `RATE_LIMIT_STORAGE=memory://`, a long
   random `JWT_SECRET`, and `ADMIN_PASSWORD`, `ANALYST_PASSWORD`, `VIEWER_PASSWORD`
   (add `SEED_RESET_PASSWORDS=true` to change them later on an existing database).
4. Deploy. The backend image starts from `ghcr.io/<owner>/<repo>-model`, which the
   **Model image** GitHub Action (`.github/workflows/model-image.yml`) builds from
   `backend/Dockerfile.model` whenever `ml/` changes: dependencies, a fresh download of
   the real data (raw files are not kept in the image), the model and its back-test
   (build argument `MODE=demo` builds the synthetic demo instead). If WFP cannot be reached the build fails and the previous image
   stays; any other source may fail without stopping it. Make that package public once (GitHub → Packages → package settings →
   Change visibility) so Vercel can pull it; in a fork, also change `MODEL_IMAGE` in
   `backend/Dockerfile.vercel`. A deploy then takes a few minutes instead of retraining
   (about 25 minutes). The Action also runs on the 8th of every month to fetch the new
   month's data and retrain. To redeploy automatically when a new model is published,
   create a deploy hook for `main` (Vercel → Project → Settings → Git → Deploy Hooks)
   and add its URL as the `VERCEL_DEPLOY_HOOK` repository secret (GitHub → Settings →
   Secrets and variables → Actions).
   On start the backend migrates the database and loads the build that matches
   the image (`python -m app.db.bootstrap`). It reloads only when the database is
   empty, `DEMO_MODE` changed, or the image holds a newer model; it also copies the
   image's download log into the database so the Data page shows when each source was
   last fetched. `DEMO_MODE` must match the image's mode.

Limits of this setup: there is no Redis and no Celery worker, so the cache is per
instance and the Admin page's refresh and retrain jobs do not run. For real data and the
monthly jobs, use the Railway or Render layout below.

### Frontend on Vercel

1. In Vercel, choose **Add New… → Project** and import the GitHub repository.
2. Set **Root Directory** to `frontend`. Vercel detects Next.js; keep the default build
   and install commands.
3. Under **Environment Variables**, add `NEXT_PUBLIC_API_URL` = `https://api.example.org`
   (for Production and Preview). It is read at build time: it is built into the app's
   API client and its Content-Security-Policy.
4. Deploy. Then, under **Settings → Domains**, add `app.example.org` and create the DNS
   record Vercel shows.

If you change `NEXT_PUBLIC_API_URL` later, redeploy: the value is fixed at build time.

### Backend on Railway

1. Choose **New Project → Deploy from GitHub repo** and pick the repository. Railway
   creates a service from it; rename it `backend`.
2. In the same project, choose **+ Create → Database → PostgreSQL**, and then
   **+ Create → Database → Redis**.
3. In the `backend` service:
   1. **Variables:** add `RAILWAY_DOCKERFILE_PATH` = `backend/Dockerfile`, then
      `DATABASE_URL` = `${{Postgres.DATABASE_URL}}` and `REDIS_URL` =
      `${{Redis.REDIS_URL}}`, then the rest of the table above.
   2. **Settings → Deploy → Custom Start Command:**
      `/usr/local/bin/entrypoint.sh all`
   3. **Settings → Deploy → Healthcheck Path:** `/api/v1/health`
   4. **Volume:** right-click the service on the project canvas, choose **Attach
      volume**, and set the mount path to `/var/lib/foodguard`.
   5. **Settings → Networking:** add the custom domain `api.example.org`, and create the
      DNS record Railway shows. Railway sets `PORT`, and the API listens on it.
4. Deploy. The first start runs the migrations, the seed and (in Demo Mode) the demo
   pipeline before the API answers. The deploy logs show lines starting with `init:`.

### Backend on Render

1. Choose **New → Postgres**. Pick a region and a plan, and create it. Copy its
   **Internal Database URL**.
2. Choose **New → Key Value** (Render's Redis-compatible store), in the same region.
   Copy its **Internal Key Value URL**.
3. Choose **New → Web Service**, connect the GitHub repository, and set:
   - **Language:** Docker
   - **Dockerfile Path:** `./backend/Dockerfile`, with **Docker Build Context
     Directory** `.` (the repository root, because the image also installs `ml/`)
   - **Docker Command:** `/usr/local/bin/entrypoint.sh all`
   - **Region:** the same as the database
   - **Instance type:** a paid instance, because disks need one. Choose one with at
     least 2 GB of memory, since training and the back-test run in this container.
   - **Environment Variables:** `DATABASE_URL` and `REDIS_URL` set to the two internal
     URLs, then the rest of the table above
   - **Advanced → Health Check Path:** `/api/v1/health`
   - **Advanced → Add Disk:** mount path `/var/lib/foodguard`, 5 GB or more
4. Create the service. Render sets `PORT`, and the API listens on it.
5. Under **Settings → Custom Domains**, add `api.example.org`, and create the DNS
   record Render shows.

### After deploying

- Open `https://api.example.org/api/v1/health`. It should report the database and Redis
  as `ok`.
- Open `https://app.example.org`, sign in as the admin and check that the dashboard
  loads.
- For real data, set `DEMO_MODE=false` and the CDS and ACLED variables on the backend,
  then press **Run ingest** and then **Retrain models** on the Admin page. Promote the new model on the
  Models page once you have compared its metrics.
- Watch it from the Admin page's **System status** panel: database, active model, newest
  data month, last ingestion run, and this server instance's request count, server-error
  rate, median and 95th-percentile response time per route, and its last 20 server
  errors with their request IDs. The figures are kept in memory per instance and reset
  on restart. For history, search the logs: the API writes one JSON line per request
  (`method`, `route`, `status`, `duration_ms`, `request_id`). Requests slower than
  `SLOW_REQUEST_MS` (default 1000) are logged as warnings, and an unhandled error is
  logged with its traceback and request ID. Every response carries that ID in the
  `X-Request-ID` header, so a user can quote it when reporting a problem.
- The `all` role suits a small deployment. If the background worker stops, the API
  keeps serving, but jobs stay pending until you restart the service. For a larger
  deployment, run the same image three times with the roles `api`, `worker` and `beat`,
  as `docker-compose.yml` does, on a host where they can share `ml/artefacts`.

## Troubleshooting

**`docker build` fails with "self-signed certificate in certificate chain", or `npm ci`
stops with "Exit handler never called".** Your network re-signs TLS traffic (common on
campus or corporate networks). Point the build at your network's full CA bundle:

```bash
EXTRA_CA_FILE=/path/to/ca-bundle.pem docker compose -f docker-compose.yml -f docker/compose.extra-ca.yml up --build
```

**The dashboard is empty after `docker compose up`.** Check the init logs with
`docker compose logs init`. It must end without an error before the API starts.

**The Models page has no metrics.** The back-test takes a few minutes after the first
start; the page shows its progress. Run `make evaluate` to run it in the foreground.

**The pipeline stops with `DataValidationError`.** A source sent data that breaks its
contract, usually because it changed its format. The message names the table, the
column, the rule and example values. Check the source's raw file under `ml/data/raw/`; if
the values are genuine, widen the rule in `ml/foodguard_ml/validation.py`.

**Port 3000, 5432, 6379 or 8000 is already in use.** Stop the program using it, or
change the left-hand side of that service's port mapping in `docker-compose.yml`.

## Security

- **Passwords** are hashed with **argon2**.
- **Sessions** use a short-lived access token (15 minutes by default) and a refresh
  token (7 days) that **rotates on every use**. If a refresh token that was already used
  is presented again, every session of that user is revoked.
- **Cookies** are `httpOnly`, `SameSite=Lax`, and `Secure` in production. The refresh
  cookie is scoped to `/api/v1/auth`.
- **CSRF**: every state-changing request must send the `X-CSRF-Token` header matching
  the `fg_csrf` cookie (double-submit).
- **Roles** (viewer < analyst < admin) are checked on the server for every endpoint, and
  every admin action is written to the **audit log**.
- **Rate limits** on sign-in and what-if requests, with counters in Redis.
- **Input validation** with Pydantic on the API and Zod in the web app; SQL goes through
  SQLAlchemy with bound parameters only.
- **Security headers** on the web app: a Content-Security-Policy, and HSTS in
  production. CORS allows only `FRONTEND_ORIGIN`.
- **Secrets live only in `.env`**, which git ignores; `.env.example` documents every
  variable. A pre-commit hook blocks committed private keys.
- **Personal data**: only user accounts (email, role, password hash, last sign-in).

Found a vulnerability? Please contact the maintainers privately rather than opening a
public issue.

## Responsible use

- **Decision support, not decisions.** Forecasts are uncertain. The interval matters as
  much as the median, and the spike probability is a probability, not a verdict.
- **No invented data.** Missing months stay missing; series with too little data are not
  modelled; the app shows each series' coverage (good, fair or thin) next to its forecast.
- **Explanations describe the model, not the world.** SHAP shows what pushed the model's
  forecast, not proven causes, and the narratives say so.
- **Coverage is uneven.** Countries and markets with sparse reporting get wider
  intervals and weaker forecasts; see "Fairness and coverage" in the
  [model card](docs/MODEL_CARD.md).
- **Local knowledge as context.** Crop calendars and traditional-knowledge notes are
  shown as seasonal context, with credit to their source. The only seasonal-calendar
  input to the models is a lean-season month flag, from a table flagged as approximate
  until it is refined with local sources.
- **Demo Mode is labelled everywhere**: an amber banner in the app and a red notice in
  every PDF brief.

## Project structure

```
foodguard-ai/
├── backend/            FastAPI app, Celery workers, Alembic migrations, PDF briefs
│   ├── app/api/v1/     HTTP endpoints
│   ├── app/services/   business logic (forecasts, what-if, alerts, reports, auth)
│   ├── app/workers/    Celery app, scheduled and on-demand jobs
│   └── tests/          pytest suite (needs Postgres; 80% coverage floor on services)
├── ml/foodguard_ml/    shared Python package
│   ├── ingest/         one connector per source, each with a --probe mode
│   ├── harmonise/      the monthly country × commodity panel and coverage rule
│   ├── labels/         ALPS indicator and spike labels
│   ├── features/       leakage-safe feature builder and registry
│   ├── models/         baselines, GBMs, quantiles + conformal, classifier, anomaly, registry
│   ├── evaluation/     rolling-origin back-test and the evaluation report
│   ├── explain/        SHAP grouping and narratives
│   ├── demo.py         Demo Mode synthetic panel
│   └── pipeline.py     the CLI behind make demo / pipeline / train / evaluate / publish
├── frontend/           Next.js 15 app
│   ├── app/            pages (dashboard, country, compare, what-if, models, alerts, data, admin, about)
│   ├── components/     UI and chart components
│   ├── tests/          Vitest component tests
│   └── e2e/            Playwright journey and accessibility scan
├── notebooks/          EDA, feature analysis and model comparison (Colab-compatible)
├── docker/             container entrypoint and build helpers
├── docs/               plan, architecture, data sources, features, model card, evaluation, API
├── docker-compose.yml  the whole stack
├── Makefile            every common task (make help)
└── .env.example        every setting, documented
```

## Documentation

| Document | What it covers |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | services, data flow, jobs |
| [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) | every source, its licence, lag and columns |
| [`docs/FEATURES.md`](docs/FEATURES.md) | every model feature and its lag (generated) |
| [`docs/MODEL_CARD.md`](docs/MODEL_CARD.md) | intended use, limitations, fairness |
| [`docs/EVALUATION_DEMO.md`](docs/EVALUATION_DEMO.md) | back-test on synthetic data (real data: [`docs/EVALUATION.md`](docs/EVALUATION.md)) |
| [`docs/USER_RESEARCH.md`](docs/USER_RESEARCH.md) | interview guide for analysts, programme managers, officials and field staff |
| [`docs/API.md`](docs/API.md) | endpoints, auth, CSRF, roles, errors |
| [`docs/PLAN.md`](docs/PLAN.md) | build plan, decisions, checklists, open items |
| [`PROMPT.md`](PROMPT.md) | the full specification the project was built from |

## Project status and roadmap

All six build phases are done, and CI runs every check on each push. What is still open:

- [x] **First real-data run.** 57 series in 20 countries;
  [`docs/EVALUATION.md`](docs/EVALUATION.md) has the real back-test.
- [ ] **Check the ALPS thresholds** against the WFP guidance note.
- [ ] **Final logo** to replace the placeholder shield.
- [ ] **Refine the lean-season and crop calendars** per country with local sources.

The reasons, and the places where the build deliberately differs from the
specification, are in [`docs/PLAN.md`](docs/PLAN.md#6-open-items).

## Contributing

Contributions are welcome. To propose a change:

1. Fork the repository and create a branch.
2. Set up with `make install` and `make hooks` (installs the pre-commit hooks).
3. Make the change, with tests. Never commit `.env` or any key.
4. Run `make lint`, `make typecheck` and `make test` (and `make e2e` for UI changes).
   After an API change, run `make openapi`.
5. Commit with a [Conventional Commits](https://www.conventionalcommits.org) message
   (`feat:`, `fix:`, `docs:`, …) and open a pull request.

Two rules matter more than any other here: **no data leakage** (a feature may use only
what was known at the forecast month; the leakage tests must pass) and **no invented
data** (a missing value stays missing).

## Team

Team 12, B.E. Computer Science and Engineering (Artificial Intelligence and Machine
Learning), **Sri Krishna College of Technology**, Coimbatore.

| Member | Contribution |
|---|---|
| **Eahiya A** | Data ingestion, preprocessing, dashboard design |
| **Dharanish K** | Feature engineering, model development, integration |
| **Shriram S** | Evaluation, SHAP explainability, performance analysis, testing |

## Data sources and acknowledgements

FoodGuard AI stands on open data. With real data, attribution is shown on the app's
About page and in every PDF brief.

| Source | Used for | Licence |
|---|---|---|
| [WFP Global Food Prices](https://data.humdata.org/dataset/global-wfp-food-prices) (via HDX) | local market prices | CC BY-IGO 3.0 |
| [World Bank Commodity Price Data (Pink Sheet)](https://www.worldbank.org/en/research/commodity-markets) | world commodity and fuel prices | CC BY 4.0 |
| [FAOSTAT](https://www.fao.org/faostat) and the [FAO Food Price Index](https://www.fao.org/worldfoodsituation/foodpricesindex) | production, trade, global food prices | CC BY 4.0 |
| [FAO GIEWS FPMA](https://fpma.fao.org) | additional price series (manual import) | see [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) |
| [World Bank WDI](https://data.worldbank.org) | official exchange rates (cross-check) | CC BY 4.0 |
| [Copernicus ERA5](https://cds.climate.copernicus.eu) | rainfall and temperature | Licence to use Copernicus Products |
| [Open-Meteo](https://open-meteo.com) | weather fallback | CC BY 4.0 |
| [ACLED](https://acleddata.com) | conflict events | ACLED terms of use |

The spike definition follows WFP's Alert for Price Spikes (ALPS). Contains modified
Copernicus Climate Change Service information. Neither the data providers nor the
institutions above endorse this project.

## Licence

The code is released under the [MIT License](LICENSE), © 2026 FoodGuard AI Team 12
(see [Team](#team)). You may use, copy, modify and distribute it, including commercially,
provided the copyright and licence notice are kept.

The MIT License covers the code only. The data keep their own licences, listed in
[Data sources and acknowledgements](#data-sources-and-acknowledgements) and in
[`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md): for example, WFP prices are CC BY-IGO
3.0 and ACLED data fall under ACLED's terms of use, which a code licence cannot change.
