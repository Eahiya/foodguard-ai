# FoodGuard AI

**Predicting food price risks before they become crises.**

FoodGuard AI forecasts staple food prices (rice, wheat, maize, vegetable oil) 1 and 3
months ahead, estimates a calibrated short-term **price-spike risk**, explains every
forecast with SHAP, and presents it in a dashboard for policy and humanitarian review.

> A research prototype by Team 12, B.E. CSE (AI & ML), Sri Krishna College of
> Technology, Coimbatore. It **complements** FAO and WFP monitoring; it does not replace it.
> Read the [model card](docs/MODEL_CARD.md) before using a forecast.

**Status:** all six build phases are done. What is still open, and why, is listed in
[`docs/PLAN.md`](docs/PLAN.md#6-open-items); the full specification is [`PROMPT.md`](PROMPT.md).

![Dashboard: world risk map, top risers and the spike-risk ranking](docs/screenshots/dashboard.png)

| Country page | Why? (SHAP drivers) | What-if scenario |
|---|---|---|
| ![Country page with forecast fan chart](docs/screenshots/country.png) | ![SHAP driver panel and narrative](docs/screenshots/country-why.png) | ![What-if result after a fuel and rainfall shock](docs/screenshots/whatif.png) |

| Models | Dark mode | Phone |
|---|---|---|
| ![Model comparison against baselines](docs/screenshots/models.png) | ![Dashboard in dark mode](docs/screenshots/dashboard-dark.png) | ![Country page at 390 px wide](docs/screenshots/mobile-country.png) |

All screenshots show **Demo Mode**: the data are synthetic, so the numbers in them mean
nothing about any real country.

## Contents

- [Quick start: Demo Mode in under 5 minutes](#quick-start-demo-mode-in-under-5-minutes)
- [Using real data](#using-real-data)
- [Local development](#local-development)
- [Models and evaluation](#models-and-evaluation)
- [API](#api)
- [Checks and tests](#checks-and-tests)
- [Deployment](#deployment)
- [Troubleshooting](#troubleshooting)
- [Repository layout and docs](#repository-layout-and-docs)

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
GIEWS FPMA, the FAO Food Price Index, World Bank WDI and Pink Sheet, FAOSTAT, IMF) need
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
| `SMTP_*` | optional: alert emails (see `.env.example`) |

`.env.example` documents every other variable.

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

**Port 3000, 5432, 6379 or 8000 is already in use.** Stop the program using it, or
change the left-hand side of that service's port mapping in `docker-compose.yml`.

## Repository layout and docs

```
backend/    FastAPI API, Celery workers, Alembic migrations
ml/         foodguard_ml: ingestion, harmonisation, features, models, evaluation, SHAP
frontend/   Next.js 15 web app, Vitest component tests, Playwright e2e (frontend/e2e)
docker/     container entrypoint and build helpers
docs/       plan, architecture, data sources, features, model card, evaluation, API
notebooks/  EDA notebooks (Colab-compatible)
```

| Document | What it covers |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | services, data flow, jobs |
| [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md) | every source, its licence, lag and columns |
| [`docs/FEATURES.md`](docs/FEATURES.md) | every model feature and its lag (generated) |
| [`docs/MODEL_CARD.md`](docs/MODEL_CARD.md) | intended use, limitations, fairness |
| [`docs/EVALUATION_DEMO.md`](docs/EVALUATION_DEMO.md) | back-test on synthetic data (real data: `docs/EVALUATION.md`) |
| [`docs/API.md`](docs/API.md) | endpoints, auth, CSRF, roles, errors |
| [`docs/PLAN.md`](docs/PLAN.md) | build plan, decisions, checklists, open items |

Data attribution and licences are on the app's About page, and in every PDF brief.
