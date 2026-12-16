# FoodGuard AI — Build Plan

Living document. Source of truth for the requirements: [`PROMPT.md`](../PROMPT.md).
Architecture details: [`ARCHITECTURE.md`](ARCHITECTURE.md).

## 1. Architecture in one paragraph

A **Python ML package** (`ml/foodguard_ml`) ingests WFP/HDX prices and driver data (World
Bank Pink Sheet, FAOSTAT, ERA5 or Open-Meteo, ACLED, FPMA), harmonises them into a
monthly **country × commodity × month panel**, builds **leakage-safe features** with
explicit publication lags, trains pooled regressors, a calibrated spike classifier and an
anomaly detector, evaluates them with a **rolling-origin backtest**, explains every
forecast with **SHAP**, and **publishes** forecasts and explanations to **PostgreSQL**.
A **FastAPI** service serves those stored predictions (plus on-demand what-if scoring)
with JWT-cookie auth, roles, Redis caching and rate limits. **Celery** workers (same
image, with `ml/` installed) run ingestion and retraining on a Beat schedule or on demand.
A **Next.js 15** app presents the dashboard, country detail, what-if, model performance,
alerts, data status, admin and about pages. Without credentials or internet, **Demo
Mode** generates a clearly labelled synthetic panel, so the whole system (including CI)
runs offline.

## 2. Folder tree (current + planned)

```
foodguard-ai/
├── PROMPT.md  README.md  Makefile  docker-compose.yml  .env.example
├── pyproject.toml                 # shared black/ruff settings only (hooks + make lint agree)
├── .github/workflows/ci.yml       # lint, types, tests, image build, stack smoke test
├── .pre-commit-config.yaml  .editorconfig  .gitignore  .dockerignore
├── docker/
│   ├── entrypoint.sh              # init | api | worker | beat roles for the Python image
│   └── compose.extra-ca.yml       # optional: CA bundle for TLS-inspecting networks
├── docs/                          # PLAN, ARCHITECTURE, DATA_SOURCES, FEATURES (+ coverage.csv, MODEL_CARD, EVALUATION, API later)
├── backend/                       # FastAPI app, Celery, Alembic   (Dockerfile here)
│   ├── alembic/                   # migrations (own the whole schema)
│   ├── app/{core,db,schemas,api/v1,services,workers,reports}/
│   └── tests/
├── ml/                            # foodguard_ml package
│   ├── foodguard_ml/{ingest,harmonise,features,labels,models,evaluation,explain}/
│   ├── foodguard_ml/config.py     # countries, commodities, horizons, ALPS bands, lags
│   ├── foodguard_ml/{demo,pipeline,loader,db,schemas,series}.py  reference/*.csv
│   ├── data/{raw,interim,processed,manual/fpma}/   (git-ignored contents)
│   ├── artefacts/                 (git-ignored)
│   └── tests/
├── frontend/                      # Next.js 15 App Router (Dockerfile here)
│   ├── app/  components/  lib/  public/brand/
│   └── tests/  (e2e/ in Phase 6)
└── notebooks/                     # 01_eda_prices.ipynb (+ later), Colab-compatible, run in CI
```

## 3. Decisions taken (and why)

| Decision | Reason |
|---|---|
| One Python image for `api`, `worker`, `beat`; build context = repo root | The worker must import `foodguard_ml`; one image avoids version drift. |
| One shared `.venv` (Python 3.11) with `backend` + `ml` installed editable | Matches the shared-environment rule in PROMPT.md §3. |
| Fonts self-hosted via `@fontsource-variable` (Inter, Source Serif 4) instead of `next/font/google` | Builds work offline (Docker, CI, Demo Mode) with no Google Fonts fetch. |
| Tailwind v4 tokens in `app/globals.css` (`@theme`), brand colours as CSS variables | Tailwind v4 is what Next 15.5 scaffolds; tokens are usable as `bg-navy`, `bg-risk-crisis`… |
| "Normal" badge uses dark leaf `#145A28` behind white text | White on leaf `#1F8A3C` is 4.41:1, below WCAG AA 4.5:1. Leaf stays for fills/icons. |
| Text on amber is always `#1A2433` (`text-on-amber`) | Keeps ≥ 4.5:1 in dark mode too. |
| `@types/node@22` (scaffold had 20) | Vitest 5 requires it; runtime is Node 22. |
| API also exposes `/health` at the root | Container health checks don't depend on the API prefix. |
| Request-ID middleware writes the access log; uvicorn's access log is off | Uvicorn logs after the request context is cleared, so its lines lost the request ID. |
| MLflow service is behind the `ml` compose profile until Phase 3 | Nothing logs to it yet; avoids a large image pull in Phase 0. Enabled by default in Phase 3. |
| Optional CA-bundle build secret (`docker/compose.extra-ca.yml`) | Lets `docker build` work behind TLS-inspecting campus/corporate proxies without changing the default build. |
| Backend Alembic migrations own the whole schema; the ML package reads table definitions from the database (SQLAlchemy reflection) | One source of truth for tables; the ML package needs no backend import. |
| Extra table `drivers_monthly` (global + country drivers per month, JSONB `driver_values` + `sources`, `is_demo`) | PROMPT.md lists `features_monthly` but the raw driver values need a home before Phase 2 builds lagged features from them. Named `driver_values` because `values` is a reserved SQL word. |
| `panel_monthly` carries `qualifies` and `is_demo` | Coverage decisions and synthetic data are visible in every query, never implied. |
| Panel date = 15th of the month; national value = median across markets; `n_markets` kept | Median resists single-market outliers; mid-month avoids month-end timezone slips. |
| Forward-fill at most 2 months, flagged `imputed`; coverage rule ≥ 60 months and ≤ 20 % missing | From PROMPT.md; longer gaps stay empty rather than invented. |
| One series per country–commodity: longest (WFP commodity, price type) pair, Retail wins ties | Mixing wholesale and retail, or different rice varieties, would create fake jumps. Choices saved to `series_choices.csv`. |
| Real coverage report in `docs/coverage.csv`; demo coverage in `ml/data/processed/coverage_demo.csv` | Synthetic coverage must never be mistaken for real coverage. |
| Compose `init` service (migrate → seed → demo data) gates `api` | `docker compose up` gives a working app from an empty database with no manual steps. |
| Containers drop root to the owner of the mounted `ml/data` | Files the pipeline writes on Linux hosts belong to you, not root. |
| Features carry the real offset in their name (`brent_log_l1` = 1 month before *t*), generated from the configured lags | Changing a lag in config renames features instead of silently changing their meaning. |
| ALPS trend is fitted on the 60 months *before* each month (rolling, past-only), log price, linear trend + calendar-month dummies | A whole-series fit would judge early prices with later ones; past-only makes ALPS usable in back-tests and as a feature (`alps_now`). |
| FAOSTAT structural lag = 2 years (stricter than "previous year") | FAOSTAT publishes year Y around the end of Y + 1; Y − 1 was not available for most of year Y. |
| Weather anomalies vs same calendar month in earlier years only (≥ 10 years), not a fixed 1991–2020 normal | A fixed normal includes later years: look-ahead for any origin before 2020. Weather is fetched (and demo-generated) from 1991. |
| Labels in a separate table, never in `features_monthly` | Targets look into the future by definition; keeping them apart prevents accidental joins. |
| `spike_3m` is NaN (not 0) when the next 3 months are not all known | Unknown is not "no spike"; prevents optimistic labels at series ends. |
| Brand risk colours are kept for UI badges; EDA charts use a validated categorical/diverging palette | The four risk colours fail colour-blind separation as series colours (amber vs dark amber). |
| Seed users come only from `.env` passwords; `change-me*` passwords are refused when `ENVIRONMENT=production` | No password is ever in code; placeholders cannot reach production. |

## 4. Phase checklist

Legend: ✅ done · 🟡 partly done (see notes) · ⬜ not started

### Phase 0 — Plan and scaffold
- ✅ `docs/PLAN.md`, `docs/ARCHITECTURE.md` (Mermaid), folder tree, tooling, pre-commit, Makefile, `.env.example`
- ✅ docker compose with db, redis, api (`/health`) and frontend (hello page) running — plus worker and beat (Celery ping round trip verified)
- ✅ CI skeleton — runs on GitHub (`Eahiya/foodguard-ai`)

### Phase 1 — Data layer
- ✅ DB models (16 tables) + Alembic migration `0001` + idempotent seed script; tested against a real Postgres (round-trip, models-vs-migration diff, seed twice)
- ✅ Demo Mode synthetic generator (6 countries × 4 commodities, 2010-01 → last complete month), loaded by the compose `init` service
- 🟡 Probe scripts and connectors: WFP/HDX, World Bank Pink Sheet, FAOSTAT (+ FFPI), implied FX + WDI, ERA5 (+ Open-Meteo fallback), ACLED (OAuth, HDX fallback), FPMA manual import — written and tested on fixtures; **not yet run against live data** (hosts unreachable from the build sandbox)
- 🟡 Harmonisation to the monthly panel + coverage report + `DATA_SOURCES.md` — done; `docs/coverage.csv` needs a real-data run

### Phase 2 — Features and labels
- ✅ Leakage-safe feature builder with publication lags + leakage test (47 features, `docs/FEATURES.md`; 32 leakage tests incl. a non-vacuity check)
- ✅ ALPS-style labels + tests (past-only rolling trend fit; targets never imputed) — 🟡 thresholds still to be checked against WFP's ALPS guidance note
- ✅ EDA notebook `01_eda_prices.ipynb` runs end to end (executed in CI)

### Phase 3 — Models and evaluation
- ⬜ Baselines (seasonal naïve, Elastic Net, RF), XGBoost and LightGBM regressors, quantile intervals + conformal
- ⬜ Calibrated spike classifier, anomaly detector
- ⬜ Rolling-origin backtest, all metrics, MLflow logging, auto-generated `EVALUATION.md`
- ⬜ SHAP per forecast + driver grouping + narrative generator
- ⬜ Registry + publish to DB

### Phase 4 — API
- ⬜ All endpoints in PROMPT.md §6 with auth, roles, caching, rate limits and the error format
- ⬜ Celery jobs + Beat schedule + job status
- ⬜ Alerts engine, PDF report, CSV export
- ⬜ Backend tests ≥ 80% on services

### Phase 5 — Frontend
- ⬜ Design system (tokens, components, dark mode) — tokens started in Phase 0
- ⬜ All pages in PROMPT.md §7.2 wired to the real API
- ⬜ Accessibility pass + responsive pass

### Phase 6 — Quality, docs and polish
- ⬜ Playwright e2e in CI, all linters and type checks clean
- ⬜ README with screenshots, quick start, real-data setup, deployment guide
- ⬜ `MODEL_CARD.md`, `API.md`
- ⬜ Final review against PROMPT.md

## 5. Risks and open questions

- **External data hosts.** Real-data probes need `data.humdata.org`, `api.worldbank.org` /
  `thedocs.worldbank.org`, `fenixservices.fao.org` (FAOSTAT), `cds.climate.copernicus.eu`,
  `archive-api.open-meteo.com`, `acleddata.com` and the FAO FPMA site. The build
  environment must be able to reach them for Phase 1 probes; otherwise connectors are
  written against documented formats and verified later on a machine with access, which
  `DATA_SOURCES.md` will say explicitly.
  **Outcome in Phase 1:** none of these hosts were reachable from the build sandbox, so
  every connector is unverified against live data. First real step: `make probe` on a
  machine with internet, then `make pipeline` to produce `docs/coverage.csv`.
- **FAO FFPI URL** changes between releases; it must be set in `.env` (`FAO_FFPI_URL`) or
  placed manually.
- **Rice trade basis:** FAOSTAT production is paddy, trade mostly milled; the import
  dependency ratio for rice is not yet converted (documented in `DATA_SOURCES.md`).
- **Open-Meteo fallback** uses one capital-city point per country, a weak proxy for
  growing-area weather; ERA5 is strongly preferred.
- **ALPS thresholds** (0.25 / 1.0 / 2.0) and the trend form are from PROMPT.md. They
  could **not** be checked against the WFP ALPS guidance note in Phase 2: the WFP manuals
  host is not reachable from the build environment. `docs/FEATURES.md` lists what to
  check; they are one config change (`config.ALPS`, `config.ALPS_FIT`).
- **Lean-season table** is approximate general knowledge, flagged as such in config and
  `docs/FEATURES.md`; refine per country with local sources.
- **Demo spike base rate** is about 33 % of labelled origins — high, because the demo
  generator injects many shocks. Real data will differ; calibration handles either.
- **Country list** for real data is chosen from `docs/coverage.csv` (coverage rule), not guessed; until a real run exists, only Demo Mode countries are shown.
