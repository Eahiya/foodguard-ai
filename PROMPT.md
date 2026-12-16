# FoodGuard AI — Master Build Prompt for Claude Code

> **How to use this file:** put it in the root of an empty project folder as `PROMPT.md`, start Claude Code in that folder, and send:
> `Read PROMPT.md completely. Then follow it phase by phase, starting with Phase 0. Stop at the end of each phase and show me the checklist results before continuing.`

---

## 0. Your role and how to work

You are a senior full-stack engineer and ML engineer. Build **FoodGuard AI**, a production-quality, full-stack web application that forecasts staple food prices and short-term price-spike risk, explains every forecast, and presents it all in a polished dashboard.

Working rules (follow all of them):

1. **Plan before coding.** At the start, write `docs/PLAN.md` with the architecture, folder tree, and the phase checklist below. Keep it updated as you go.
2. **Work in phases** (Section 12). Finish one phase completely, run its checks, commit, then summarise what was done and what's next. Don't start the next phase until the current one passes.
3. **Never invent data.** All real numbers come from the data sources in Section 4. When a source is unreachable or needs credentials the user hasn't provided, use **Demo Mode** (Section 4.8), which is clearly labelled in the UI as synthetic data.
4. **No data leakage, ever.** Every feature must use only information available at the forecast date (Section 5.3). This is a core research claim of the project.
5. **Everything runs with one command:** `docker compose up`. Also keep a non-Docker dev path (`make dev`).
6. **Secrets only in `.env`.** Never commit them. Provide `.env.example` with every variable documented.
7. **Tests are part of done.** Backend, ML and frontend all get tests (Section 10). CI must pass.
8. **Write code a student team can maintain.** Use clear names, docstrings on public functions, and short modules. Avoid clever abstractions.
9. When you are unsure about an external API's current format, **write a small probe script first**, inspect the real response, then write the connector. Don't guess column names.
10. Commit after each phase with a conventional commit message (`feat:`, `fix:`, `chore:`, `docs:`, `test:`).

---

## 1. Project context (from our review deck)

- **Project:** FoodGuard AI — *Predicting Food Price Risks Before They Become Crises*
- **Team:** Batch / Team No. 12, B.E. Computer Science and Engineering (AI & ML), Sri Krishna College of Technology, Coimbatore
  - Eahiya A (727824TUAM013): data ingestion, preprocessing, dashboard design
  - Dharanish K (727824TUAM059): feature engineering, model development, integration
  - Shriram S (727824TUAM045): evaluation, SHAP explainability, performance analysis, testing
- **Problem:** external shocks (climate anomalies, fuel price shocks, currency depreciation, conflict and disruption) cause rapid staple price spikes within weeks. Low-income households lose access to affordable food.
- **Our response:** early, reliable and explainable forecasts that give governments and aid agencies time to act before prices spike.
- **Positioning:** a research prototype that **complements** FAO/WFP monitoring and does not replace it. Show this disclaimer in the app footer and on the About page.
- **Primary objective:** a research-grade, explainable ML system that forecasts staple food prices and estimates short-term price-spike risk.
- **Commodities:** Rice, Wheat, Maize, Vegetable oil.
- **Forecast outputs:** 1-month price, 3-month price, spike-risk score (calibrated probability).
- **Data inputs:** historical prices, weather, fuel prices, exchange rates, conflict indicators.
- **SMART objectives:**
  1. Reproducible 1- and 3-month price forecasts for the four commodities across multiple countries.
  2. Probabilistic spike-risk classification with calibrated outputs.
  3. SHAP explanations of the top predictors behind each forecast.
- **Supporting goals:** a multi-source panel dataset that scales to 50+ countries; regression, classification and anomaly-detection pipelines; SHAP for every forecast; a dashboard for policy and humanitarian review.
- **Research contributions:**
  1. A systematic multi-source feature set for staple-price forecasting across countries.
  2. One framework combining regression, classification and anomaly detection, with SHAP.
  3. A reproducible, leakage-safe chronological evaluation protocol.
- **Alignment:**
  - UN SDGs 1 (No Poverty), 2 (Zero Hunger, Target 2.c on limiting food price volatility), 12 (Responsible Consumption & Production) and 13 (Climate Action).
  - NEP 2020: research and innovation, multidisciplinary and experiential learning, technology for society.
  - Indian Knowledge Systems (IKS) principle: **"Annam Bahu Kurvita"** (अन्नं बहु कुर्वीत । तद् व्रतम् ॥, "Make food plentiful; that is the vow", Taittiriya Upanishad 3.9). In the app this means:
    - Kharif and Rabi crop calendars are shown as seasonal context.
    - Traditional early-warning signs are stored as optional, credited metadata.
- **Out of scope:** operational national-scale deployment, buying proprietary data, real-time satellite ingestion beyond ERA5.

---

## 2. Tech stack (use exactly this unless a phase check proves something is broken)

| Layer | Choice |
|---|---|
| Frontend | **Next.js 15 (App Router) + TypeScript**, Tailwind CSS, shadcn/ui, TanStack Query, **Apache ECharts** (`echarts-for-react`) for charts, **MapLibre GL** (`react-map-gl/maplibre`) for the world map, Zod for form validation |
| Backend API | **Python 3.11 + FastAPI**, Pydantic v2, SQLAlchemy 2.0 (async) + Alembic, Uvicorn |
| Database | **PostgreSQL 16** |
| Cache and queue | **Redis 7** |
| Background jobs | **Celery** worker + Celery Beat (scheduled ingestion and retraining) |
| ML | pandas, numpy, scikit-learn, **XGBoost**, **LightGBM**, **SHAP**, statsmodels (STL decomposition), joblib |
| Experiment tracking | **MLflow** (local file store in `ml/mlruns`, UI on port 5000) |
| Auth | JWT access and refresh tokens in **httpOnly cookies**, argon2 password hashing, role-based access |
| Reports | WeasyPrint for PDF country briefs, CSV export |
| Testing | pytest + httpx (API), pytest (ML), Vitest + React Testing Library (UI), **Playwright** (end-to-end) |
| Quality | ruff + black + mypy (Python), ESLint + Prettier + `tsc --noEmit` (TypeScript), pre-commit hooks |
| DevOps | Docker + docker compose, Makefile, GitHub Actions CI |
| Notebooks | Jupyter notebooks in `notebooks/` for EDA (our deck mentions Colab, so keep notebooks Colab-compatible) |

---

## 3. Repository structure

```
foodguard-ai/
├── PROMPT.md                     # this file
├── README.md
├── docker-compose.yml
├── Makefile
├── .env.example
├── .github/workflows/ci.yml
├── docs/
│   ├── PLAN.md
│   ├── ARCHITECTURE.md           # include a Mermaid diagram
│   ├── DATA_SOURCES.md           # each source, licence, attribution, update frequency
│   ├── MODEL_CARD.md             # intended use, metrics, limitations, ethics
│   ├── EVALUATION.md             # backtest protocol and results tables
│   └── API.md                    # generated summary of endpoints
├── backend/
│   ├── pyproject.toml
│   ├── alembic/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/                 # config, security, logging, deps
│   │   ├── db/                   # session, base, models/
│   │   ├── schemas/              # Pydantic models
│   │   ├── api/v1/               # routers
│   │   ├── services/             # business logic
│   │   ├── workers/              # celery app + tasks
│   │   └── reports/              # PDF templates
│   └── tests/
├── ml/
│   ├── pyproject.toml
│   ├── foodguard_ml/
│   │   ├── config.py             # countries, commodities, horizons, thresholds
│   │   ├── ingest/               # one module per source
│   │   ├── harmonise/            # units, currencies, commodity mapping, monthly panel
│   │   ├── features/             # leakage-safe feature builders
│   │   ├── labels/               # spike labels (ALPS-style)
│   │   ├── models/               # baselines, gbm, classifiers, anomaly
│   │   ├── evaluation/           # rolling-origin backtest, metrics, calibration
│   │   ├── explain/              # SHAP
│   │   ├── registry.py           # save/load model artefacts + metadata
│   │   └── pipeline.py           # CLI: ingest → build → train → evaluate → publish
│   ├── data/                     # raw/, interim/, processed/ (git-ignored)
│   ├── artefacts/                # trained models (git-ignored)
│   └── tests/
├── frontend/
│   ├── package.json
│   ├── app/                      # routes (Section 7)
│   ├── components/
│   ├── lib/                      # api client, formatters, colour scales
│   ├── public/brand/             # logo files
│   └── tests/ + e2e/
└── notebooks/
    ├── 01_eda_prices.ipynb
    ├── 02_feature_analysis.ipynb
    └── 03_model_comparison.ipynb
```

The ML package is imported by the backend worker, so put it in a shared Python environment. Install it into the worker image with `pip install -e ml/`.

---

## 4. Data sources and ingestion

Write one connector per source in `ml/foodguard_ml/ingest/`. Every connector must:
- download raw files into `ml/data/raw/<source>/<YYYY-MM-DD>/`, which are kept and never edited, so we keep provenance
- record an `ingestion_runs` row (source, started_at, finished_at, status, rows, error)
- be idempotent and resumable
- have a probe script (`python -m foodguard_ml.ingest.<source> --probe`) that prints the real schema

### 4.1 WFP Global Food Prices (primary price source)
- Humanitarian Data Exchange (HDX), dataset **"Global - Food Prices"** plus the per-country "<Country> - Food Prices" CSVs (updated monthly; licence CC BY-IGO).
- Use the HDX CKAN API (`https://data.humdata.org/api/3/action/package_show?id=...`) to find resource URLs. Don't hard-code download links.
- Keep these columns: date, country, admin1, market, latitude, longitude, category, commodity, unit, pricetype (Retail or Wholesale), currency, price, **usdprice**.
- Map WFP commodity names to our four canonical commodities with a **mapping table** (`commodity_map.csv`). Examples: "Rice (local)", "Rice (imported)", "Rice (low quality)" → rice; "Wheat", "Wheat flour" → wheat; "Maize", "Maize (white)", "Maize meal" → maize; "Oil (vegetable)", "Oil (palm)", "Oil (sunflower)" → vegetable_oil.
  - Keep the original name in a column.
  - Prefer one consistent series per country × commodity × price type. Choose it by the longest coverage and record the choice.

### 4.2 FAO GIEWS FPMA
- FAO Food Price Monitoring and Analysis tool (domestic and international price series). Use it for **cross-validation** of WFP series and for **international reference prices** (export quotations for rice, wheat and maize) as features.
- If no stable API is available, support manual CSV export placed in `ml/data/manual/fpma/` and document the steps in `DATA_SOURCES.md`.

### 4.3 FAOSTAT
- Annual country context: production, imports and import dependency (import ÷ (production + imports − exports)) for each commodity, plus the FAO Food Price Index (monthly).
- Use FAOSTAT bulk downloads. Annual values are joined only from the **previous completed year** (publication lag; see Section 5.3).

### 4.4 World Bank Commodity Markets ("Pink Sheet")
- Monthly historical prices: crude oil (Brent, average), urea/fertiliser, global rice, wheat, maize, palm and soybean oil.
- Download the monthly historical Excel file and parse the sheet that holds monthly prices. Let the probe script locate the sheet and header row; don't hard-code them.

### 4.5 Exchange rates
- **Derive the implied exchange rate** from WFP data as `price / usdprice` per country-month (median across markets). This is the default because it needs no extra source.
- Add World Bank WDI official exchange rates as a cross-check (annual).
- Features: month-on-month % change and 3-month % change of the local currency against USD.

### 4.6 Weather: ERA5 (Copernicus Climate Data Store)
- Dataset `reanalysis-era5-single-levels-monthly-means`; variables: 2 m temperature, total precipitation.
- Uses the `cdsapi` Python client (a recent version) with a personal access token in `~/.cdsapirc` or the env vars `CDSAPI_URL` / `CDSAPI_KEY`. The user must accept the ERA5 licence on the CDS website first. Explain this in the README.
- Aggregate the grids to **country level** using Natural Earth admin-0 polygons. Weight by cropland area if you can; otherwise use the area-weighted mean.
- Features: anomalies against the 1991–2020 monthly climatology (z-scores), 3-month rainfall anomaly, and a hot-month flag.
- If ERA5 is not configured, fall back to **Open-Meteo's historical archive API** at country capital or centroid points, and label the source in the feature metadata.

### 4.7 Conflict indicators: ACLED
- ACLED now requires a **myACLED account**. Programmatic access uses **OAuth**: request an access token at `https://acleddata.com/oauth/token` with email and password, then call the API with the bearer token. The old access keys are deprecated.
- Credentials come from `ACLED_EMAIL` / `ACLED_PASSWORD`. Implement token refresh.
- Access depth depends on the account's myACLED level. A personal or Gmail account may only get public-level access. Make ACLED **optional**:
  - when it is unavailable, fall back to ACLED's aggregated country-month data published on HDX
  - if that fails too, drop the conflict features and record this in the model metadata
- Features: monthly event count, fatalities, and a 3-month rolling sum, per country, as log1p values.

### 4.8 Demo Mode (works offline, no keys)
- `DEMO_MODE=true` generates a **synthetic but realistic** panel for 6 example countries × 4 commodities × 2010–present. Include:
  - seasonality, trend and injected shocks
  - correlated drivers: fuel, FX, rainfall, conflict
- The UI shows a persistent amber banner: "Demo Mode — synthetic data for demonstration only."
- Demo Mode lets the whole app, tests and CI run without internet or credentials.

### 4.9 Harmonisation into the monthly panel
- Grain: **country × commodity × month** (mid-month date). Market-level prices aggregate to the national **median**. Keep the market count as a data-quality feature.
- Units: convert to price per kg (or per litre for oil) using a units table; drop units you cannot convert and log them.
- Store both the local-currency price and the USD price. Model on **log local price** by default, with a config switch to USD.
- Missing months: forward-fill at most 2 months, flag the imputed points, and never impute targets.
- Coverage rule: a series qualifies only with ≥ 60 months of history and ≤ 20% missing. Write a coverage report (`docs/coverage.csv`) and a coverage heatmap in the UI (Data page).
- Start with a configurable country list in `config.py`. Pick it from the coverage report rather than by guessing, and include **India** plus South Asian and East African countries where coverage allows. Target 10–15 countries for the MVP, and make sure the design scales to **50+** by changing config only.

---

## 5. Machine learning

### 5.1 Targets
- **Regression:** log price at t+1 and t+3 months (report back in price units).
- **Spike classification:** will the series be in a spike state within the next 3 months?
  - Implement an **ALPS-style indicator** following WFP's ALPS technical guidance [4].
  - Fit the expected seasonal trend price on past data only (rolling window). Compute the deviation of the actual price from it, standardised by the residual standard deviation.
  - Use ALPS-style bands: Normal (< 0.25), Stress (0.25–1.0), Alert (1.0–2.0), Crisis (≥ 2.0). Verify these thresholds against the ALPS guidance note and keep them in config.
  - Binary label `spike = 1` when the band reaches **Alert or above** within the horizon.
- **Anomaly detection:** an unsupervised flag for unusual current behaviour.

### 5.2 Models (all must share one interface: `fit`, `predict`, `predict_interval` / `predict_proba`, `explain`)
- **Baselines** (must be reported; the deck promises them):
  - seasonal naïve (same month last year, scaled by the recent trend)
  - **Elastic Net** [6]
  - **Random Forest** [5]
- **Advanced:** **XGBoost** [7] and **LightGBM** [8] regressors. Prediction intervals via **LightGBM quantile regression** (10th / 50th / 90th percentiles), with a conformal correction calibrated on the validation fold.
- **Spike classifier:** LightGBM or XGBoost classifier, **calibrated** with isotonic regression (fall back to Platt scaling if fewer than 200 positives). Output a probability from 0 to 1 = the spike-risk score.
- **Anomaly detection:** STL decomposition residual z-score plus Isolation Forest on the multivariate driver vector. An anomaly is flagged when either fires; store which one did.
- Train **global (pooled) models** across all countries and commodities, with country and commodity as categorical features. This is what lets the system scale to 50+ countries. Compare against per-commodity models in the evaluation.

### 5.3 Leakage-safe features
Build features as of forecast origin month *t*. Every feature has a **publication lag** in `config.py`, and the feature builder must respect it:

| Group | Features | Lag rule |
|---|---|---|
| Price history | lags 1–6 and 12 of log price; 3- and 6-month momentum; rolling volatility (6-month std of log returns); distance from 12-month max | available at t |
| Seasonality | month sin/cos; Kharif/Rabi season flags for South Asia (IKS crop calendar context); generic lean-season flag from a config table | known |
| International | world commodity price (Pink Sheet) lags 1–3 and its % change | lag 1 month |
| Fuel | Brent crude lags 1–3, 3-month % change | lag 1 month |
| Fertiliser | urea price lag 1–3 | lag 1 month |
| Exchange rate | implied local/USD % changes (1 and 3 months) | available at t |
| Weather | rainfall and temperature anomalies lags 1–3 | lag 1 month (ERA5 latency) |
| Conflict | events and fatalities, log1p, 3-month sum | lag 1 month |
| Structural | import dependency (previous year), FAO Food Price Index lag 1 | previous complete year / lag 1 month |
| Data quality | number of markets reporting, imputed flag | available at t |

Write a unit test that **proves no feature uses data after t − lag**. Build a series where the future values are NaN and assert that the features are identical.

### 5.4 Evaluation protocol (reproducible, chronological)
- **Rolling-origin backtest:** expanding training window, origins every 6 months from 2015 onward, 3-month gap respected, with a final hold-out period (the last 24 months) that is never touched during tuning.
- No random splits. Fit scalers, imputers and encoders inside each fold only.
- Hyperparameter tuning with Optuna (limited trials) on the training folds only.
- **Regression metrics:** MAE, RMSE, MAPE, sMAPE, and MASE against seasonal naïve; interval coverage of the 80% interval.
- **Classification metrics:** ROC-AUC, PR-AUC, Brier score, a reliability (calibration) curve, and precision and recall at the operating threshold. Also report **lead time**: the months of warning before actual Alert/Crisis episodes.
- Break every metric down by commodity, country and horizon. Write `docs/EVALUATION.md` automatically from the results, and log everything to MLflow.
- Fix seeds and save the exact config and data snapshot hash with each run.

### 5.5 Explainability (SHAP [9])
- TreeExplainer for the tree models; LinearExplainer for Elastic Net.
- Store **per-forecast** SHAP values: the top 10 features with their values and contributions.
- Store global importance per model version.
- Group features into human-readable driver families (Price momentum, Fuel, Exchange rate, Weather, Conflict, International prices, Seasonality, Structural). The UI shows both the grouped view and the detailed view.
- Generate a one-paragraph **plain-language explanation** for each forecast from a template, not an LLM. For example: *"Risk is high mainly because local maize prices rose 18% over 3 months and the currency weakened 9%; below-average rainfall adds to the risk."*

### 5.6 Model registry and publishing
- `registry.py` saves artefacts to `ml/artefacts/<model_name>/<version>/` (model.joblib, config.json, metrics.json, feature_list.json, data_hash).
- A `model_versions` table in Postgres tracks which version is **active**. Admins promote a version from the UI.
- After training, the pipeline writes the latest forecasts, intervals, spike probabilities, anomaly flags and SHAP to the database (the `forecasts` and `explanations` tables). The API **serves stored predictions**. It also supports an on-demand "what-if" endpoint (Section 6).

### 5.7 Pipeline CLI
```
python -m foodguard_ml.pipeline ingest   --sources all
python -m foodguard_ml.pipeline build    # harmonise + features + labels
python -m foodguard_ml.pipeline train    --models all
python -m foodguard_ml.pipeline evaluate
python -m foodguard_ml.pipeline publish  # write forecasts to DB
python -m foodguard_ml.pipeline all
```
Celery Beat runs `ingest → build → publish` monthly and `train → evaluate` quarterly. Admins can trigger either from the UI.

---

## 6. Backend API (FastAPI, `/api/v1`)

Database tables (SQLAlchemy + Alembic migrations):
- `users`
- `countries` (ISO3, name, region, lat/lon)
- `commodities`
- `markets`
- `price_observations` (raw, market level)
- `panel_monthly` (harmonised)
- `features_monthly` (JSONB features)
- `model_versions`
- `forecasts`: country, commodity, origin_month, horizon, p10, p50, p90, spike_prob, alps_band, anomaly_flag, model_version
- `explanations` (forecast_id, shap JSONB, narrative)
- `alert_rules`
- `alerts`
- `ingestion_runs`
- `audit_log`
- `iks_notes` (country, season, note, source, credit)

Endpoints (all typed with Pydantic, documented in OpenAPI, paginated where lists can be long):

| Method & path | Purpose | Role |
|---|---|---|
| `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `GET /auth/me` | Auth (httpOnly cookies) | public / any |
| `GET /countries`, `GET /commodities` | Reference lists with coverage stats | viewer |
| `GET /overview?commodity=&month=` | World map payload: spike prob + band per country | viewer |
| `GET /series/{iso3}/{commodity}` | Price history (local and USD), ALPS band history | viewer |
| `GET /forecasts/{iso3}/{commodity}` | 1- and 3-month forecasts with p10/p50/p90, spike prob, anomaly flag, model version | viewer |
| `GET /explanations/{forecast_id}` | SHAP (grouped + detailed) + narrative | viewer |
| `POST /whatif` | Re-score with user-adjusted drivers (e.g. fuel +20%, FX −10%, rainfall anomaly −1σ). Returns the new forecast + SHAP. Rate-limited. | analyst |
| `GET /drivers/{iso3}` | Driver time series (fuel, FX, rainfall, conflict) | viewer |
| `GET /models`, `GET /models/{version}/metrics` | Model versions, backtest metrics, calibration data | viewer |
| `POST /models/{version}/promote` | Make a version active | admin |
| `GET /alerts`, `POST /alert-rules`, `PATCH`/`DELETE /alert-rules/{id}` | Alerts and rules (e.g. spike prob ≥ 0.6 for rice in BGD) | analyst |
| `GET /data/status` | Ingestion runs, freshness per source, coverage matrix | viewer |
| `POST /jobs/ingest`, `POST /jobs/retrain` | Trigger Celery jobs; `GET /jobs/{id}` for status | admin |
| `GET /reports/{iso3}.pdf?commodity=` | Country brief PDF | viewer |
| `GET /export/forecasts.csv` | CSV export with filters | analyst |
| `GET /iks/{iso3}` | Crop calendar + IKS notes | viewer |
| `GET /health`, `GET /version` | Liveness, build info | public |

Requirements:
- Roles are **admin**, **analyst** and **viewer**. Seed one admin from env vars on first start.
- CORS locked to the frontend origin. Rate limiting on auth and `/whatif` (slowapi + Redis). Structured JSON logging with request IDs.
- Cache heavy GET responses in Redis, and invalidate on publish.
- Consistent error format: `{ "error": { "code", "message", "details" } }`.
- Alerts: after each publish, evaluate the alert rules, create `alerts` rows, and send in-app notifications. Email via SMTP is optional, configured in env, and disabled by default.

---

## 7. Frontend (Next.js App Router)

### 7.1 Brand and design system (match our presentation)
- **Colours** (define them as Tailwind theme tokens and CSS variables):
  - Navy `#0A3B74` (primary), deep navy `#072A55`
  - Leaf green `#1F8A3C` (positive), dark leaf `#145A28`
  - Amber `#F2A93B` / `#C77A06` (attention), crimson `#B83227` (crisis)
  - Text `#1A2433`, muted text `#56657A`, borders `#D5DFEE`, light surface `#F3F7FC`, white cards with soft navy shadow
- **Risk scale** (use it everywhere: map, badges, gauges, tables):
  - Normal = leaf green
  - Stress = amber `#F2A93B`
  - Alert = `#C77A06`
  - Crisis = crimson
  - Spike probability uses a sequential scale from green to amber to crimson. Every colour also carries a text label, so information is never conveyed by colour alone.
- **Typography:** a serif for page titles (e.g. "Source Serif 4", matching our Times-style slide titles) and Inter for UI text.
- **Logo:** the FoodGuard AI shield logo goes in `frontend/public/brand/`. I will add `logo-full.png` and `logo-shield.png` myself. Until then, use a simple placeholder shield SVG in navy and green.
- **Visual style:**
  - clean white cards, rounded-xl, generous spacing
  - icons in coloured circles (lucide-react)
  - subtle motion with Framer Motion: cards fade up on load, numbers count up, and a progress-style section indicator echoing our deck
  - respect `prefers-reduced-motion`
- Light and dark mode, responsive down to 375 px wide, and WCAG 2.1 AA: keyboard navigation, focus rings, aria labels on charts, contrast ≥ 4.5:1 for text.

### 7.2 Pages
1. **`/` Landing:**
   - hero with logo and tagline, the problem → impact → response story, and key numbers (countries covered, commodities, last data update, model accuracy)
   - SDG 1/2/12/13 tiles
   - the "Annam Bahu Kurvita" principle card
   - CTA to the dashboard
2. **`/login`, `/register`.**
3. **`/dashboard` Global overview:**
   - commodity switcher (Rice / Wheat / Maize / Vegetable oil) and month selector
   - **world choropleth** of spike probability with an ALPS band legend; click a country to drill down
   - top-10 riskiest country × commodity table
   - KPI cards: countries in Alert or Crisis, average spike prob, new alerts
   - recent alerts feed
4. **`/country/[iso3]` Country detail** (tabs per commodity):
   - price chart: history plus forecast fan (p10–p90 band, p50 line) for 1 and 3 months, with ALPS-band background shading
   - **spike-risk gauge** (calibrated probability + band) and anomaly badge
   - **"Why?" panel**: SHAP grouped driver bars, a detailed waterfall, and the plain-language narrative
   - drivers tab: fuel, FX, rainfall anomaly and conflict charts aligned on one time axis
   - **seasonal context**: crop calendar strip (Kharif/Rabi for India and South Asia) and IKS notes with credit
   - download country brief (PDF) and CSV
5. **`/whatif` Scenario simulator:**
   - sliders for fuel %, FX %, rainfall anomaly σ, conflict level, international price %
   - shows the baseline vs scenario forecast and spike prob side by side, plus the SHAP change
6. **`/compare`:** compare up to 4 countries or commodities on one chart, plus a risk table.
7. **`/models` Model performance:**
   - baseline vs advanced metrics table (MAE, RMSE, MAPE, MASE, ROC-AUC, PR-AUC, Brier)
   - calibration curve, backtest error over time, lead-time chart
   - global SHAP importance
   - version list; admins can promote a version
8. **`/alerts`:** alert inbox (mark read) and an alert-rule builder (country, commodity, threshold, horizon).
9. **`/data` Data status:** source freshness cards, ingestion run log, coverage heatmap (countries × commodities), Demo Mode indicator.
10. **`/admin`:** users and roles, trigger ingest or retrain, job progress, audit log.
11. **`/about`:**
    - method summary, research contributions, team and roles, SDG / NEP 2020 / IKS alignment
    - **data attribution** for WFP/HDX, FAO, World Bank, Copernicus/ERA5 and ACLED, with licences
    - references [1]–[15] (Section 13)
    - the complementary-to-FAO/WFP disclaimer

### 7.3 Frontend engineering
- A typed API client generated from the FastAPI OpenAPI schema (`openapi-typescript`). TanStack Query for fetching, caching and loading states.
- Skeleton loaders, empty states, and error states with retry on every data view.
- Every chart has a "View data" table toggle for accessibility, and an export-PNG button.

---

## 8. DevOps

- `docker-compose.yml` services: `db` (postgres:16), `redis`, `api`, `worker`, `beat`, `frontend`, `mlflow`. Add health checks, a named volume for Postgres, and a bind mount for `ml/data` and `ml/artefacts`.
- On first `docker compose up`:
  1. run migrations
  2. seed reference data and the admin user
  3. if `DEMO_MODE=true` or no data exists, run the Demo pipeline so the dashboard is populated within a few minutes
- `Makefile` targets: `dev`, `up`, `down`, `logs`, `migrate`, `seed`, `demo`, `pipeline`, `test`, `lint`, `format`, `e2e`.
- GitHub Actions CI: lint + type-check + unit tests (backend, ml, frontend) + build Docker images + Playwright e2e against `docker compose` in Demo Mode.
- `.env.example` must document: `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `DEMO_MODE`, `CDSAPI_URL`, `CDSAPI_KEY`, `ACLED_EMAIL`, `ACLED_PASSWORD`, `SMTP_*`, `NEXT_PUBLIC_API_URL`, `MLFLOW_TRACKING_URI`.
- A deployment guide in the README: the frontend on Vercel; the API, worker, Postgres and Redis on Railway or Render (one section each, with exact steps).

---

## 9. Security and responsible-AI checklist

- Passwords hashed with argon2; JWTs short-lived with refresh rotation; httpOnly, Secure, SameSite=Lax cookies; CSRF protection on state-changing requests.
- Input validation everywhere (Pydantic / Zod). Parameterised queries only. Security headers on the frontend (CSP, HSTS in production).
- No personal data beyond user accounts. The audit log records admin actions.
- `MODEL_CARD.md` covers:
  - intended use (research and early-warning support, human in the loop)
  - not for automated decisions about individuals
  - known limitations: data gaps, reporting lags, countries with sparse markets
  - fairness note: data-poor countries may get less accurate forecasts, so the confidence and coverage indicator must always be shown
- Every forecast in the UI shows its model version, data freshness date and interval, never just a single number.
- Data attribution and licences shown on the About page and in exported PDFs.

---

## 10. Testing requirements (minimum)

- **ML:**
  - leakage test (Section 5.3)
  - label tests on synthetic series with known spikes
  - harmonisation unit-conversion tests
  - a backtest smoke test on Demo data that asserts the advanced model beats seasonal naïve on MASE
  - calibration test: the Brier score of the calibrated model is ≤ the uncalibrated one on validation
- **Backend:**
  - auth flow and role permissions
  - each router's happy path and validation errors
  - alert-rule evaluation
  - PDF report renders
  - target ≥ 80% coverage on `app/services`
- **Frontend:** component tests for the risk badge, gauge, forecast chart and SHAP panel.
- **E2E (Playwright):**
  - log in as the demo admin → open the dashboard → click a country on the map → see the forecast and the "Why?" panel → run a what-if scenario → create an alert rule → see the Data page
  - run in CI

---

## 11. Seed and demo content

- Demo users: `admin@foodguard.local`, `analyst@foodguard.local`, `viewer@foodguard.local`, with passwords from `.env`.
- IKS seed notes for India:
  - **Kharif**: sown roughly June–July with the monsoon, harvested roughly September–October
  - **Rabi**: sown roughly October–December, harvested roughly March–April
  - credit "General agricultural calendar; refine with local sources"
  - show it as context only. It is not a model input unless it's turned into a season feature.

---

## 12. Build phases (stop and report after each)

**Phase 0 — Plan and scaffold**
- [ ] `docs/PLAN.md`, `docs/ARCHITECTURE.md` (Mermaid), folder tree, tooling, pre-commit, Makefile, `.env.example`
- [ ] docker compose with db, redis, api (`/health`) and frontend (hello page) running
- [ ] CI skeleton green

**Phase 1 — Data layer**
- [ ] DB models + Alembic migrations + seed script
- [ ] Demo Mode synthetic generator
- [ ] Probe scripts and connectors for WFP/HDX, World Bank Pink Sheet, FAOSTAT and implied FX; ERA5 (+ Open-Meteo fallback); ACLED (OAuth, optional, with fallback); FPMA manual import
- [ ] Harmonisation to the monthly panel + coverage report + `DATA_SOURCES.md`

**Phase 2 — Features and labels**
- [ ] Leakage-safe feature builder with publication lags + leakage test
- [ ] ALPS-style labels + tests
- [ ] EDA notebook `01_eda_prices.ipynb` runs end to end

**Phase 3 — Models and evaluation**
- [ ] Baselines (seasonal naïve, Elastic Net, RF), XGBoost and LightGBM regressors, quantile intervals + conformal
- [ ] Calibrated spike classifier, anomaly detector
- [ ] Rolling-origin backtest, all metrics, MLflow logging, auto-generated `EVALUATION.md`
- [ ] SHAP per forecast + driver grouping + narrative generator
- [ ] Registry + publish to DB

**Phase 4 — API**
- [ ] All endpoints in Section 6 with auth, roles, caching, rate limits and the error format
- [ ] Celery jobs + Beat schedule + job status
- [ ] Alerts engine, PDF report, CSV export
- [ ] Backend tests ≥ 80% on services

**Phase 5 — Frontend**
- [ ] Design system (tokens, components, dark mode)
- [ ] All pages in Section 7.2 wired to the real API
- [ ] Accessibility pass + responsive pass

**Phase 6 — Quality, docs and polish**
- [ ] Playwright e2e in CI, all linters and type checks clean
- [ ] README with screenshots, quick start (Demo Mode in < 5 minutes), real-data setup steps (CDS token and ERA5 licence acceptance, myACLED account), deployment guide
- [ ] `MODEL_CARD.md`, `API.md`
- [ ] Final review against this whole prompt: list anything not done and why

---

## 13. References (show them on the About page)

[1] D. Headey and S. Fan, "Anatomy of a crisis: The causes and consequences of surging food prices," *Agricultural Economics*, vol. 39, no. s1, pp. 375–391, 2008.
[2] M. F. Bellemare, "Rising food prices, food price volatility, and social unrest," *American Journal of Agricultural Economics*, vol. 97, no. 1, pp. 1–21, 2015.
[3] B. O. Ogol et al., "Predicting food prices in Kenya using machine learning: A hybrid model approach with XGBoost and gradient boosting," *Frontiers in Artificial Intelligence*, 2025.
[4] World Food Programme, "Calculation and use of the Alert for Price Spikes (ALPS) indicator," WFP VAM Technical Guidance Note, Rome, 2014.
[5] L. Breiman, "Random forests," *Machine Learning*, vol. 45, no. 1, pp. 5–32, 2001.
[6] H. Zou and T. Hastie, "Regularization and variable selection via the elastic net," *J. Royal Statistical Society: Series B*, vol. 67, no. 2, pp. 301–320, 2005.
[7] T. Chen and C. Guestrin, "XGBoost: A scalable tree boosting system," *Proc. 22nd ACM SIGKDD*, 2016, pp. 785–794.
[8] G. Ke et al., "LightGBM: A highly efficient gradient boosting decision tree," *NeurIPS 30*, 2017, pp. 3146–3154.
[9] S. M. Lundberg and S.-I. Lee, "A unified approach to interpreting model predictions," *NeurIPS 30*, 2017, pp. 4765–4774.
[10] H. Hersbach et al., "The ERA5 global reanalysis," *Q. J. Royal Meteorological Society*, vol. 146, no. 730, pp. 1999–2049, 2020.
[11] C. Raleigh, A. Linke, H. Hegre, and J. Karlsen, "Introducing ACLED: An armed conflict location and event dataset," *Journal of Peace Research*, vol. 47, no. 5, pp. 651–660, 2010.
[12] FAO GIEWS, "Food Price Monitoring and Analysis (FPMA) Tool."
[13] FAO, "FAOSTAT."
[14] WFP, "Global Food Prices Database," Humanitarian Data Exchange.
[15] World Bank, "Commodity Markets (Pink Sheet)."

---

## 14. Definition of done

The project is done when **all** of these are true:
- `docker compose up` on a fresh machine, with `DEMO_MODE=true`, shows a populated dashboard within 5 minutes.
- With real credentials, `make pipeline` ingests real data for the configured countries, trains, evaluates and publishes forecasts.
- `docs/EVALUATION.md` shows the advanced models beating the baselines, or honestly explains where they don't.
- Every forecast on screen has an interval, a calibrated spike probability, a SHAP explanation, a model version and a data-freshness date.
- CI is green: lint, types, unit tests and e2e.
- The README lets a new teammate run the project without asking anyone a question.

Start now with **Phase 0**.
