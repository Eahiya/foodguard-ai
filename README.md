# FoodGuard AI

**Predicting food price risks before they become crises.**

FoodGuard AI forecasts staple food prices (rice, wheat, maize, vegetable oil) 1 and 3
months ahead, estimates a calibrated short-term **price-spike risk**, explains every
forecast with SHAP, and presents it in a dashboard for policy and humanitarian review.

> A research prototype by Team 12, B.E. CSE (AI & ML), Sri Krishna College of
> Technology, Coimbatore. It **complements** FAO and WFP monitoring; it does not replace it.

**Status:** Phase 0 (scaffold) of 6. See [`docs/PLAN.md`](docs/PLAN.md) for progress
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

`DEMO_MODE=true` (the default) uses synthetic data, so no internet access or API keys
are needed. Real-data setup (ERA5 token, myACLED account) is documented from Phase 1.

## Local development without Docker for the app

You need Python 3.11, Node 22 and Docker (only for Postgres and Redis).

```bash
make install
```

```bash
make dev
```

`make dev` starts Postgres and Redis in Docker, the API with auto-reload on
:8000 and the Next.js dev server on :3000. Run `make help` for every target.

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
