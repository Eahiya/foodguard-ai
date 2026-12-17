# Model card: FoodGuard AI price forecasts and spike risk

A summary of what the models do, what they are for, how they were checked and where
they fall short. Read it before you act on a forecast. Design decisions and their
reasons are in [`PLAN.md`](PLAN.md), the features in [`FEATURES.md`](FEATURES.md), and
the data sources and their licences in [`DATA_SOURCES.md`](DATA_SOURCES.md).

| | |
|---|---|
| Developed by | Team 12, B.E. CSE (AI & ML), Sri Krishna College of Technology, Coimbatore (research prototype) |
| Model family | gradient-boosted trees (LightGBM), with baselines; one model set per published version |
| Versions | each training run is a version (for example `20261216T095231Z-demo-61c4369e`: time, mode and data hash), logged to MLflow with its data hash, settings and metrics; an admin promotes one to active |
| Licence of outputs | forecasts are derived from the sources' data; their licences and attributions apply (About page, PDF briefs) |
| Contact | the repository's issue tracker |

## What the models do

For each country and staple commodity (rice, wheat, maize, vegetable oil) with enough
price history, at each month's latest data:

1. **Price forecast, 1 and 3 months ahead.** The median (p50) and an 80% interval
   (p10 to p90) of the national retail price. The point model is LightGBM on the change
   in log price, pooled across countries and commodities. The interval comes from
   LightGBM quantile models with a conformal correction, fitted on recent held-back
   months.
2. **Spike risk.** The calibrated probability that the ALPS indicator (WFP's Alert for
   Price Spikes) reaches **Alert or Crisis** in any of the next 3 months. It uses a
   LightGBM classifier, calibrated with Platt scaling (or isotonic regression once there
   are at least 200 calibration positives).
3. **Anomaly flag.** The latest price is unusual for the season (STL residual, robust z
   ≥ 3), or the driver combination is unusual (Isolation Forest).
4. **Explanation.** Exact SHAP values (TreeExplainer) for each forecast, grouped into
   driver families (price momentum, seasonality, international prices, fuel, exchange
   rate, weather, conflict, structural, data quality; country and commodity identity form
   their own group), and a short template narrative. The narrative states only what the
   inputs show. It says they are associations, not proven causes, and no language model
   writes it.

**Inputs** (every one lagged by its real publication delay, so no forecast uses data
that was not yet published; the full list with lags is in [`FEATURES.md`](FEATURES.md)):
past prices, price momentum and the current ALPS value; world prices of the commodity,
urea and the FAO Food Price Index (World Bank Pink Sheet, FAO); Brent crude; changes in
the exchange rate; rainfall and temperature anomalies (ERA5, or Open-Meteo as a
fallback); conflict events and fatalities (ACLED); import dependency (FAOSTAT, with a
2-year lag); calendar, crop-season and lean-season indicators; and data-quality inputs
(number of reporting markets, whether this month was filled in). Indigenous Knowledge Systems
notes are shown as context only and are **never** a model input.

## Intended use

- **Research and early-warning support, with a human in the loop.** The forecasts are
  one input for analysts at governments, NGOs and humanitarian agencies. These analysts
  compare the forecasts with FAO GIEWS, WFP VAM, FEWS NET and local knowledge before
  acting. FoodGuard AI **complements** that monitoring; it does not replace it.
- **Prioritising attention:** which countries and commodities to look at first, and
  which drivers to check.
- **Scenario exploration:** the what-if tool shows how the model's output responds to a
  driver shock. That is a property of the model, not a causal prediction.
- **Teaching and research** on food price forecasting, evaluation without leakage, and
  calibration.

## Not for

- **Automated decisions about individuals or households**, such as eligibility for aid,
  targeting, credit or insurance. The models know nothing about individuals and must
  never be used to decide anything about them.
- **Automated decisions of any kind without human review**, including releasing funds
  or stocks or triggering an intervention on a threshold alone.
- **Trading or speculation** on food commodities.
- **Sub-national or market-level conclusions.** Forecasts are for national medians
  across markets. Prices in a given market or district can move very differently.
- **Countries, commodities or periods outside the training data**, and any data
  shown with the "synthetic" label (Demo Mode).

## How it was evaluated

The evaluation uses a rolling-origin back-test. Origins come every 6 months from
January 2015, with a 3-month gap between the training data and each origin, so every
training target was already known at that origin. The last 24 months are a hold-out set,
never used for tuning or model choice.

Point forecasts are compared with a seasonal-naive baseline, Elastic Net, Random Forest
and XGBoost on MASE, MAE, RMSE, MAPE and sMAPE. Intervals are checked for coverage and
width. Spike risk is checked on ROC-AUC, PR-AUC, the Brier score (before and after
calibration), reliability, and early-warning lead time. Leakage tests check that no
feature uses information from after its forecast origin.

The back-test also produces a **crisis replay** (`ml/foodguard_ml/evaluation/replay.py`,
the Replay page). A spike episode starts in the month the ALPS band reaches Alert or
Crisis after a month below Alert. The episode counts as *warned* if the out-of-sample
spike probability was at least the warning threshold (0.5) one, two or three months
before it began; the earliest such month gives the lead time. Episodes whose three
preceding months were not all scored are left out. On real data, episodes are matched
against a short, hand-written list of well-known market shocks (for example the 2022
Ukraine war and the 2023 Indian rice export ban), for context only. These are
pseudo-out-of-sample results, not a record of warnings actually issued.

- **Real data:** [`EVALUATION.md`](EVALUATION.md), 57 WFP series in 20 countries
  (December 2026 run). On the 2025–2026 hold-out, the published p50 beats the seasonal
  naive baseline: MASE 0.61 against 0.88 at 1 month and 0.65 against 0.95 at 3 months
  (MAPE 4.6% and 8.4%). The 80% intervals covered 85% and 87% of outcomes, a little wide.
  Spike risk: ROC-AUC 0.93, PR-AUC 0.83. 56% of Alert/Crisis episodes had a probability of
  0.5 or more in the 3 months before they began. Elastic Net is a strong baseline and is
  close behind. These are back-test numbers; the live track record is the real test.
- **Data fixes count.** Drift monitoring showed that weather inputs were missing and the
  world-price inputs stopped at 2024-12. With both fixed, the 1-month MASE fell from 0.82
  to 0.61, and the intervals narrowed (1-month width from 19.5% to 13.9% of price) while
  coverage moved closer to 80%.
- **Tried and not kept: export-ban features.** Features from a cited table of five large
  export bans (Russia 2010, Indonesia 2022, India 2022 and 2023) changed hold-out MASE
  from 0.61 to 0.63 at 1 month and from 0.65 to 0.64 at 3 months: no clear gain, so they
  are not in the model. Five events are too few to learn from.
- **Demo Mode:** [`EVALUATION_DEMO.md`](EVALUATION_DEMO.md) shows that the evaluation
  machinery works end to end on synthetic data. Its numbers say **nothing** about
  real-world accuracy.

### Live track record

Back-test results are evidence, not proof. Every published forecast is therefore kept
in an append-only archive (`forecast_archive`) and scored on the Track record page once
the price for its target month is observed: interval coverage, mean absolute error, how
often the median beats "the price stays the same", and the spike Brier score, each next
to its back-test value. Filled-in prices are never used for scoring. A live coverage far
below 80%, or errors well above the back-test, is a sign of drift and a reason to
retrain or to distrust the forecasts. Few forecasts have matured early on, so the live
figures start noisy.

## Known limitations

- **Data gaps.** Many price series have missing months. Gaps of up to 2 months are
  filled forward and flagged. Longer gaps stay empty, and a series is modelled only with
  at least 60 months of history and at most 20% missing. Series near that limit give
  wider intervals and less reliable spike risk.
- **Reporting lags.** Prices, exchange rates, conflict data and especially structural
  indicators are published weeks to years late. A forecast can only use what was
  published at its origin. A shock that has started but not yet been reported is
  invisible to it. The "data as of" date on each forecast says how old its newest price
  is.
- **Countries with sparse markets.** National prices are medians across the reporting
  markets. Where only one or two markets report, the national series is noisy and can
  jump when a market starts or stops reporting.
- **Weather proxy.** Without ERA5 access, weather comes from Open-Meteo at the capital
  city, which can be far from the growing areas.
- **Rare events.** Spikes, and Crisis-level spikes above all, are rare. Probability
  calibration and early warning are measured on few episodes, and an event unlike any in
  the training data (a new war, a sudden export ban) can be missed entirely.
- **ALPS thresholds.** The ALPS settings (0.25 / 1 / 2, with a 60-month trend) follow
  the project specification. They have not yet been checked against the current WFP
  guidance note.
- **The 0.5 spike threshold** used for alerts and early-warning statistics is a
  placeholder until users choose a precision and recall trade-off on real data.
- **Associations, not causes.** SHAP values and narratives describe what the model used.
  The what-if tool shifts inputs as if a shock happened last month and holds the rest
  fixed, which real economies do not do.
- **Drift.** Relationships change, for example after a currency regime or subsidy
  changes. Models are retrained quarterly, and a new version goes live only after an
  admin compares its metrics with the active one. The Models page also shows **data
  drift**: the population stability index of each input over the last 12 months against
  all earlier months (PSI 0.1 to 0.25 is a moderate shift, above 0.25 a major one), and
  flags any source that has stopped arriving.

## Fairness and coverage

Forecasts are not equally good everywhere. **Data-poor countries**, with short or
patchy price histories and few reporting markets, are often the most food-insecure.
They are also the ones likely to get **less accurate forecasts**, wider intervals and
less reliable spike risk. A single confident-looking number would hide this. So the app
**always** shows two things next to a forecast, and so do the PDF briefs:

- **Confidence:** the 80% interval, never the median alone, and the calibrated spike
  probability with its ALPS band.
- **Coverage:** how many months of real prices stand behind the series, since when, and
  what share is missing or filled in. Each series is rated *good*, *fair* or *thin*.
  *Fair* is the modelling minimum (60 months, at most 20% missing); *good* means at least
  120 months and at most 5% missing. This is a display convention, not a statistical
  guarantee.

Users should give less weight to forecasts with *thin* or *fair* coverage, and should
never read a missing forecast as "no risk". Countries without enough data are not
forecast at all. The Data page lists them, so their absence is visible rather than
silent. The real-data evaluation report breaks errors down by country so that gaps in
accuracy can be seen, and it must be read before the system is used for a new region.

## Ethical considerations

- The system processes no personal data beyond user accounts. Inputs are public,
  aggregated national statistics.
- Forecasts of price spikes can be sensitive. Publishing them widely could, in
  principle, feed speculation or panic buying. The app is meant for analysts, not for
  public broadcast: everything except the landing and About pages needs an account.
- Every page of the app carries the disclaimer that FoodGuard AI complements, and does
  not replace, FAO and WFP monitoring. Every PDF brief says forecasts are decision
  support, not certainty.
- Synthetic (Demo Mode) data is labelled as such everywhere it appears: the UI, the
  API (`is_demo`), PDFs, exports and evaluation reports.

## Reproducing a version

```bash
make pipeline
```

Each version records the seed (42), the feature set, the data hash, the tuned settings
and the metrics in MLflow and in the `model_versions` table. The same data and settings
reproduce the same model.
