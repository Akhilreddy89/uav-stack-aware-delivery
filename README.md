# Stack-Aware Predictive Mission-Data Delivery for UAV Disaster Networks - Phase-1 Simulator

Runs on **Windows 10/11, 16 GB RAM, plain Python (no GPU, no Linux needed)**. Full run: about 15-60 seconds.

## 1. Setup (10 minutes, one time)
1. Install Python 3.10-3.12 from python.org. Tick **"Add python.exe to PATH"**.
2. Open **PowerShell** in this folder (Shift + right-click inside the folder -> "Open PowerShell window here").
3. Run:
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```
If PowerShell blocks activation: `Set-ExecutionPolicy -Scope Process Bypass` and activate again.

## 2. Run
```
python run_all.py          # full experiment, writes everything to .\results
python run_all.py --quick  # 4 seeds per set, 5 seconds, for a smoke test
```
Outputs in `results\`: `fig1..fig7 *.png`, `results.md` (all tables), `summary_by_config.csv`,
`per_seed_metrics.csv`, `paired_tests_proposed_vs_others.csv`, `predictor_quality.csv`, `tuning_validation.csv`, `hysteresis_sweep_test.csv`.

## 3. What each file is (maps to the master plan)
| File | Plan module | Role |
|---|---|---|
| channel.py | Module 1 | 3D Gauss-Markov mobility, Al-Hourani LoS/NLoS, Nakagami-m fading, lagged rate adaptation |
| stack.py | Module 2 (B0 source) | TCP/QUIC pipe model: Mathis cap, RTO exponential back-off, slow recovery; saturating probe flow = predictor ground truth |
| seeddata.py, predictor.py | Module 3 | lagged-window features, quantile gradient-boosting regressor (C_q), EWMA/PHY baseline |
| scheduler.py | Module 4 | greedy MCKP upgrade ladder + EDF deadline-prefix feasibility + hysteresis lambda |
| simulator.py | Module 5 | dispatcher (CoAP/UDP small, MQTT/TCP large, defer), B0 accounting, 9 configurations |
| run_all.py | Section 4 | training, validation tuning, benchmark, Wilcoxon tests, figures |

## 4. HONEST SCOPE (say this to your guide)
* This is a **software model of the stack**, not Mininet-WiFi and not the real Linux kernel. The RTO stall, Mathis cap and
  rate-adaptation lag are modelled, so the benefit of B0 is partly a property of the model. It is a **proof of concept
  and a design-validation tool**; the paper's claim still needs the real-stack runs (Mininet-WiFi + tc/netem replay) in Stage II.
* Representation qualities (alert 0.45, ROI 0.85, full 1.0) are **placeholders** until the YOLOv8n profiling table exists.
* "Oracle" uses the true mean future goodput. It is a strong reference, not a mathematical upper bound, so a conservative
  controller can score slightly above 100 %.
* QUIC is a parametric approximation (shorter RTO, independent streams), not a real QUIC implementation.
* Alerts use a fixed retry schedule (4 attempts, 1.75 s). In long outages some alerts are undeliverable for every config.

## 5. Moving to the real system (Stage II)
`scheduler.py`, `predictor.py` and the feature code are reusable unchanged. Replace `channel.py` + `stack.py` with
Mininet-WiFi logs (`iw`, `batctl`) and a real MQTT/CoAP dispatcher reading `TIOCOUTQ`/`TCP_INFO` for B0.
