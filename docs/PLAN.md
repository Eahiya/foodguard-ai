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
├── docs/                          # PLAN, ARCHITECTURE, DATA_SOURCES, FEATURES, EVALUATION_DEMO (+ img/; EVALUATION after a real run; MODEL_CARD, API later)
├── backend/                       # FastAPI app, Celery, Alembic   (Dockerfile here)
│   ├── alembic/                   # migrations (own the whole schema)
│   ├── app/{core,db,schemas,api/v1,services,workers,reports}/
│   └── tests/
├── ml/                            # foodguard_ml package
│   ├── foodguard_ml/{ingest,harmonise,features,labels,models,evaluation,explain}/
│   ├── foodguard_ml/config.py     # countries, commodities, horizons, ALPS bands, lags
│   ├── foodguard_ml/{demo,pipeline,loader,db,schemas,series}.py  reference/*.csv
│   ├── data/{raw,interim,processed,manual/fpma}/   (git-ignored contents)
│   ├── artefacts/                 # model bundles <name>/<version>/, evaluation/ (git-ignored)
│   ├── mlruns/                    # MLflow file store (git-ignored)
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
| MLflow UI is a default compose service (Phase 3); runs are a file store in `ml/mlruns`, mounted at the same path in every container | No tracking server to run or back up; the UI resolves artefact paths because the path is identical. Runs started on the host are listed too, but their artefact links point at host paths. |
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
| Regression target = change in log price over the horizon (`y_logp_h − logp_l0`); forecasts = `exp(logp_l0 + change)` | Changes are close to stationary, so one pooled model serves all countries, commodities and currencies. |
| Global pooled models with country and commodity as categorical inputs; one-LightGBM-per-commodity kept as a comparison | More data per model. The back-test shows pooling is better on demo data (MASE 0.85 vs 0.88); re-check on real data. |
| Published p50 = the configured point model (`FOODGUARD_POINT_MODEL`, LightGBM); p10/p90 = LightGBM quantile models + conformal (CQR) correction, widened if needed so p10 ≤ p50 ≤ p90 | Point models are compared on MASE; intervals need quantile models; CQR fixes their coverage on held-back recent months. Widening can only raise coverage. |
| MASE scale = seasonal-naive in-sample MAE per series and horizon on each fold's *training* rows (log scale) | Uses only what was known at the origin; comparable across series. Seasonal naive = "same month last year, plus the year-on-year trend". |
| Point errors on the log scale (MAE, RMSE, MASE) and in price units (MAPE, sMAPE, per-series MAE/RMSE in local currency) | Log errors are scale-free across currencies; price errors are what users read. |
| Rolling origin every 6 months from 2015-01, gap 3 months, last 24 months held out; last 12 training months calibrate intervals and probabilities | Gap = longest horizon, so every training target was known at the origin. The hold-out is never used for tuning or model choice. |
| Optuna (TPE, seed 42, 20 trials) tunes LightGBM once, on pre-hold-out rows only; `train` re-runs the same search | `train` and `evaluate` agree without sharing state; reproducible from the seed. |
| Spike calibration: isotonic with ≥ 200 calibration positives, else Platt | Isotonic overfits small calibration sets. Calibration is judged on pooled out-of-sample folds: a single window can be hurt by a base-rate shift (seen on demo data). |
| Anomaly = STL residual robust z ≥ 3 (last 60 months, past-only) **or** Isolation Forest on the driver vector (2 % contamination) | STL catches unusual prices for the season; the forest catches unusual driver combinations. `anomaly_source` says which. |
| SHAP of the spike model is in log-odds *before* calibration; calibration is monotone, so rankings hold. Narratives are templates, no LLM | Exact TreeExplainer values add up to the model output; template text states only what the inputs show and says they are not proven causes. |
| `xgboost-cpu` wheel; `mlflow-skinny` pinned to 2.19 (same as the UI image) | Avoids a ~200 MB GPU dependency; client and UI read the same store format. |
| Demo evaluation is written to `docs/EVALUATION_DEMO.md` with a synthetic-data banner; real runs write `docs/EVALUATION.md` | Demo numbers can never be mistaken for real accuracy. |
| `init` runs the demo pipeline (build → train → publish) only when the panel or the forecasts are empty; the back-test is not run at start-up | Fast restarts; the back-test takes several minutes (`make evaluate`). |
| Seed users come only from `.env` passwords; `change-me*` passwords are refused when `ENVIRONMENT=production` | No password is ever in code; placeholders cannot reach production. |
| Access token: 15-minute HS256 JWT in httpOnly cookie `fg_access`. Refresh token: 7-day JWT in httpOnly cookie `fg_refresh` (path `/api/v1/auth`), its `jti` stored in `refresh_tokens` (migration `0002`) | Short-lived access limits a stolen token's use; the refresh cookie is sent only to the auth endpoints. |
| Refresh rotation with reuse detection: each refresh revokes the presented token; replaying a revoked token revokes every token of that user | A stolen refresh token stops working the first time either party uses it. The frontend must not refresh twice in parallel (Phase 5 shares one refresh call). |
| CSRF by double submit: readable cookie `fg_csrf` (also returned as `csrf_token`), echoed in `X-CSRF-Token` on POST/PATCH/DELETE; login and register exempt; requests with a `Authorization: Bearer` header skip the check | A cross-site page can neither read the cookie nor set the header. Bearer tokens are never attached by browsers, so scripts don't need CSRF. |
| Cookies `SameSite=Lax`, `Secure` in production (`COOKIE_SECURE` overrides); deploy the frontend and API on the same site (e.g. `app.` and `api.` of one domain, `COOKIE_DOMAIN` = parent) | `Lax` cookies are not sent on cross-site requests, so a frontend on a different registrable domain cannot use the API with cookies. |
| Roles are ranked viewer < analyst < admin and checked per route (`require_role`); the role is read from the database on every request, not trusted from the token | A role change or deactivation takes effect at once; their refresh tokens are also revoked. |
| Self-registration creates viewers only (`ALLOW_REGISTRATION`); admins can't demote or disable themselves | No privilege escalation by sign-up; the system always keeps a working admin. |
| Response cache in Redis keyed by a generation number (`fg:cache:gen`); publish and promote bump it; Redis down = compute directly | Invalidation is one `INCR`, with no key scans; the API keeps working without Redis. |
| Rate limits with slowapi on the auth endpoints (10/min) and `/whatif` (20/min), counters in Redis with in-memory fallback | Slows password guessing; what-if loads a model and computes SHAP. |
| What-if = shift the latest feature row's driver features (fuel and world price: log(1 + p) on the last-month level and 3-month change; FX: on the 1- and 3-month changes; rainfall: k × the country's σ of rainfall anomaly on all three lags) and re-score with the same bundle code as publishing (`ModelBundle.predict_rows`) | With no adjustment the baseline equals the published forecast (tested). Shocks are applied as if they happened in the last month; the anomaly flag is not re-computed. |
| One alert per rule and forecast target (`dedup_key` = country, commodity, origin month, horizon); `forecast_id` becomes null when forecasts are republished | Re-publishing the same month never notifies twice; alerts survive republishing. |
| Jobs: `ingest` = ingest → build → publish with the current model → clear cache → check alert rules (Beat: day 5, 02:17 UTC). `retrain` = evaluate → train → publish **without activating** (Beat: 1 Jan/Apr/Jul/Oct, 03:41 UTC) | New data is used at once; a new model goes live only after an admin compares its metrics and promotes it. Evaluate runs before train so the bundle carries back-test metrics for its data. |
| Country brief PDF with reportlab (vector chart, no browser) | Pure Python, fast, works in the API image with no extra system packages. |
| UI components hand-written on Radix primitives (`radix-ui`) and Tailwind v4 tokens, in the shadcn/ui style | The shadcn registry (`ui.shadcn.com`) is unreachable from the build sandbox; the components are short and live in `frontend/components/ui`. |
| Typed client: `make openapi` dumps the FastAPI schema to `frontend/lib/api/openapi.json` and runs `openapi-typescript`; a backend test fails when the committed schema is stale | The frontend types always match the API without a running server in CI. |
| Charts with ECharts (core build, only the charts used); each chart sits in a `ChartCard` with a "View data" table and PNG export; categorical colours validated with the dataviz palette checker | One library for line, bar, heatmap and gauge; the table is the accessible equivalent of every chart. |
| Map with MapLibre GL and Natural Earth boundaries from `world-atlas` (bundled), blank style, no tile server; the worker is copied to `public/maplibre/` by `scripts/copy-maplibre-worker.mjs` (pre-dev/build/test hooks) | Works offline in Demo Mode; no API key or third-party tiles; the CSP allows workers only from `'self'` and `blob:`. |
| Spike probability shown once per country and commodity ("within 3 months"); the 1/3-month toggle only changes the projected ALPS band and price | The classifier always looks 3 months ahead (`SPIKE_HORIZON_MONTHS`), so a per-horizon probability would repeat the same number. |
| CSP with `script-src 'self' 'unsafe-inline'` (no nonces), HSTS only in production builds, `frame-ancestors 'none'` | Nonces would force every page to render per request; the pages are static shells that fetch data from the API. |
| The back-test runs in the background after Docker's first start (`foodguard.evaluate`, queued once with a Redis `SET NX`) and its metrics are attached to versions trained on the same data (`registry.refresh_metrics`) | The Models page has real metrics soon after the first start without slowing start-up. |
| What-if finds the model files by the stored path, else by the same version under the local `ml/artefacts` (`bundle_dir`), else returns 503 `model_unavailable` | A database published inside Docker (`/srv/ml/artefacts`) also works with the API run on the host. |
| Playwright e2e pinned to the preinstalled browser build (`@playwright/test` 1.63.0, `@axe-core/playwright` forced to the same `playwright-core`); one worker, retries 1 on CI; the map click finds the country by hovering outward until its popup names it | Reproducible browser; the map projection estimate can be ~35 px off, so the test searches instead of clicking a guessed pixel. |
| WCAG 2.1 AA scan with axe on every page, signed out and signed in, light and dark, in the e2e suite | Accessibility regressions fail CI like any other bug. |
| Backend `all` role (`entrypoint.sh all`): init, then the Celery worker with the scheduler embedded (`-B`) in the background and the API in the foreground; `FOODGUARD_STATE_DIR` symlinks `ml/data`, `ml/artefacts` and `ml/mlruns` onto one mounted disk; the API listens on `$PORT` | Railway and Render attach a disk to one service only, and the API must read the model files the worker writes. Compose keeps separate `api`, `worker`, `beat` services. |
| `postgres://` and `postgresql://` database URLs are rewritten to the app's drivers (`+asyncpg` for the API, `+psycopg` for the ML package) | Hosting platforms hand out plain URLs; users can paste them unchanged. |
| ERA5 packages (`ml[era5]`) installed in the image and by `make install` | Without them the ERA5 connector silently fell back to Open-Meteo in Docker and in the monthly job. |
| Coverage indicator next to every forecast (country page and PDF): months observed, span, share missing or filled in, rated good / fair / thin (fair = the modelling rule, good = 120 months and ≤ 5 % missing); the same rule in `services/forecasts.py` and `lib/coverage.ts`, both tested | PROMPT.md §9: data-poor countries may get less accurate forecasts, so coverage must always be shown. The rating is a display convention, stated as such in the model card. |
| Notebooks 02 (feature analysis) and 03 (single-split model comparison) run in CI with the others; 03 is labelled a teaching view, not the evaluation of record | The evaluation of record is the rolling-origin back-test report; a second set of "official" numbers would confuse. |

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
- ✅ Baselines (seasonal naïve, Elastic Net, RF), XGBoost and LightGBM regressors (global + per commodity), quantile intervals + conformal (CQR)
- ✅ Calibrated spike classifier (isotonic/Platt), anomaly detector (STL + Isolation Forest)
- ✅ Rolling-origin backtest (20 folds + 24-month hold-out), all metrics, Optuna on pre-hold-out data, MLflow logging, auto-generated report — 🟡 `docs/EVALUATION_DEMO.md` (synthetic); `docs/EVALUATION.md` needs a real-data run
- ✅ SHAP per forecast (top 10 + families) + global importance + template narratives
- ✅ Registry (`ml/artefacts/<name>/<version>/`) + publish to DB (`model_versions`, `forecasts`, `explanations`); `init` trains and publishes demo forecasts

### Phase 4 — API
- ✅ All endpoints in PROMPT.md §6 with auth (cookies, refresh rotation, CSRF), roles, Redis caching, rate limits and the error format; plus admin `GET/PATCH /users`, `GET /audit-log`, `GET /alert-rules`, alert read marks, `GET /jobs`
- ✅ Celery jobs (`ingest`, `retrain`) with progress, Beat schedule, `POST /jobs/*` + `GET /jobs/{id}`; job triggers, promotions and role changes in the audit log
- ✅ Alerts engine (in-app, optional SMTP), country brief PDF, CSV export
- ✅ Backend tests: 76 against a real Postgres with a populated demo database; `app/services` line coverage 96 % (CI fails below 80 %)

### Phase 5 — Frontend
- ✅ Design system: brand tokens (light and dark), Source Serif 4 + Inter, cards, buttons, form controls, tabs, segmented toggles, sliders, tables, badges, skeleton/empty/error-with-retry states, Framer Motion fade-up and count-up (off under `prefers-reduced-motion`); placeholder shield logo until `logo-full.png` / `logo-shield.png` are added
- ✅ All pages in PROMPT.md §7.2 wired to the real API: `/`, `/login`, `/register`, `/dashboard`, `/country/[iso3]`, `/whatif`, `/compare`, `/models`, `/alerts`, `/data`, `/admin`, `/about`; role-aware navigation; PDF and CSV downloads; every forecast shows model version, data date and interval
- ✅ Accessibility + responsive pass: skip link, labelled controls, keyboard sliders with `aria-valuetext`, text labels on every risk colour, chart tables, focus rings, contrast-checked colours, no horizontal page scroll at 375 px (wide tables scroll inside their card), dark mode on every page
- ✅ Component tests (Vitest + Testing Library): risk badge and spike chip, gauge, forecast chart (ALPS runs, fan, data table), SHAP panel (waterfall, grouping, target switch) — 19 tests; Playwright e2e is Phase 6
- ✅ Security headers (CSP, HSTS in production, `X-Frame-Options`, `nosniff`, referrer and permissions policies); login form posts so credentials never reach a URL

### Phase 6 — Quality, docs and polish
- ✅ Playwright e2e in CI: the PROMPT.md §10 journey (sign in → dashboard → click a country on the map → forecast and "Why?" → what-if → alert rule → Data page) and an axe WCAG 2.1 AA scan of every page in light and dark, against `docker compose` in Demo Mode; `make e2e` runs them locally
- ✅ All linters and type checks clean: ruff, black, mypy (backend), ruff, black (ML), ESLint, Prettier, `tsc --noEmit` (frontend)
- ✅ README: screenshots, quick start (Demo Mode, about a minute after the images are built), real-data setup (CDS account, ERA5 licence acceptance and token; myACLED account), deployment guide (Vercel; Railway; Render) with a single-service backend role tested from an empty database
- ✅ `docs/MODEL_CARD.md` (intended use, not-for list, evaluation, limitations, fairness and the coverage indicator now shown with every forecast, ethics) and `docs/API.md` (auth, CSRF, roles, errors, limits, every endpoint)
- ✅ Notebooks `02_feature_analysis` and `03_model_comparison` added (the repository layout in PROMPT.md §3 lists them)
- ✅ Final review against PROMPT.md: see "Open items" below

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
- **FAO FFPI URL:** resolved. The CSV keeps one address between releases, now the
  default (`FAO_FFPI_DEFAULT_URL`); `FAO_FFPI_URL` overrides it.
- **Rice trade basis:** resolved. Trade uses item 30 (milled equivalent) and paddy
  production is converted with FAO's milling rate (see `DATA_SOURCES.md`).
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
- **Model accuracy is unknown on real data.** Every Phase 3 number so far comes from
  synthetic Demo Mode data (`docs/EVALUATION_DEMO.md`), which says nothing about
  real-world skill. `docs/EVALUATION.md` appears after the first real-data run.
- **Isolation Forest flag rate drifts.** Its 2 % contamination applies to the training
  months; on later months the drivers drift (prices and fuel trend), so it flagged about
  8 % of demo back-test months. Re-check on real data; a rolling training window may be
  needed.
- **Jobs run one at a time per worker** and nothing stops an admin from queueing a second
  ingest while one runs; both would finish, the second overwriting the first. A lock can
  be added if this matters in practice.
- **Spike early warning is modest on demo data**: about a third of Alert/Crisis episodes
  had a probability ≥ 0.5 in the 3 months before they began. The 0.5 operating threshold
  (`config.SPIKE_THRESHOLD`) is a placeholder until real data shows the precision/recall
  trade-off users want.

## 6. Open items

What PROMPT.md asks for that is not done, or done differently, and why.

**Needs a machine with internet access (not possible from the build environment):**
- **No real-data run yet.** None of the source hosts were reachable, so every connector
  is written against the documented formats and tested on fixtures, but none has been
  run against the live source. As a result, `docs/coverage.csv`, `docs/EVALUATION.md` and
  the real country list (India, South Asia and East Africa as coverage allows,
  10–15 countries) do not exist yet. Definition of done item 2 ("`make pipeline` ingests
  real data, trains, evaluates and publishes") and item 3 (advanced models against
  baselines on real data) are therefore unverified. First step: `make probe`, then
  `make pipeline`.
- **ALPS thresholds not checked against the WFP guidance note** (§5.1): the WFP host was
  unreachable. They are the values from PROMPT.md, in `config.ALPS`.

**Done differently, on purpose:**
- **PDF briefs use reportlab, not WeasyPrint** (§2): pure Python, no system libraries in
  the image. They are built in code in `backend/app/services/reports.py`, so there is no
  `backend/app/reports/` template folder.
- **Weather anomalies** (§4.6) are measured against the same calendar month in *earlier
  years only*, not a fixed 1991–2020 climatology, because a fixed normal leaks later years
  into earlier origins. Rainfall is a log ratio and temperature a difference in °C, not
  z-scores. There is no separate hot-month flag or 3-month rainfall sum: the models get
  lags 1–3 of both anomalies. Grid cells are weighted by cos(latitude), not cropland area.
- **FAOSTAT structural data use a 2-year lag**, not "previous year" (§4.3, §5.3), because
  year Y − 1 is not yet published for most of year Y.
- **One spike probability per series** ("within 3 months"), not one per horizon: the
  classifier always looks 3 months ahead, as §5.1 defines the label.
- **The registry lives at `ml/foodguard_ml/models/registry.py`**, not
  `ml/foodguard_ml/registry.py` (§3), next to the bundle it saves.
- **UI components are hand-written in the shadcn/ui style** on Radix primitives, because
  the shadcn registry was unreachable from the build environment.

**Waiting on the team:**
- **Logo:** `frontend/public/brand/logo-shield.svg` is the placeholder shield. Add
  `logo-full.png` and `logo-shield.png` (§7.1) and point `components/layout/logo.tsx` at
  them.
- **Lean-season table** is approximate general knowledge, flagged as such; refine it per
  country with local sources.
- **Spike operating threshold** (0.5) is a placeholder until real data shows the
  precision and recall trade-off users want.

