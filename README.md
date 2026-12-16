# FoodGuard AI

**Predicting food price risks before they become crises.**

FoodGuard AI forecasts staple food prices (rice, wheat, maize, vegetable oil) 1 and 3
months ahead, estimates a calibrated short-term **price-spike risk**, explains every
forecast with SHAP, and presents it in a dashboard for policy and humanitarian review.

> A research prototype by Team 12, B.E. CSE (AI & ML), Sri Krishna College of
> Technology, Coimbatore. It **complements** FAO and WFP monitoring; it does not replace it.

**Status:** Phase 5 (frontend) of 6 done. See [`docs/PLAN.md`](docs/PLAN.md) for progress
and [`PROMPT.md`](PROMPT.md) for the full specification.

## Quick start (Docker)

You need Docker with the Compose plugin.

```bash
cp .env.example .env
```

```bash
docker compose up --build
```

Then open:

| URL | What |
|---|---|
| http://localhost:3000 | Web app |
| http://localhost:8000/api/v1/health | API health (also reports database and Redis) |
| http://localhost:8000/api/v1/docs | Interactive API docs |
| http://localhost:5000 | MLflow: training and back-test runs |

On first start, a one-shot `init` service applies the database migrations, seeds
countries, commodities and the three users from `.env`, loads Demo Mode data, trains
the models and publishes forecasts (about a minute; later starts skip this).
`DEMO_MODE=true` (the default) uses synthetic data, so no internet access or API keys
are needed. For real data (sources, licences, ERA5 token, myACLED account), see
[`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md).

## Local development without Docker for the app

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

`make init` applies migrations, seeds the database and loads Demo Mode data (once).
`make dev` starts Postgres and Redis in Docker, the API with auto-reload on
:8000 and the Next.js dev server on :3000. Run `make help` for every target.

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

`make train` fits the forecasting bundle (LightGBM point and quantile models, the
calibrated spike classifier and the anomaly detector) and saves it under
`ml/artefacts/`. `make evaluate` runs the rolling-origin back-test and writes the report:
[`docs/EVALUATION_DEMO.md`](docs/EVALUATION_DEMO.md) in Demo Mode (synthetic data, so its
numbers say nothing about real accuracy) or `docs/EVALUATION.md` with real data.
`make publish` writes forecasts and their explanations to the database. All runs are
logged to MLflow. Design choices are listed in [`docs/PLAN.md`](docs/PLAN.md).

## API

All endpoints are under `/api/v1`; the interactive docs at
http://localhost:8000/api/v1/docs list them with their schemas. Sign-in sets httpOnly
cookies; state-changing requests must send the `csrf_token` from the sign-in response in
an `X-CSRF-Token` header. Three roles: **viewer** (read everything, download PDF briefs),
**analyst** (what-if scenarios, alert rules, CSV export) and **admin** (users, model
promotion, pipeline jobs, audit log). The seeded accounts are `ADMIN_EMAIL`,
`analyst@foodguard.local` and `viewer@foodguard.local`, with the passwords from `.env`.

The worker refreshes data and forecasts every month (day 5) and trains a new model
version every quarter; an admin promotes it after comparing its metrics. Both can also
be started by an admin through `POST /api/v1/jobs/ingest` and `/jobs/retrain`.

## Checks

```bash
make lint
```

```bash
make typecheck
```

```bash
make test
```

Install the git hooks once with `make hooks`.

## Troubleshooting

**`docker build` fails with "self-signed certificate in certificate chain".** Your
network re-signs TLS traffic (common on campus or corporate networks). Point the build at
your network's full CA bundle:

```bash
EXTRA_CA_FILE=/path/to/ca-bundle.pem docker compose -f docker-compose.yml -f docker/compose.extra-ca.yml up --build
```

## Repository layout

```
backend/    FastAPI API, Celery workers, Alembic migrations
ml/         foodguard_ml: ingestion, harmonisation, features, models, evaluation, SHAP
frontend/   Next.js 15 web app
docs/       plan, architecture, data sources, model card, evaluation, API
notebooks/  EDA notebooks (Colab-compatible)
```
