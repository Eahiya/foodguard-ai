# FoodGuard AI API

The REST API behind the web app. Every endpoint is under **`/api/v1`**. The exact
request and response schemas are in the OpenAPI document. The running API serves it
interactively at `/api/v1/docs`, and a copy is committed at
[`frontend/lib/api/openapi.json`](../frontend/lib/api/openapi.json); a backend test
fails if that copy drifts from the code. This page explains what the schema cannot:
authentication, CSRF, roles, errors and limits.

## Conventions

- JSON in and out, except the PDF brief and the CSV export.
- Country codes are ISO 3166-1 alpha-3 (`BGD`, `NGA`). Commodity codes are lower-case
  slugs (`rice`, `wheat`, `maize`, `vegetable_oil`); `GET /commodities` lists them.
- Months are ISO dates on the first of the month (`2025-06-01`).
- Forecast horizons are `1` and `3` months.
- Paginated lists take `limit` (1–500, default 50) and `offset`, and return
  `{"items": [...], "total": n}`.
- Every response carries an `X-Request-ID` header. Send your own `X-Request-ID` to
  correlate with the API's logs.
- Cross-origin browser requests are accepted only from `FRONTEND_ORIGIN`.

## Authentication

Sign-in sets three cookies:

| Cookie | Holds | Flags |
|---|---|---|
| `fg_access` | access token (JWT, `ACCESS_TOKEN_MINUTES`, default 15) | httpOnly, path `/` |
| `fg_refresh` | refresh token (`REFRESH_TOKEN_DAYS`, default 7) | httpOnly, path `/api/v1/auth` only |
| `fg_csrf` | CSRF token | readable by the page, path `/` |

All three cookies are `SameSite=Lax`, and they are `Secure` in production (or when
`COOKIE_SECURE=true`). Passwords are hashed with argon2.

- **`POST /auth/login`** `{"email", "password"}` → `{"user": {...}, "csrf_token": "..."}`.
- **`POST /auth/refresh`** returns a new access token and a new refresh token. Refresh
  tokens **rotate**: each one works once. If a refresh token that was already used is
  presented again, it has been replayed, so every session of that user is ended.
- **`POST /auth/logout`** revokes the refresh token and clears the cookies.
- **`GET /auth/me`** returns the signed-in user and a CSRF token.
- **`POST /auth/register`** `{"email", "password", "full_name"}` creates a **viewer**
  account (password at least 10 characters). It is refused when `ALLOW_REGISTRATION=false`.

Scripts can keep the cookies in a cookie jar, as the example below does. They can also
send the access token as `Authorization: Bearer <token>`. Requests with a Bearer token
are not subject to the CSRF check, because browsers never add that header on their own.

## CSRF

Every `POST`, `PATCH` and `DELETE` request authenticated by cookie must send the CSRF
token in an **`X-CSRF-Token`** header. The API checks it against the `fg_csrf` cookie
(double-submit). Login and register are exempt, because no session exists yet. Without a
matching token, the API answers `403` with the code `csrf_failed`. The token is in the
`csrf_token` field of the login, refresh and me responses, and in the `fg_csrf` cookie.

## Roles

Roles are ranked: **viewer < analyst < admin**. Each role can do everything the roles
below it can.

| Role | Can |
|---|---|
| viewer | read every page's data, download PDF briefs |
| analyst | what-if scenarios, alert rules and the alert inbox, CSV export |
| admin | users and roles, model promotion, pipeline jobs, audit log |

Admin actions (role changes, deactivations, promotions, jobs) are written to the audit
log with the admin, time, target and client address.

## Errors

Every error has the same shape:

```json
{"error": {"code": "not_found", "message": "No forecasts for XYZ / rice", "details": null}}
```

| Status | `code` | When |
|---|---|---|
| 400 | (varies) | a request the API understood but cannot serve |
| 401 | `unauthorized` | not signed in, or the access token expired (call `/auth/refresh`) |
| 403 | `forbidden` | the role is too low |
| 403 | `csrf_failed` | missing or wrong `X-CSRF-Token` |
| 404 | `not_found` | unknown country, commodity, forecast, model or resource |
| 409 | `cannot_change_self` | an admin tried to demote or deactivate their own account |
| 422 | `validation_error` | the input failed validation; `details` lists each field |
| 429 | `rate_limited` | too many requests; retry after the `Retry-After` seconds |
| 503 | `model_unavailable` | what-if: the model files are not available to the API |

## Rate limits

| Endpoints | Default | Setting |
|---|---|---|
| `/auth/login`, `/auth/register`, `/auth/refresh` | 10 per minute per client | `RATE_LIMIT_AUTH` |
| `/whatif` | 20 per minute per client | `RATE_LIMIT_WHATIF` |

The counters are kept in Redis, so they hold across API processes.

## Endpoints

Role: **public** needs no sign-in; otherwise the lowest role allowed.

### Health

| Method and path | Role | Returns |
|---|---|---|
| `GET /health` | public | status of the API, the database and Redis |
| `GET /version` | public | app name, version, build commit and environment |

### Reference and forecasts

| Method and path | Role | Returns |
|---|---|---|
| `GET /summary` | public | headline numbers for the landing page: countries, commodities, latest month, model version, Demo Mode |
| `GET /countries?with_data=` | viewer | countries; `with_data=true` keeps those with forecasts |
| `GET /commodities` | viewer | commodities, their units and country coverage |
| `GET /overview?commodity=&month=&horizon=` | viewer | the dashboard: per country, the spike probability, ALPS band, median forecast, anomaly flag and data date; plus the model version and the months available |
| `GET /series/{iso3}/{commodity}?start=` | viewer | monthly price history in local currency and US$, with each month's ALPS value and band, imputed months flagged, and its source |
| `GET /forecasts/{iso3}/{commodity}?version=` | viewer | 1- and 3-month forecasts: median, 80% interval, spike probability, model version, data date |
| `GET /explanations/{forecast_id}` | viewer | SHAP values grouped by driver, the base value and the plain-language narrative |
| `GET /drivers/{iso3}?months=` | viewer | recent fuel, exchange-rate, rainfall and conflict indicators |
| `GET /iks/{iso3}` | viewer | Indigenous Knowledge Systems notes (context only, never a model input) |
| `GET /models` | viewer | model versions, which one is active, headline metrics |
| `GET /models/drift` | viewer | data drift: population stability index (PSI) of each model input, last 12 months against all earlier months, with sources that stopped arriving |
| `GET /models/{version}/metrics` | viewer | full back-test metrics: per horizon, against baselines, calibration, over time |
| `GET /replays?iso3=&commodity=&since=` | viewer | crisis replay: every spike episode in the back-test of the active model's mode, whether the model warned in advance (probability ≥ threshold 1–3 months before onset) and with what lead, counts by lead time, and known shocks the episodes overlap (real data only). `since` is `YYYY-MM` |
| `GET /replays/{episode_id}` | viewer | one episode: the months around it with the back-test spike probability, ALPS band and price, plus unit and currency |
| `GET /markets/{iso3}?commodity=rice` | viewer | market-level detail for one staple (last 60 months): per month the national median and the spread across reporting markets (25th/50th/75th percentile, lowest, highest, count); per market its latest price and month, the gap to the national median that month, the 3-month change, months reported, how many months behind it is, and `projected` 1- and 3-month prices that apply the national forecast's median change (only for markets that reported in the latest month; the model forecasts national medians, not single markets). Cheapest current market first |
| `GET /exposure?horizon=3&threshold=0.5` | viewer | people exposed: per country with a forecast, whether any staple's spike probability is at or above the threshold (and which), its latest World Bank population and poverty rate with their years, and people below the poverty line; totals of countries and people exposed and people in poverty exposed (missing poverty rates are left out, not estimated). `horizon` 1 or 3, `threshold` 0.05–0.95 |
| `GET /brief/{iso3}?lang=en&format=json` | viewer | a plain-text brief for low-bandwidth use (SMS, WhatsApp, radio): per staple the price now, the median and 80% range at each horizon with the change, the spike risk and ALPS band, then the model version and data date (and a Demo Mode note). Fixed templates in `en`, `fr`, `es` and `bn`; returns `text`, `chars` and an estimate of SMS messages needed. `format=text` returns the text alone as `text/plain` |
| `GET /track-record?iso3=&commodity=` | viewer | the live record: every forecast ever published (kept append-only in `forecast_archive`), scored once its target month has an observed price: 80%-interval coverage, mean absolute error and share closer than "no change" per horizon, spike Brier score and warnings followed by a spike, each next to the back-test hold-out figure; counts of scored, pending and unscorable forecasts and the latest 300 scored ones |
| `GET /changes` | viewer | what changed this month: each current 1-month forecast against the newest archived forecast of the same series from an earlier model version (risk up or down = a new band or a spike probability 10+ points away; `previous_model` is null on a mode's first update), the biggest national price moves (latest month against the month before, observed prices only) and the global drivers month on month |
| `GET /basket/{iso3}?items=rice:30,vegetable_oil:2.5` | viewer | monthly cost of a household basket (up to 8 items, quantities 0–10000 in each series' unit): per item the latest price and month, cost now and the 1- and 3-month p10/p50/p90 cost from the active model; totals add percentiles (so the total range assumes prices move together) and give the median change; items with no price or no forecast come back with `missing` set and `complete: false`. Unknown commodity → 404, bad list → 422 |
| `GET /data/status` | viewer | per-source freshness, coverage and the ingestion run log |

### Actions and reports

| Method and path | Role | Does |
|---|---|---|
| `POST /whatif` | analyst | runs a scenario: `{"iso3", "commodity", "adjustments": {"fuel_pct", "fx_pct", "rainfall_sigma", "conflict_pct", "intl_price_pct"}}`; returns the baseline and scenario forecasts (each with SHAP and a narrative), the change per horizon, and the features the shock moved |
| `GET /reports/{iso3}.pdf?commodity=` | viewer | a PDF brief with forecasts, drivers, model version, data date, disclaimer and source attributions |
| `GET /export/forecasts.csv?iso3=&commodity=&horizon=&min_spike=&version=` | analyst | published forecasts as CSV |
| `POST /models/{version}/promote` | admin | makes a model version the active one |

What-if limits: `fuel_pct`, `fx_pct` and `intl_price_pct` −80 to 300 (percent),
`rainfall_sigma` −4 to 4 (standard deviations), `conflict_pct` −100 to 500 (percent).

### Anticipatory-action triggers

Shared by the whole organisation. A trigger is **met** when the spike probability at its
horizon is at or above its threshold in its last `consecutive` published forecasts (one per
origin month, read from the append-only `forecast_archive`; when a month was published
more than once, the latest publication counts). It is on **watch** when the latest
forecast crosses the threshold but the run is still too short, or crosses the optional
`watch_threshold`. Every change is written to the audit log.

| Method and path | Role | Does |
|---|---|---|
| `GET /triggers?iso3=` | viewer | every trigger with `status` (`met`, `watch`, `not_met`, `no_data`, `inactive`), `streak`, `met_since`, the latest forecast and the last 24 it was judged on; met first |
| `POST /triggers` | analyst | add one: `name`, `iso3`, `commodity`, `horizon` (1 or 3), `threshold` (0.05–0.95), optional `watch_threshold` (≤ threshold), `consecutive` (1–6), `action` (≤ 500 characters, the pre-agreed response). Returns that country's triggers |
| `PATCH /triggers/{id}` | analyst | change `name`, `threshold`, `watch_threshold`, `consecutive`, `action` or `is_active` |
| `DELETE /triggers/{id}` | analyst | delete one |

### Feedback on forecasts

Users say whether a published forecast was right. Each answer keeps a copy of the
forecast (country, commodity, months, model version, median, spike probability), so it
still makes sense after the forecast is replaced. Comments should hold no personal data.

| Method and path | Role | Does |
|---|---|---|
| `POST /feedback` | viewer | `forecast_id`, `verdict` (`useful`, `too_high`, `too_low`, `missing_context`, `data_problem`) and an optional `comment` (≤ 1,000 characters) |
| `GET /feedback?iso3=&commodity=&include_resolved=` | analyst | newest first (up to 200), with a count per verdict and the number still open |
| `PATCH /feedback/{id}` | analyst | `resolved`: mark it dealt with or reopen it (audited) |

### Alerts

| Method and path | Role | Does |
|---|---|---|
| `GET /alert-rules` | analyst | your rules |
| `POST /alert-rules` | analyst | creates a rule: `{"name", "iso3", "commodity", "threshold" (0–1), "horizon" (1 or 3), "is_active", "email"}`. An empty `iso3` or `commodity` means any. |
| `PATCH /alert-rules/{rule_id}` | analyst | changes your rule |
| `DELETE /alert-rules/{rule_id}` | analyst | deletes your rule |
| `GET /alerts?unread_only=&limit=&offset=` | analyst | your alert inbox |
| `POST /alerts/{alert_id}/read` | analyst | marks one alert read |
| `POST /alerts/read-all` | analyst | marks all your alerts read |

Rules are checked each time forecasts are published. An alert is raised when a
forecast's spike probability reaches the rule's threshold; with `email: true` it is also
emailed, if SMTP is configured.

### Administration

| Method and path | Role | Does |
|---|---|---|
| `GET /users?q=&limit=&offset=` | admin | lists users |
| `PATCH /users/{user_id}` | admin | `{"role", "is_active", "full_name"}`. Admins cannot demote or deactivate themselves. |
| `GET /audit-log?action=&limit=&offset=` | admin | the audit log, newest first |
| `POST /jobs/ingest` | admin | queues a data refresh on the worker (`202`) |
| `POST /jobs/retrain` | admin | queues features, training, back-test and publication; optional `{"trials"}` for Optuna (0–200) (`202`) |
| `GET /jobs` | admin | recent jobs |
| `GET /jobs/{job_id}` | admin | one job's state and progress |

## Example: sign in and fetch a forecast with curl

```bash
curl -s -c jar -H 'Content-Type: application/json' -d '{"email":"viewer@foodguard.local","password":"change-me-viewer"}' http://localhost:8000/api/v1/auth/login
```

```bash
curl -s -b jar http://localhost:8000/api/v1/forecasts/BGD/rice
```

A state-changing call also sends the CSRF token from the jar:

```bash
curl -s -b jar -c jar -X POST -H "X-CSRF-Token: $(awk '$6=="fg_csrf"{print $7}' jar)" http://localhost:8000/api/v1/auth/refresh
```
