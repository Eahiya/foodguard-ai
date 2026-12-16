# Evaluation report (Demo Mode)

> [!WARNING]
> **SYNTHETIC DATA. These numbers say nothing about real-world accuracy.**
> This report was produced in Demo Mode from generated prices and drivers
> (`foodguard_ml.demo`). It shows that the evaluation machinery works end to
> end. The real report is `docs/EVALUATION.md`, written by
> `python -m foodguard_ml.pipeline --real evaluate`.

Generated 2026-12-16 06:47 UTC by `python -m foodguard_ml.pipeline --demo evaluate`. Do not edit by hand.

## Summary

- **1-month price forecast** (LightGBM, global, hold-out): MASE 0.77 vs 1.03 for seasonal naive; MAPE 3.6% vs 4.9%.
- **3-month price forecast** (LightGBM, global, hold-out): MASE 0.73 vs 1.07 for seasonal naive; MAPE 6.1% vs 8.8%.
- **80% interval, 1-month**: covered 80.0% of hold-out outcomes; mean width 12.2% of price.
- **80% interval, 3-month**: covered 78.3% of hold-out outcomes; mean width 19.2% of price.
- **Spike risk** (hold-out): ROC-AUC 0.75, PR-AUC 0.63 (base rate 0.26); Brier 0.150 after calibration vs 0.161 before.
- **Early warning**: 67 of 191 Alert/Crisis episodes (35%) had a spike probability ≥ 0.5 in the 3 months before they began; median lead 3 months.
- **Model choice**: lowest mean back-test MASE: LightGBM, global. The published p50 is the LightGBM, global forecast; p10 and p90 come from the LightGBM quantile models with the conformal correction, widened where needed so that p10 ≤ p50 ≤ p90 (widening can only raise the coverage reported below).

## Set-up

- Rolling origin: 20 folds, origins every 6 months from 2015-01; each fold trains on rows dated up to 3 months before its origin, so every training target was known at the origin.
- Hold-out: 2024-12 to 2026-11 (24 months), never used for tuning or model choice.
- Calibration: the last 12 months of each training window fit the conformal interval correction and the spike-probability calibration (isotonic with ≥ 200 positives, else Platt). Methods used per fold: {'platt': 21}.
- Tuning: Optuna TPE, 20 trials, on pre-hold-out rows only (validation 2023-10..2024-09). Best LightGBM settings: `{"num_leaves": 62, "learning_rate": 0.0121, "n_estimators": 450, "min_child_samples": 34, "colsample_bytree": 0.624, "subsample": 0.944, "reg_lambda": 0.152}`.
- Seed 42; feature set `v1`; data hash `61c4369e97a6b554…`. Fit time (s): `{"tuning": 25.5, "seasonal_naive": 0.0, "elastic_net": 8.1, "random_forest": 64.2, "xgboost": 36.8, "lightgbm": 99.1, "lightgbm_per_commodity": 80.4, "lightgbm_quantile": 127.3, "spike_classifier": 10.5}`.

## Price forecasts

Errors are on the log price (MAE 0.05 ≈ 5%) and in price units (MAPE, sMAPE). MASE divides each error by the seasonal-naive in-sample error of the same series on the fold's training rows: below 1 beats the baseline.

### Rolling back-test (all folds before the hold-out), 1-month horizon

| Model | Rows | MAE (log) | RMSE (log) | MAPE % | sMAPE % | MASE |
|---|---|---|---|---|---|---|
| LightGBM, global | 2,751 | 0.039 | 0.052 | 3.85 | 3.86 | 0.846 |
| Random Forest (baseline) | 2,751 | 0.039 | 0.053 | 3.90 | 3.91 | 0.858 |
| Elastic Net (baseline) | 2,751 | 0.039 | 0.054 | 3.91 | 3.93 | 0.863 |
| LightGBM quantile p50 | 2,751 | 0.039 | 0.054 | 3.92 | 3.94 | 0.864 |
| XGBoost | 2,751 | 0.040 | 0.054 | 3.97 | 3.98 | 0.872 |
| LightGBM, one per commodity | 2,751 | 0.041 | 0.055 | 4.07 | 4.10 | 0.897 |
| Seasonal naive (baseline) | 2,751 | 0.049 | 0.066 | 4.93 | 4.92 | 1.068 |

### Rolling back-test (all folds before the hold-out), 3-month horizon

| Model | Rows | MAE (log) | RMSE (log) | MAPE % | sMAPE % | MASE |
|---|---|---|---|---|---|---|
| Elastic Net (baseline) | 2,752 | 0.063 | 0.084 | 6.26 | 6.30 | 0.815 |
| LightGBM, global | 2,752 | 0.064 | 0.085 | 6.36 | 6.37 | 0.826 |
| Random Forest (baseline) | 2,752 | 0.064 | 0.085 | 6.42 | 6.43 | 0.832 |
| LightGBM quantile p50 | 2,752 | 0.065 | 0.085 | 6.45 | 6.47 | 0.838 |
| XGBoost | 2,752 | 0.065 | 0.086 | 6.50 | 6.49 | 0.840 |
| LightGBM, one per commodity | 2,752 | 0.067 | 0.089 | 6.71 | 6.72 | 0.868 |
| Seasonal naive (baseline) | 2,752 | 0.086 | 0.114 | 8.70 | 8.63 | 1.115 |

### Hold-out, 1-month horizon

| Model | Rows | MAE (log) | RMSE (log) | MAPE % | sMAPE % | MASE |
|---|---|---|---|---|---|---|
| XGBoost | 536 | 0.036 | 0.050 | 3.64 | 3.63 | 0.767 |
| LightGBM, global | 536 | 0.036 | 0.050 | 3.65 | 3.65 | 0.769 |
| Random Forest (baseline) | 536 | 0.037 | 0.051 | 3.73 | 3.72 | 0.788 |
| LightGBM quantile p50 | 536 | 0.038 | 0.052 | 3.74 | 3.75 | 0.791 |
| LightGBM, one per commodity | 536 | 0.038 | 0.053 | 3.85 | 3.84 | 0.816 |
| Elastic Net (baseline) | 536 | 0.039 | 0.054 | 3.90 | 3.90 | 0.823 |
| Seasonal naive (baseline) | 536 | 0.048 | 0.067 | 4.87 | 4.84 | 1.032 |

### Hold-out, 3-month horizon

| Model | Rows | MAE (log) | RMSE (log) | MAPE % | sMAPE % | MASE |
|---|---|---|---|---|---|---|
| LightGBM quantile p50 | 488 | 0.060 | 0.084 | 6.06 | 6.00 | 0.725 |
| LightGBM, global | 488 | 0.060 | 0.083 | 6.09 | 6.02 | 0.731 |
| Random Forest (baseline) | 488 | 0.061 | 0.085 | 6.19 | 6.12 | 0.740 |
| XGBoost | 488 | 0.061 | 0.085 | 6.22 | 6.13 | 0.743 |
| Elastic Net (baseline) | 488 | 0.062 | 0.086 | 6.21 | 6.20 | 0.749 |
| LightGBM, one per commodity | 488 | 0.065 | 0.088 | 6.55 | 6.45 | 0.782 |
| Seasonal naive (baseline) | 488 | 0.088 | 0.119 | 8.85 | 8.74 | 1.073 |

### Prediction intervals (80%, p10–p90)

| Split | Horizon | Coverage % | Mean width, % of price |
|---|---|---|---|
| backtest | 1 m | 80.0 | 12.4 |
| backtest | 3 m | 79.0 | 20.8 |
| holdout | 1 m | 80.0 | 12.2 |
| holdout | 3 m | 78.3 | 19.2 |

Target coverage is 80%. The interval is the LightGBM 10th–90th quantile range widened or narrowed by the conformal (CQR) correction.

## MASE by commodity (all out-of-sample months)

**1-month horizon**

|  | Rows | Seasonal naive (baseline) | Elastic Net (baseline) | LightGBM, global | LightGBM, one per commodity |
|---|---|---|---|---|---|
| maize | 820 | 1.156 | 0.940 | 0.894 | 0.936 |
| rice | 822 | 1.012 | 0.826 | 0.798 | 0.838 |
| vegetable_oil | 820 | 1.059 | 0.811 | 0.807 | 0.855 |
| wheat | 825 | 1.021 | 0.848 | 0.836 | 0.906 |

**3-month horizon**

|  | Rows | Seasonal naive (baseline) | Elastic Net (baseline) | LightGBM, global | LightGBM, one per commodity |
|---|---|---|---|---|---|
| maize | 808 | 1.245 | 0.854 | 0.858 | 0.890 |
| rice | 811 | 1.069 | 0.788 | 0.810 | 0.822 |
| vegetable_oil | 808 | 1.113 | 0.820 | 0.815 | 0.885 |
| wheat | 813 | 1.008 | 0.758 | 0.762 | 0.824 |

## MASE by country (all out-of-sample months)

**1-month horizon**

|  | Rows | Seasonal naive (baseline) | Elastic Net (baseline) | LightGBM, global | LightGBM, one per commodity |
|---|---|---|---|---|---|
| BGD | 552 | 1.011 | 0.835 | 0.810 | 0.871 |
| ETH | 544 | 1.085 | 0.838 | 0.825 | 0.881 |
| IND | 546 | 0.991 | 0.768 | 0.757 | 0.794 |
| KEN | 547 | 1.049 | 0.824 | 0.826 | 0.848 |
| NGA | 551 | 1.129 | 0.910 | 0.870 | 0.940 |
| PAK | 547 | 1.105 | 0.962 | 0.914 | 0.969 |

**3-month horizon**

|  | Rows | Seasonal naive (baseline) | Elastic Net (baseline) | LightGBM, global | LightGBM, one per commodity |
|---|---|---|---|---|---|
| BGD | 544 | 1.045 | 0.741 | 0.749 | 0.792 |
| ETH | 536 | 1.116 | 0.794 | 0.774 | 0.858 |
| IND | 538 | 1.040 | 0.759 | 0.764 | 0.787 |
| KEN | 539 | 1.137 | 0.832 | 0.855 | 0.872 |
| NGA | 543 | 1.179 | 0.865 | 0.891 | 0.920 |
| PAK | 540 | 1.132 | 0.837 | 0.834 | 0.903 |

Global vs per-commodity: the pooled LightGBM's mean back-test MASE is 0.836 against 0.883 for one model per commodity, so pooling does better.

## Error over time

![Error by fold](img/evaluation_demo_error_over_time.png)

| Fold | Origin | MAE Seasonal naive (baseline) | MAE LightGBM, global |
|---|---|---|---|
| 1 | 2015-01 | 0.084 | 0.056 |
| 2 | 2015-07 | 0.083 | 0.064 |
| 3 | 2016-01 | 0.073 | 0.059 |
| 4 | 2016-07 | 0.079 | 0.080 |
| 5 | 2017-01 | 0.070 | 0.061 |
| 6 | 2017-07 | 0.085 | 0.069 |
| 7 | 2018-01 | 0.089 | 0.068 |
| 8 | 2018-07 | 0.085 | 0.059 |
| 9 | 2019-01 | 0.096 | 0.066 |
| 10 | 2019-07 | 0.078 | 0.053 |
| 11 | 2020-01 | 0.082 | 0.056 |
| 12 | 2020-07 | 0.072 | 0.050 |
| 13 | 2021-01 | 0.086 | 0.066 |
| 14 | 2021-07 | 0.086 | 0.065 |
| 15 | 2022-01 | 0.120 | 0.087 |
| 16 | 2022-07 | 0.098 | 0.076 |
| 17 | 2023-01 | 0.109 | 0.069 |
| 18 | 2023-07 | 0.086 | 0.049 |
| 19 | 2024-01 | 0.093 | 0.062 |
| 20 | 2024-07 | 0.072 | 0.058 |
| 21 | 2024-12 | 0.088 | 0.060 |

(3-month horizon, log scale.)

## Spike risk (Alert or Crisis within 3 months)

| Split | Rows | Base rate | ROC-AUC | PR-AUC | Brier before | Brier after | Precision @0.5 | Recall @0.5 |
|---|---|---|---|---|---|---|---|---|
| backtest | 2,640 | 0.36 | 0.766 | 0.685 | 0.200 | 0.178 | 0.72 | 0.46 |
| holdout | 481 | 0.26 | 0.753 | 0.630 | 0.161 | 0.150 | 0.77 | 0.39 |

![Reliability](img/evaluation_demo_reliability.png)

**Lead time.** An episode starts in the first month a series reaches Alert or Crisis. It counts as warned *k* months ahead if the forecast made *k* months earlier (k = 1–3) gave a probability at or above the threshold; *k* is the earliest such month.

| Lead | Episodes |
|---|---|
| not warned | 124 |
| 1 month | 13 |
| 2 months | 13 |
| 3 months | 41 |

## Per series, hold-out (LightGBM, global)

Price-unit errors are in each country's local currency per kg (or per litre), so compare them with the mean price, not across countries.

**1-month horizon**

| Country | Commodity | Rows | Mean price | MAE | RMSE | MAE (log) |
|---|---|---|---|---|---|---|
| BGD | maize | 21 | 54.32 | 1.57 | 2.03 | 0.028 |
| BGD | rice | 23 | 76.42 | 2.42 | 2.95 | 0.031 |
| BGD | vegetable_oil | 22 | 270.67 | 10.30 | 14.12 | 0.038 |
| BGD | wheat | 22 | 75.81 | 2.16 | 2.54 | 0.028 |
| ETH | maize | 23 | 28.13 | 1.24 | 1.59 | 0.045 |
| ETH | rice | 23 | 255.63 | 5.86 | 6.91 | 0.023 |
| ETH | vegetable_oil | 21 | 474.14 | 31.44 | 39.53 | 0.067 |
| ETH | wheat | 21 | 65.52 | 2.15 | 2.48 | 0.033 |
| IND | maize | 23 | 35.69 | 0.97 | 1.29 | 0.027 |
| IND | rice | 22 | 64.09 | 1.65 | 2.22 | 0.026 |
| IND | vegetable_oil | 22 | 242.08 | 10.48 | 13.07 | 0.044 |
| IND | wheat | 22 | 47.01 | 1.15 | 1.42 | 0.025 |
| KEN | maize | 23 | 76.08 | 2.22 | 2.63 | 0.030 |
| KEN | rice | 23 | 302.75 | 9.26 | 11.73 | 0.031 |
| KEN | vegetable_oil | 21 | 523.22 | 27.11 | 35.68 | 0.053 |
| KEN | wheat | 23 | 164.73 | 6.02 | 7.02 | 0.037 |
| NGA | maize | 22 | 372.88 | 8.73 | 9.85 | 0.024 |
| NGA | rice | 23 | 1450.17 | 40.39 | 75.54 | 0.027 |
| NGA | vegetable_oil | 23 | 3387.09 | 131.99 | 164.54 | 0.039 |
| NGA | wheat | 23 | 2024.47 | 119.15 | 185.21 | 0.058 |
| PAK | maize | 23 | 81.47 | 4.55 | 6.02 | 0.054 |
| PAK | rice | 22 | 171.76 | 5.79 | 7.18 | 0.033 |
| PAK | vegetable_oil | 23 | 698.08 | 35.60 | 45.58 | 0.052 |
| PAK | wheat | 22 | 110.34 | 2.67 | 3.45 | 0.024 |

**3-month horizon**

| Country | Commodity | Rows | Mean price | MAE | RMSE | MAE (log) |
|---|---|---|---|---|---|---|
| BGD | maize | 19 | 54.20 | 2.19 | 3.06 | 0.040 |
| BGD | rice | 21 | 77.14 | 2.83 | 3.65 | 0.036 |
| BGD | vegetable_oil | 20 | 271.45 | 11.26 | 15.70 | 0.042 |
| BGD | wheat | 20 | 75.96 | 4.00 | 4.69 | 0.052 |
| ETH | maize | 21 | 28.32 | 1.92 | 2.73 | 0.070 |
| ETH | rice | 21 | 257.63 | 8.16 | 9.92 | 0.032 |
| ETH | vegetable_oil | 19 | 476.23 | 35.42 | 41.42 | 0.076 |
| ETH | wheat | 19 | 66.08 | 2.98 | 3.57 | 0.045 |
| IND | maize | 21 | 36.00 | 1.78 | 2.19 | 0.049 |
| IND | rice | 20 | 64.81 | 2.81 | 3.64 | 0.044 |
| IND | vegetable_oil | 20 | 242.55 | 15.57 | 20.23 | 0.064 |
| IND | wheat | 20 | 47.68 | 1.71 | 2.11 | 0.037 |
| KEN | maize | 21 | 74.93 | 4.07 | 5.41 | 0.053 |
| KEN | rice | 21 | 305.65 | 21.82 | 24.03 | 0.071 |
| KEN | vegetable_oil | 19 | 522.41 | 42.85 | 55.35 | 0.082 |
| KEN | wheat | 21 | 164.87 | 8.39 | 11.71 | 0.051 |
| NGA | maize | 20 | 375.76 | 8.20 | 9.19 | 0.022 |
| NGA | rice | 21 | 1472.12 | 90.00 | 128.58 | 0.060 |
| NGA | vegetable_oil | 21 | 3406.51 | 266.65 | 319.30 | 0.077 |
| NGA | wheat | 21 | 2063.76 | 273.67 | 349.42 | 0.129 |
| PAK | maize | 21 | 82.22 | 10.17 | 13.14 | 0.122 |
| PAK | rice | 20 | 173.24 | 9.67 | 11.32 | 0.055 |
| PAK | vegetable_oil | 21 | 701.33 | 61.65 | 72.42 | 0.087 |
| PAK | wheat | 20 | 111.22 | 5.03 | 5.77 | 0.045 |

## Reproduce

```bash
python -m foodguard_ml.pipeline --demo build
python -m foodguard_ml.pipeline --demo evaluate
```

Every run is logged to MLflow (`MLFLOW_TRACKING_URI`, default `ml/mlruns`) with its settings, seed, data hash and full metrics, and saved under `ml/artefacts/evaluation/`.
