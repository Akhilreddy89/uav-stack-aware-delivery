# Phase-1 simulation results (software model of the stack - NOT yet real Linux / Mininet-WiFi)

Seeds: train 30, val 10, test 20, OOD 10.  Chosen on validation: q=0.1, lambda=1.0.
Predictor single-row inference: 1.08 ms (this machine).  Scheduler mean plan time: see plan_ms column.

## test seeds

| config | util_pct_oracle | util_ci | alert_hit | alert_p95_s | alert_p99_s | img_hit | full_completion | aoi_mean_s | osc_per_min | plan_ms |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 Static MQTT/TCP | 52.2 | 6.2 | 0.11 | 10.00 | 10.00 | 0.65 | 0.65 | 64.28 | 0.0 | 0.00 |
| 2 Static MQTT/QUIC | 79.6 | 5.1 | 0.99 | 0.15 | 1.14 | 0.65 | 0.65 | 0.66 | 0.0 | 0.00 |
| 3 Static priority | 74.3 | 6.5 | 1.00 | 0.12 | 0.40 | 0.58 | 0.74 | 0.68 | 0.0 | 0.00 |
| 4 Reactive goodput | 96.1 | 1.6 | 1.00 | 0.12 | 0.40 | 0.96 | 0.94 | 0.68 | 43.0 | 0.04 |
| 5 EWMA proactive | 92.7 | 2.6 | 1.00 | 0.12 | 0.40 | 0.94 | 0.91 | 0.68 | 56.8 | 0.05 |
| 6 Proposed (ML+B0+hyst) | 101.9 | 1.8 | 1.00 | 0.12 | 0.40 | 1.00 | 0.99 | 0.68 | 28.3 | 0.02 |
| 7 Ablation: no hysteresis | 101.9 | 1.8 | 1.00 | 0.12 | 0.40 | 1.00 | 0.99 | 0.68 | 27.7 | 0.02 |
| 8 Ablation: no B0 | 99.3 | 1.6 | 1.00 | 0.12 | 0.40 | 0.99 | 0.97 | 0.68 | 45.0 | 0.03 |
| 9 Oracle | 100.0 | 0.0 | 1.00 | 0.12 | 0.40 | 0.99 | 0.98 | 0.68 | 28.3 | 0.04 |

## OOD seeds

| config | util_pct_oracle | util_ci | alert_hit | alert_p95_s | alert_p99_s | img_hit | full_completion | aoi_mean_s | osc_per_min | plan_ms |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 Static MQTT/TCP | 27.0 | 6.2 | 0.02 | 10.00 | 10.00 | 0.24 | 0.24 | 80.19 | 0.0 | 0.00 |
| 2 Static MQTT/QUIC | 59.3 | 6.3 | 0.77 | 10.00 | 10.00 | 0.30 | 0.30 | 2.89 | 0.0 | 0.00 |
| 3 Static priority | 53.1 | 7.4 | 0.86 | 10.00 | 10.00 | 0.20 | 0.49 | 1.94 | 0.0 | 0.00 |
| 4 Reactive goodput | 91.5 | 7.6 | 0.86 | 10.00 | 10.00 | 0.82 | 0.72 | 1.94 | 54.9 | 0.04 |
| 5 EWMA proactive | 86.7 | 6.3 | 0.86 | 10.00 | 10.00 | 0.78 | 0.63 | 1.94 | 64.0 | 0.04 |
| 6 Proposed (ML+B0+hyst) | 100.6 | 5.4 | 0.86 | 10.00 | 10.00 | 0.85 | 0.78 | 1.94 | 57.8 | 0.04 |
| 7 Ablation: no hysteresis | 101.0 | 6.0 | 0.86 | 10.00 | 10.00 | 0.85 | 0.78 | 1.94 | 58.7 | 0.04 |
| 8 Ablation: no B0 | 77.7 | 12.8 | 0.86 | 10.00 | 10.00 | 0.56 | 0.53 | 1.94 | 62.8 | 0.03 |
| 9 Oracle | 100.0 | 0.0 | 0.86 | 10.00 | 10.00 | 0.86 | 0.79 | 1.94 | 43.8 | 0.04 |

## Paired Wilcoxon: Proposed vs others (utility)

| set | vs | mean_gain | wilcoxon_p |
|---|---|---|---|
| test | 1 Static MQTT/TCP | 1712.3 | 0.000 |
| test | 2 Static MQTT/QUIC | 759.8 | 0.000 |
| test | 3 Static priority | 943.5 | 0.000 |
| test | 4 Reactive goodput | 195.3 | 0.000 |
| test | 5 EWMA proactive | 307.4 | 0.000 |
| test | 7 Ablation: no hysteresis | 0.5 | 0.398 |
| test | 8 Ablation: no B0 | 90.0 | 0.000 |
| test | 9 Oracle | 56.6 | 0.073 |
| OOD | 1 Static MQTT/TCP | 1763.8 | 0.002 |
| OOD | 2 Static MQTT/QUIC | 995.5 | 0.002 |
| OOD | 3 Static priority | 1180.2 | 0.002 |
| OOD | 4 Reactive goodput | 261.3 | 0.010 |
| OOD | 5 EWMA proactive | 370.6 | 0.004 |
| OOD | 7 Ablation: no hysteresis | -9.6 | 1.000 |
| OOD | 8 Ablation: no B0 | 520.0 | 0.004 |
| OOD | 9 Oracle | 2.7 | 1.000 |

## Hysteresis sweep (test seeds)

| lam | utility | osc_per_min | util_pct_of_lam0 |
|---|---|---|---|
| 0.0 | 3582 | 27.7 | 100.0 |
| 1.0 | 3583 | 28.3 | 100.0 |
| 3.0 | 3590 | 14.3 | 100.2 |
| 6.0 | 3549 | 6.2 | 99.1 |
| 12.0 | 3549 | 6.2 | 99.1 |

## Predictor quality

| set | model | pinball_KBps | coverage_y_ge_pred | MAE_KBps |
|---|---|---|---|---|
| val | LGBM-quantile q=0.1 | 19.3 | 0.86 | 144.1 |
| val | LGBM-quantile q=0.2 | 29.9 | 0.77 | 111.3 |
| val | LGBM-quantile q=0.35 | 38.3 | 0.65 | 88.6 |
| val | LGBM-quantile q=0.5 | 40.3 | 0.52 | 80.5 |
| val | EWMA/PHY heuristic | nan | 0.29 | 101.0 |
| test | LGBM-quantile q=0.1 | 19.1 | 0.88 | 144.4 |
| test | LGBM-quantile q=0.2 | 29.2 | 0.79 | 108.5 |
| test | LGBM-quantile q=0.35 | 36.6 | 0.66 | 83.3 |
| test | LGBM-quantile q=0.5 | 36.7 | 0.53 | 73.5 |
| test | EWMA/PHY heuristic | nan | 0.24 | 92.1 |
| OOD | LGBM-quantile q=0.1 | 39.4 | 0.38 | 89.1 |
| OOD | LGBM-quantile q=0.2 | 52.3 | 0.31 | 93.4 |
| OOD | LGBM-quantile q=0.35 | 61.5 | 0.22 | 104.7 |
| OOD | LGBM-quantile q=0.5 | 60.9 | 0.15 | 121.7 |
| OOD | EWMA/PHY heuristic | nan | 0.44 | 126.5 |
