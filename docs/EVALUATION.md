# Evaluation report

Generated 2026-12-17 05:00 UTC by `python -m foodguard_ml.pipeline --real evaluate`. Do not edit by hand.

## Summary

- **1-month price forecast** (LightGBM, global, hold-out): MASE 0.61 vs 0.88 for seasonal naive; MAPE 4.6% vs 6.8%.
- **3-month price forecast** (LightGBM, global, hold-out): MASE 0.65 vs 0.95 for seasonal naive; MAPE 8.4% vs 13.5%.
- **80% interval, 1-month**: covered 84.6% of hold-out outcomes; mean width 13.9% of price.
- **80% interval, 3-month**: covered 87.4% of hold-out outcomes; mean width 29.4% of price.
- **Spike risk** (hold-out): ROC-AUC 0.93, PR-AUC 0.83 (base rate 0.20); Brier 0.077 after calibration vs 0.074 before.
- **Early warning**: 157 of 279 Alert/Crisis episodes (56%) had a spike probability ≥ 0.5 in the 3 months before they began; median lead 3 months.
- **Model choice**: lowest mean back-test MASE: Elastic Net (baseline). The published p50 is the LightGBM, global forecast; p10 and p90 come from the LightGBM quantile models with the conformal correction, widened where needed so that p10 ≤ p50 ≤ p90 (widening can only raise the coverage reported below).

## Set-up

- Rolling origin: 20 folds, origins every 6 months from 2015-01; each fold trains on rows dated up to 3 months before its origin, so every training target was known at the origin.
- Hold-out: 2025-01 to 2026-12 (24 months), never used for tuning or model choice.
- Calibration: the last 12 months of each training window fit the conformal interval correction and the spike-probability calibration (isotonic with ≥ 200 positives, else Platt). Methods used per fold: {'platt': 11, 'isotonic': 10}.
- Tuning: Optuna TPE, 0 trials, on pre-hold-out rows only (validation –). Best LightGBM settings: `defaults`.
- Seed 42; feature set `v1`; data hash `0acaf6d1e18d4988…`. Fit time (s): `{"tuning": 0.0, "seasonal_naive": 0.1, "elastic_net": 19.7, "random_forest": 448.9, "xgboost": 135.4, "lightgbm": 305.0, "lightgbm_per_commodity": 378.4, "lightgbm_quantile": 126.5, "spike_classifier": 22.0}`.

## Price forecasts

Errors are on the log price (MAE 0.05 ≈ 5%) and in price units (MAPE, sMAPE). MASE divides each error by the seasonal-naive in-sample error of the same series on the fold's training rows: below 1 beats the baseline.

### Rolling back-test (all folds before the hold-out), 1-month horizon

| Model | Rows | MAE (log) | RMSE (log) | MAPE % | sMAPE % | MASE |
|---|---|---|---|---|---|---|
| LightGBM quantile p50 | 5,514 | 0.046 | 0.093 | 4.63 | 4.58 | 0.677 |
| Elastic Net (baseline) | 5,514 | 0.047 | 0.094 | 4.67 | 4.62 | 0.687 |
| Random Forest (baseline) | 5,514 | 0.049 | 0.096 | 4.89 | 4.83 | 0.709 |
| XGBoost | 5,514 | 0.051 | 0.099 | 5.04 | 5.01 | 0.736 |
| LightGBM, global | 5,514 | 0.051 | 0.098 | 5.10 | 5.08 | 0.741 |
| LightGBM, one per commodity | 5,514 | 0.054 | 0.099 | 5.34 | 5.33 | 0.814 |
| Seasonal naive (baseline) | 5,514 | 0.066 | 0.123 | 6.74 | 6.48 | 0.937 |

### Rolling back-test (all folds before the hold-out), 3-month horizon

| Model | Rows | MAE (log) | RMSE (log) | MAPE % | sMAPE % | MASE |
|---|---|---|---|---|---|---|
| Elastic Net (baseline) | 5,473 | 0.090 | 0.149 | 8.91 | 8.94 | 0.753 |
| LightGBM quantile p50 | 5,473 | 0.090 | 0.148 | 8.90 | 8.96 | 0.756 |
| XGBoost | 5,473 | 0.093 | 0.150 | 9.17 | 9.23 | 0.769 |
| Random Forest (baseline) | 5,473 | 0.093 | 0.151 | 9.17 | 9.23 | 0.778 |
| LightGBM, global | 5,473 | 0.095 | 0.154 | 9.35 | 9.42 | 0.786 |
| LightGBM, one per commodity | 5,473 | 0.098 | 0.155 | 9.56 | 9.74 | 0.840 |
| Seasonal naive (baseline) | 5,473 | 0.117 | 0.187 | 11.92 | 11.54 | 0.950 |

### Hold-out, 1-month horizon

| Model | Rows | MAE (log) | RMSE (log) | MAPE % | sMAPE % | MASE |
|---|---|---|---|---|---|---|
| LightGBM quantile p50 | 844 | 0.040 | 0.076 | 4.10 | 4.03 | 0.539 |
| Elastic Net (baseline) | 844 | 0.041 | 0.077 | 4.12 | 4.05 | 0.553 |
| Random Forest (baseline) | 844 | 0.043 | 0.078 | 4.41 | 4.31 | 0.586 |
| XGBoost | 844 | 0.044 | 0.076 | 4.44 | 4.34 | 0.594 |
| LightGBM, global | 844 | 0.045 | 0.078 | 4.59 | 4.47 | 0.608 |
| LightGBM, one per commodity | 844 | 0.049 | 0.082 | 5.03 | 4.88 | 0.695 |
| Seasonal naive (baseline) | 844 | 0.066 | 0.116 | 6.82 | 6.53 | 0.877 |

### Hold-out, 3-month horizon

| Model | Rows | MAE (log) | RMSE (log) | MAPE % | sMAPE % | MASE |
|---|---|---|---|---|---|---|
| LightGBM quantile p50 | 762 | 0.072 | 0.111 | 7.38 | 7.17 | 0.588 |
| Elastic Net (baseline) | 762 | 0.074 | 0.114 | 7.57 | 7.40 | 0.612 |
| XGBoost | 762 | 0.078 | 0.115 | 8.09 | 7.73 | 0.631 |
| Random Forest (baseline) | 762 | 0.078 | 0.117 | 8.16 | 7.81 | 0.642 |
| LightGBM, global | 762 | 0.080 | 0.119 | 8.41 | 8.01 | 0.651 |
| LightGBM, one per commodity | 762 | 0.097 | 0.132 | 10.21 | 9.62 | 0.833 |
| Seasonal naive (baseline) | 762 | 0.122 | 0.198 | 13.54 | 12.04 | 0.947 |

### Prediction intervals (80%, p10–p90)

| Split | Horizon | Coverage % | Mean width, % of price |
|---|---|---|---|
| backtest | 1 m | 80.4 | 14.1 |
| backtest | 3 m | 80.4 | 27.8 |
| holdout | 1 m | 84.6 | 13.9 |
| holdout | 3 m | 87.4 | 29.4 |

Target coverage is 80%. The interval is the LightGBM 10th–90th quantile range widened or narrowed by the conformal (CQR) correction.

## MASE by commodity (all out-of-sample months)

**1-month horizon**

|  | Rows | Seasonal naive (baseline) | Elastic Net (baseline) | LightGBM, global | LightGBM, one per commodity |
|---|---|---|---|---|---|
| maize | 1,274 | 0.972 | 0.709 | 0.743 | 0.756 |
| rice | 2,057 | 0.791 | 0.560 | 0.609 | 0.649 |
| vegetable_oil | 1,753 | 1.122 | 0.816 | 0.905 | 1.055 |
| wheat | 1,274 | 0.856 | 0.613 | 0.650 | 0.747 |

**3-month horizon**

|  | Rows | Seasonal naive (baseline) | Elastic Net (baseline) | LightGBM, global | LightGBM, one per commodity |
|---|---|---|---|---|---|
| maize | 1,248 | 0.954 | 0.743 | 0.747 | 0.749 |
| rice | 2,016 | 0.790 | 0.600 | 0.651 | 0.683 |
| vegetable_oil | 1,722 | 1.156 | 0.919 | 0.951 | 1.102 |
| wheat | 1,249 | 0.937 | 0.708 | 0.747 | 0.842 |

## MASE by country (all out-of-sample months)

**1-month horizon**

|  | Rows | Seasonal naive (baseline) | Elastic Net (baseline) | LightGBM, global | LightGBM, one per commodity |
|---|---|---|---|---|---|
| AFG | 363 | 0.629 | 0.465 | 0.494 | 0.542 |
| BGD | 418 | 0.775 | 0.544 | 0.557 | 0.613 |
| ETH | 301 | 0.768 | 0.587 | 0.586 | 0.611 |
| IND | 416 | 0.654 | 0.453 | 0.501 | 0.547 |
| KEN | 217 | 1.031 | 0.699 | 0.707 | 0.754 |
| LKA | 205 | 0.805 | 0.670 | 0.666 | 0.730 |
| MLI | 414 | 1.393 | 1.031 | 1.114 | 1.206 |
| MMR | 278 | 0.802 | 0.537 | 0.581 | 0.618 |
| MWI | 157 | 0.814 | 0.656 | 0.743 | 0.750 |
| NER | 281 | 0.821 | 0.638 | 0.640 | 0.766 |
| NGA | 334 | 0.811 | 0.543 | 0.577 | 0.623 |
| NPL | 342 | 0.785 | 0.523 | 0.545 | 0.600 |
| PAK | 423 | 1.356 | 1.005 | 1.048 | 1.215 |
| PHL | 59 | 1.431 | 1.009 | 1.050 | 1.116 |
| RWA | 275 | 0.980 | 0.749 | 0.783 | 0.835 |
| SOM | 164 | 0.435 | 0.305 | 0.335 | 0.377 |
| SSD | 498 | 0.922 | 0.667 | 0.724 | 0.760 |
| TZA | 444 | 1.412 | 1.104 | 1.223 | 1.524 |
| UGA | 357 | 0.851 | 0.571 | 0.654 | 0.705 |
| YEM | 412 | 0.952 | 0.571 | 0.766 | 0.783 |

**3-month horizon**

|  | Rows | Seasonal naive (baseline) | Elastic Net (baseline) | LightGBM, global | LightGBM, one per commodity |
|---|---|---|---|---|---|
| AFG | 357 | 0.609 | 0.489 | 0.516 | 0.531 |
| BGD | 412 | 0.755 | 0.551 | 0.577 | 0.652 |
| ETH | 293 | 0.668 | 0.570 | 0.540 | 0.538 |
| IND | 409 | 0.740 | 0.575 | 0.594 | 0.731 |
| KEN | 212 | 0.942 | 0.677 | 0.659 | 0.654 |
| LKA | 199 | 0.817 | 0.707 | 0.698 | 0.746 |
| MLI | 408 | 1.141 | 0.952 | 1.027 | 1.082 |
| MMR | 274 | 0.884 | 0.669 | 0.705 | 0.761 |
| MWI | 151 | 0.725 | 0.650 | 0.691 | 0.619 |
| NER | 277 | 0.903 | 0.829 | 0.754 | 0.842 |
| NGA | 328 | 0.859 | 0.605 | 0.682 | 0.749 |
| NPL | 332 | 0.951 | 0.669 | 0.675 | 0.807 |
| PAK | 417 | 1.323 | 1.049 | 1.043 | 1.232 |
| PHL | 57 | 1.299 | 0.988 | 0.976 | 1.098 |
| RWA | 267 | 0.956 | 0.745 | 0.837 | 0.849 |
| SOM | 160 | 0.445 | 0.328 | 0.343 | 0.424 |
| SSD | 491 | 1.044 | 0.863 | 0.872 | 0.929 |
| TZA | 436 | 1.401 | 1.146 | 1.230 | 1.377 |
| UGA | 351 | 0.904 | 0.641 | 0.716 | 0.748 |
| YEM | 404 | 1.199 | 0.728 | 0.866 | 0.894 |

Global vs per-commodity: the pooled LightGBM's mean back-test MASE is 0.764 against 0.827 for one model per commodity, so pooling does better.

## Error over time

![Error by fold](img/evaluation_real_error_over_time.png)

| Fold | Origin | MAE Seasonal naive (baseline) | MAE LightGBM, global |
|---|---|---|---|
| 1 | 2015-01 | 0.111 | 0.094 |
| 2 | 2015-07 | 0.102 | 0.085 |
| 3 | 2016-01 | 0.114 | 0.109 |
| 4 | 2016-07 | 0.096 | 0.080 |
| 5 | 2017-01 | 0.125 | 0.090 |
| 6 | 2017-07 | 0.115 | 0.088 |
| 7 | 2018-01 | 0.095 | 0.064 |
| 8 | 2018-07 | 0.104 | 0.079 |
| 9 | 2019-01 | 0.091 | 0.070 |
| 10 | 2019-07 | 0.107 | 0.067 |
| 11 | 2020-01 | 0.118 | 0.106 |
| 12 | 2020-07 | 0.098 | 0.085 |
| 13 | 2021-01 | 0.128 | 0.097 |
| 14 | 2021-07 | 0.109 | 0.086 |
| 15 | 2022-01 | 0.151 | 0.161 |
| 16 | 2022-07 | 0.132 | 0.105 |
| 17 | 2023-01 | 0.156 | 0.121 |
| 18 | 2023-07 | 0.132 | 0.088 |
| 19 | 2024-01 | 0.153 | 0.149 |
| 20 | 2024-07 | 0.125 | 0.096 |
| 21 | 2025-01 | 0.122 | 0.080 |

(3-month horizon, log scale.)

## Spike risk (Alert or Crisis within 3 months)

| Split | Rows | Base rate | ROC-AUC | PR-AUC | Brier before | Brier after | Precision @0.5 | Recall @0.5 |
|---|---|---|---|---|---|---|---|---|
| backtest | 4,941 | 0.42 | 0.877 | 0.858 | 0.138 | 0.134 | 0.82 | 0.72 |
| holdout | 741 | 0.20 | 0.927 | 0.830 | 0.074 | 0.077 | 0.81 | 0.70 |

![Reliability](img/evaluation_real_reliability.png)

**Lead time.** An episode starts in the first month a series reaches Alert or Crisis. It counts as warned *k* months ahead if the forecast made *k* months earlier (k = 1–3) gave a probability at or above the threshold; *k* is the earliest such month.

| Lead | Episodes |
|---|---|
| not warned | 122 |
| 1 month | 35 |
| 2 months | 30 |
| 3 months | 92 |

## Per series, hold-out (LightGBM, global)

Price-unit errors are in each country's local currency per kg (or per litre), so compare them with the mean price, not across countries.

**1-month horizon**

| Country | Commodity | Rows | Mean price | MAE | RMSE | MAE (log) |
|---|---|---|---|---|---|---|
| AFG | rice | 23 | 60.15 | 1.60 | 2.11 | 0.026 |
| AFG | vegetable_oil | 23 | 107.25 | 3.04 | 3.94 | 0.028 |
| AFG | wheat | 23 | 26.29 | 0.56 | 0.80 | 0.021 |
| BGD | rice | 19 | 51.21 | 0.59 | 0.71 | 0.012 |
| BGD | vegetable_oil | 21 | 160.68 | 3.42 | 5.12 | 0.021 |
| BGD | wheat | 22 | 53.86 | 1.39 | 1.99 | 0.025 |
| ETH | rice | 22 | 136.61 | 5.34 | 6.61 | 0.039 |
| ETH | vegetable_oil | 22 | 373.84 | 29.86 | 43.65 | 0.085 |
| IND | rice | 21 | 41.28 | 0.19 | 0.22 | 0.005 |
| IND | vegetable_oil | 21 | 172.03 | 2.22 | 3.13 | 0.013 |
| IND | wheat | 21 | 32.24 | 0.29 | 0.36 | 0.009 |
| KEN | vegetable_oil | 22 | 280.49 | 9.76 | 13.68 | 0.035 |
| LKA | rice | 8 | 249.92 | 3.10 | 3.73 | 0.012 |
| MLI | maize | 20 | 239.41 | 9.25 | 11.67 | 0.038 |
| MLI | rice | 20 | 485.71 | 19.38 | 23.69 | 0.040 |
| MLI | vegetable_oil | 20 | 1065.68 | 87.67 | 124.96 | 0.079 |
| MLI | wheat | 20 | 541.75 | 79.44 | 158.67 | 0.126 |
| MMR | rice | 21 | 2215.80 | 77.01 | 96.16 | 0.035 |
| MMR | vegetable_oil | 21 | 8969.74 | 673.32 | 883.54 | 0.073 |
| MWI | maize | 18 | 1036.42 | 139.49 | 198.36 | 0.126 |
| NER | maize | 21 | 226.48 | 12.40 | 15.65 | 0.052 |
| NER | rice | 21 | 534.19 | 13.43 | 18.17 | 0.024 |
| NGA | vegetable_oil | 22 | 2593.41 | 150.41 | 188.27 | 0.057 |
| NPL | rice | 21 | 70.86 | 1.16 | 1.50 | 0.016 |
| NPL | vegetable_oil | 21 | 301.31 | 4.29 | 5.45 | 0.014 |
| NPL | wheat | 21 | 86.55 | 2.07 | 2.94 | 0.024 |
| PAK | rice | 21 | 157.30 | 4.48 | 7.08 | 0.028 |
| PAK | vegetable_oil | 21 | 594.12 | 15.07 | 17.00 | 0.025 |
| PAK | wheat | 21 | 110.95 | 5.58 | 8.56 | 0.054 |
| RWA | vegetable_oil | 16 | 3040.49 | 174.29 | 207.11 | 0.057 |
| SSD | maize | 22 | 4288.10 | 556.04 | 677.56 | 0.128 |
| SSD | rice | 22 | 10936.01 | 550.55 | 742.90 | 0.049 |
| SSD | vegetable_oil | 22 | 16944.98 | 907.11 | 1169.24 | 0.053 |
| SSD | wheat | 22 | 9236.37 | 549.92 | 718.38 | 0.056 |
| TZA | maize | 20 | 809.63 | 22.52 | 30.61 | 0.028 |
| TZA | rice | 20 | 2441.92 | 78.46 | 96.18 | 0.032 |
| UGA | maize | 21 | 2716.33 | 227.79 | 444.54 | 0.075 |
| UGA | vegetable_oil | 21 | 7806.36 | 161.56 | 216.21 | 0.020 |
| YEM | rice | 20 | 2557.98 | 141.52 | 239.25 | 0.054 |
| YEM | vegetable_oil | 20 | 2892.50 | 245.87 | 374.97 | 0.082 |
| YEM | wheat | 20 | 898.95 | 55.38 | 89.89 | 0.060 |

**3-month horizon**

| Country | Commodity | Rows | Mean price | MAE | RMSE | MAE (log) |
|---|---|---|---|---|---|---|
| AFG | rice | 21 | 60.62 | 3.49 | 4.64 | 0.059 |
| AFG | vegetable_oil | 21 | 107.39 | 6.97 | 8.61 | 0.064 |
| AFG | wheat | 21 | 26.41 | 1.42 | 1.67 | 0.053 |
| BGD | rice | 17 | 50.99 | 1.12 | 1.52 | 0.022 |
| BGD | vegetable_oil | 19 | 161.29 | 6.85 | 8.48 | 0.042 |
| BGD | wheat | 20 | 54.23 | 2.55 | 3.32 | 0.047 |
| ETH | rice | 20 | 137.65 | 10.47 | 12.29 | 0.075 |
| ETH | vegetable_oil | 20 | 381.22 | 41.93 | 62.61 | 0.111 |
| IND | rice | 19 | 41.29 | 0.50 | 0.68 | 0.012 |
| IND | vegetable_oil | 19 | 173.66 | 5.97 | 7.67 | 0.035 |
| IND | wheat | 19 | 32.13 | 0.76 | 0.86 | 0.024 |
| KEN | vegetable_oil | 20 | 278.54 | 17.69 | 21.48 | 0.064 |
| LKA | rice | 6 | 251.96 | 5.15 | 5.63 | 0.020 |
| MLI | maize | 18 | 238.23 | 17.37 | 21.02 | 0.071 |
| MLI | rice | 18 | 482.74 | 28.24 | 34.87 | 0.058 |
| MLI | vegetable_oil | 18 | 1069.17 | 129.15 | 149.54 | 0.117 |
| MLI | wheat | 18 | 546.39 | 87.18 | 146.66 | 0.142 |
| MMR | rice | 19 | 2229.67 | 169.09 | 209.28 | 0.076 |
| MMR | vegetable_oil | 19 | 8914.52 | 1329.20 | 1833.97 | 0.139 |
| MWI | maize | 16 | 1046.45 | 250.51 | 268.82 | 0.233 |
| NER | maize | 19 | 218.79 | 31.36 | 38.43 | 0.127 |
| NER | rice | 19 | 523.05 | 42.20 | 49.48 | 0.075 |
| NGA | vegetable_oil | 20 | 2608.42 | 199.24 | 246.76 | 0.075 |
| NPL | rice | 19 | 70.95 | 1.79 | 2.27 | 0.025 |
| NPL | vegetable_oil | 19 | 303.55 | 8.41 | 9.92 | 0.028 |
| NPL | wheat | 19 | 86.71 | 4.45 | 5.57 | 0.050 |
| PAK | rice | 19 | 156.07 | 4.27 | 6.27 | 0.027 |
| PAK | vegetable_oil | 19 | 595.01 | 13.87 | 18.26 | 0.023 |
| PAK | wheat | 19 | 113.52 | 14.15 | 17.99 | 0.136 |
| RWA | vegetable_oil | 14 | 3092.71 | 191.36 | 246.96 | 0.064 |
| SSD | maize | 20 | 4425.61 | 871.91 | 1023.87 | 0.189 |
| SSD | rice | 20 | 11079.61 | 1349.93 | 1593.78 | 0.118 |
| SSD | vegetable_oil | 20 | 17141.65 | 2040.87 | 2446.70 | 0.115 |
| SSD | wheat | 20 | 9376.68 | 915.59 | 1122.07 | 0.094 |
| TZA | maize | 18 | 812.57 | 43.58 | 52.97 | 0.054 |
| TZA | rice | 18 | 2456.30 | 134.29 | 174.51 | 0.054 |
| UGA | maize | 19 | 2753.79 | 230.91 | 314.66 | 0.082 |
| UGA | vegetable_oil | 19 | 7822.82 | 403.65 | 530.11 | 0.050 |
| YEM | rice | 18 | 2516.28 | 332.05 | 446.87 | 0.124 |
| YEM | vegetable_oil | 18 | 2824.56 | 463.32 | 646.91 | 0.156 |
| YEM | wheat | 18 | 877.54 | 136.22 | 184.10 | 0.148 |

## Reproduce

```bash
python -m foodguard_ml.pipeline --real build
python -m foodguard_ml.pipeline --real evaluate
```

Every run is logged to MLflow (`MLFLOW_TRACKING_URI`, default `ml/mlruns`) with its settings, seed, data hash and full metrics, and saved under `ml/artefacts/evaluation/`.
