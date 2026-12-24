"""One-command pipeline:  python run_all.py   (about 3-6 minutes on a laptop).
Stages: data generation -> predictor training/evaluation -> tuning on validation seeds -> 9-config benchmark
(in-distribution + OOD) -> statistics -> figures + results.md  (all written to ./results)."""
import sys, time, pathlib
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats
from config import *
from seeddata import build_seed
from predictor import fit_quantile, predict, pinball, inference_ms
from simulator import simulate, CONFIGS, PROPOSED

OUT = pathlib.Path("results"); OUT.mkdir(exist_ok=True)
QUICK = "--quick" in sys.argv
plt.rcParams.update({"font.size": 9, "figure.dpi": 130, "axes.grid": True, "grid.alpha": 0.3})


def ci95(x):
    x = np.asarray(x, float)
    return 1.96 * x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else 0.0


def main():
    t_start = time.time()
    seeds = {k: (v[:4] if QUICK else v) for k, v in SEEDS.items()}
    print("[1/6] generating channel traces + probe-flow ground truth ...")
    train = [build_seed(s) for s in seeds["train"]]
    val = [build_seed(s) for s in seeds["val"]]
    test = [build_seed(s) for s in seeds["test"]]
    ood = [build_seed(s, "dense") for s in seeds["ood"]]

    print("[2/6] training quantile predictors (run-level split: seeds never shared) ...")
    models = {q: fit_quantile(train, q) for q in (0.1, 0.2, 0.35, 0.5)}
    rows = []
    for name, ds in (("val", val), ("test", test), ("OOD", ood)):
        y = np.concatenate([d["future_true"][:-30] for d in ds])
        for q in (0.1, 0.2, 0.35, 0.5):
            p = np.concatenate([predict(models[q], d)[:-30] for d in ds])
            rows.append(dict(set=name, model=f"LGBM-quantile q={q}", pinball_KBps=pinball(y, p, q) / 1024,
                             coverage_y_ge_pred=float(np.mean(y >= p)), MAE_KBps=float(np.mean(np.abs(y - p)) / 1024)))
        pe = np.concatenate([d["cap_ewma"][:-30] for d in ds])
        rows.append(dict(set=name, model="EWMA/PHY heuristic", pinball_KBps=np.nan,
                         coverage_y_ge_pred=float(np.mean(y >= pe)), MAE_KBps=float(np.mean(np.abs(y - pe)) / 1024)))
    pred_df = pd.DataFrame(rows); pred_df.to_csv(OUT / "predictor_quality.csv", index=False)
    inf_ms = inference_ms(models[0.2], test[0])

    print("[3/6] tuning quantile q and hysteresis lambda on VALIDATION seeds only ...")
    grid = []
    for q in (0.1, 0.2, 0.35):
        for d in val:
            d["cap_ml"] = predict(models[q], d)
        for lam in (1.0, 3.0, 6.0, 12.0):
            rr = [simulate(d, d["seed"], CONFIGS[PROPOSED], lam) for d in val]
            grid.append(dict(q=q, lam=lam, val_utility=np.mean([x["utility"] for x in rr]),
                             val_osc=np.mean([x["osc_per_min"] for x in rr])))
    grid_df = pd.DataFrame(grid); grid_df.to_csv(OUT / "tuning_validation.csv", index=False)
    ok = grid_df[grid_df.val_utility >= 0.995 * grid_df.val_utility.max()]      # within 0.5% of best utility
    best = ok.loc[ok.val_osc.idxmin()]                                           # ...pick the most stable
    q_best, lam_best = float(best.q), float(best.lam)
    print(f"      chosen q={q_best}, lambda={lam_best}")

    print("[4/6] running the 9-configuration benchmark on TEST and OOD seeds ...")
    for ds in (test, ood):
        for d in ds:
            d["cap_ml"] = predict(models[q_best], d)
    recs = []; lat = {}
    for setname, ds in (("test", test), ("OOD", ood)):
        for d in ds:
            for name, cfg in CONFIGS.items():
                r = simulate(d, d["seed"], cfg, lam_best)
                lat.setdefault((setname, name), []).extend(r.pop("alert_lat"))
                r.update(config=name, set=setname, seed=d["seed"]); recs.append(r)
    df = pd.DataFrame(recs); df.to_csv(OUT / "per_seed_metrics.csv", index=False)
    orc = df[df.config == "9 Oracle"].set_index(["set", "seed"]).utility
    df["util_pct_oracle"] = [100 * u / orc[(s, sd)] for u, s, sd in zip(df.utility, df.set, df.seed)]

    print("[5/6] statistics ...")
    summ = []
    for (s, c), g in df.groupby(["set", "config"]):
        L = np.array(lat[(s, c)]); Lc = np.minimum(L, 10.0)      # undelivered alerts censored at 10 s
        summ.append(dict(set=s, config=c, util_pct_oracle=g.util_pct_oracle.mean(), util_ci=ci95(g.util_pct_oracle),
                         alert_hit=g.alert_hit.mean(), img_hit=g.img_hit.mean(), full_completion=g.full_completion.mean(),
                         alert_p95_s=np.percentile(Lc, 95), alert_p99_s=np.percentile(Lc, 99),
                         aoi_mean_s=g.aoi_mean.mean(), aoi_peak_s=g.aoi_peak.mean(), goodput_KBps=g.goodput_KBps.mean(),
                         osc_per_min=g.osc_per_min.mean(), plan_ms=g.plan_ms.mean()))
    S = pd.DataFrame(summ); S.to_csv(OUT / "summary_by_config.csv", index=False)
    sig = []
    for s in ("test", "OOD"):
        p = df[(df.set == s) & (df.config == PROPOSED)].sort_values("seed").utility.values
        for c in CONFIGS:
            if c == PROPOSED: continue
            o = df[(df.set == s) & (df.config == c)].sort_values("seed").utility.values
            try: pv = stats.wilcoxon(p, o).pvalue
            except ValueError: pv = np.nan
            sig.append(dict(set=s, vs=c, mean_gain=float(np.mean(p - o)), wilcoxon_p=pv))
    sig_df = pd.DataFrame(sig); sig_df.to_csv(OUT / "paired_tests_proposed_vs_others.csv", index=False)

    print("[6/6] drawing figures ...")
    names = list(CONFIGS); short = [n.split(" ", 1)[0] for n in names]
    pal = plt.cm.tab10(np.linspace(0, 1, 10))

    d0 = test[0]; t = np.arange(N_STEPS) * DT; m = t < 60
    fig, ax = plt.subplots(2, 1, figsize=(7, 4.6), sharex=True)
    ax[0].plot(t[m], d0["rssi_smooth"][m], color="gray", label="distance-only (log-distance style)")
    ax[0].plot(t[m], d0["rssi"][m], lw=0.8, label="3D Al-Hourani LoS/NLoS + Nakagami-m")
    ax[0].fill_between(t[m], *ax[0].get_ylim(), where=~d0["los"][m], color="red", alpha=0.08, label="NLoS")
    ax[0].set_ylabel("RSSI (dBm)"); ax[0].legend(fontsize=7, loc="lower left"); ax[0].set_title("Fig 1. Why prediction is non-trivial: abrupt LoS/NLoS cliffs")
    ax[1].plot(t[m], d0["probe"][m] / 1024, lw=0.7, color="C2"); ax[1].set_ylabel("Deliverable goodput (KB/s)\n(saturating probe flow)"); ax[1].set_xlabel("time (s)")
    fig.tight_layout(); fig.savefig(OUT / "fig1_channel.png"); plt.close(fig)

    fig, ax = plt.subplots(2, 1, figsize=(7, 4.8))
    mm = (t >= 20) & (t < 80)
    ax[0].plot(t[mm], d0["future_true"][mm] / 1024, color="k", label="true deliverable goodput (next 3 s)")
    ax[0].plot(t[mm], d0["cap_ml"][mm] / 1024, color="C3", label=f"ML quantile forecast (q={q_best})")
    ax[0].plot(t[mm], d0["cap_ewma"][mm] / 1024, color="C0", alpha=0.6, label="EWMA/PHY forecast")
    ax[0].set_ylabel("KB/s"); ax[0].set_xlabel("time (s)"); ax[0].legend(fontsize=7); ax[0].set_title("Fig 2a. Capacity forecasts on an unseen test flight")
    sub = pred_df[pred_df.model.str.contains("q=")]
    for sname, mk in (("val", "o"), ("test", "s"), ("OOD", "^")):
        z = sub[sub.set == sname]; ax[1].plot([float(x.split("=")[1]) for x in z.model], z.coverage_y_ge_pred, marker=mk, label=sname)
    ax[1].plot([0.1, 0.5], [0.9, 0.5], "k--", lw=0.8, label="ideal (1-q)")
    ax[1].set_xlabel("quantile q"); ax[1].set_ylabel("share of time truth >= forecast"); ax[1].legend(fontsize=7); ax[1].set_title("Fig 2b. Calibration of the quantile predictor")
    fig.tight_layout(); fig.savefig(OUT / "fig2_predictor.png"); plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 3.8)); w = 0.38
    for k, s in enumerate(("test", "OOD")):
        z = S[S.set == s].set_index("config").loc[names]
        ax.bar(np.arange(len(names)) + (k - 0.5) * w, z.util_pct_oracle, w, yerr=z.util_ci, capsize=2, label=s)
    ax.set_xticks(range(len(names))); ax.set_xticklabels([n.replace(" ", "\n", 1).replace(" ", "\n") for n in names], fontsize=5.5); ax.set_ylabel("Mission utility (% of Oracle)")
    ax.set_title("Fig 3. Mission utility delivered (mean, 95% CI)"); ax.legend(); ax.set_ylim(0, 112)
    fig.tight_layout(); fig.savefig(OUT / "fig3_utility.png"); plt.close(fig)

    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    for i, n in enumerate(names):
        L = np.sort(np.minimum(np.array(lat[("test", n)]), 10.0)); ax.plot(L, np.arange(1, len(L) + 1) / len(L), label=n.split(" ", 1)[0] + " " + n.split(" ", 1)[1][:18], color=pal[i], lw=1.2)
    ax.axvline(1.0, color="k", ls=":", lw=0.8); ax.set_xscale("log"); ax.set_xlim(0.02, 10)
    ax.set_xlabel("alert latency (s), undelivered censored at 10 s"); ax.set_ylabel("CDF"); ax.legend(fontsize=6, loc="lower right")
    ax.set_title("Fig 4. Critical-alert latency CDF (1 s deadline dotted)")
    fig.tight_layout(); fig.savefig(OUT / "fig4_alert_cdf.png"); plt.close(fig)

    fig, ax = plt.subplots(1, 3, figsize=(10, 3.2)); z = S[S.set == "test"].set_index("config").loc[names]
    ax[0].bar(short, z.alert_hit * 100); ax[0].set_title("Alert deadline-hit (%)"); ax[0].set_ylim(0, 105)
    ax[1].bar(short, z.img_hit * 100, color="C1"); ax[1].set_title("Image delivered by deadline (%)"); ax[1].set_ylim(0, 105)
    ax[2].bar(short, z.osc_per_min, color="C2"); ax[2].set_title("Plan switches per minute")
    for a in ax: a.tick_params(axis="x", labelsize=7)
    fig.suptitle("Fig 5. Deadline hits and stability (test seeds)", y=1.02)
    fig.tight_layout(); fig.savefig(OUT / "fig5_hits_stability.png", bbox_inches="tight"); plt.close(fig)

    d0["cap_ml"] = predict(models[q_best], d0)
    tr = {n: simulate(d0, d0["seed"], CONFIGS[n], lam_best, trace=True) for n in (PROPOSED, "8 Ablation: no B0", "5 EWMA proactive", "3 Static priority")}
    fig, ax = plt.subplots(3, 1, figsize=(7.5, 6.4), sharex=True)
    ax[0].plot(t, d0["future_true"] / 1024, "k", lw=0.8, label="true deliverable (next 3 s)"); ax[0].plot(t, d0["cap_ml"] / 1024, "C3", lw=0.8, label="forecast C_q")
    ax[0].fill_between(t, 0, 1000, where=~d0["los"], color="red", alpha=0.07); ax[0].set_ylim(0, 800); ax[0].set_ylabel("KB/s"); ax[0].legend(fontsize=7)
    ax[0].set_title("Fig 6. One flight: link, backlog B0 and cumulative utility (red = NLoS)")
    for n, c in ((PROPOSED, "C3"), ("8 Ablation: no B0", "C1")):
        ax[1].plot(t, tr[n]["b0_trace"] / 1024, color=c, lw=0.8, label=n)
    ax[1].set_ylabel("stack backlog B0 (KB)"); ax[1].legend(fontsize=7)
    for n, c in ((PROPOSED, "C3"), ("8 Ablation: no B0", "C1"), ("5 EWMA proactive", "C0"), ("3 Static priority", "C7")):
        ev = sorted((it.done, it.value * (Q_REP[it.rep] if it.kind == "img" else 1.0)) for it in tr[n]["items"]
                    if it.done is not None and it.done <= it.deadline and it.rep is not None or (it.kind != "img" and it.done is not None and it.done <= it.deadline))
        ts = np.array([e[0] for e in ev]); cu = np.cumsum([e[1] for e in ev]); ax[2].step(ts, cu, color=c, label=n, lw=1)
    ax[2].set_ylabel("cumulative utility"); ax[2].set_xlabel("time (s)"); ax[2].legend(fontsize=7)
    fig.tight_layout(); fig.savefig(OUT / "fig6_hero_flight.png"); plt.close(fig)


    sweep = []
    for lam in (0.0, 1.0, 3.0, 6.0, 12.0):
        rr = [simulate(d, d["seed"], dict(CONFIGS[PROPOSED], hyst=True), lam) for d in test]
        sweep.append(dict(lam=lam, utility=np.mean([x["utility"] for x in rr]), osc_per_min=np.mean([x["osc_per_min"] for x in rr])))
    sw = pd.DataFrame(sweep); sw["util_pct_of_lam0"] = 100 * sw.utility / sw.utility.iloc[0]; sw.to_csv(OUT / "hysteresis_sweep_test.csv", index=False)
    fig, ax = plt.subplots(figsize=(5.2, 3.4)); ax.plot(sw.osc_per_min, sw.util_pct_of_lam0, "o-")
    for _, x in sw.iterrows(): ax.annotate(f"lam={x.lam:g}", (x.osc_per_min, x.util_pct_of_lam0), fontsize=7, xytext=(3, 3), textcoords="offset points")
    ax.set_xlabel("plan switches per minute"); ax.set_ylabel("utility (% of lam=0)"); ax.set_title("Fig 7. Hysteresis trade-off (proposed, test seeds)")
    fig.tight_layout(); fig.savefig(OUT / "fig7_hysteresis_tradeoff.png"); plt.close(fig)

    def md(dfx, cols, fmt):
        h = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
        return h + "".join("| " + " | ".join(fmt.get(c, "{}").format(r[c]) for c in cols) + " |\n" for _, r in dfx.iterrows())
    f = {"util_pct_oracle": "{:.1f}", "util_ci": "{:.1f}", "alert_hit": "{:.2f}", "img_hit": "{:.2f}", "full_completion": "{:.2f}",
         "alert_p95_s": "{:.2f}", "alert_p99_s": "{:.2f}", "aoi_mean_s": "{:.2f}", "osc_per_min": "{:.1f}", "plan_ms": "{:.2f}"}
    cols = ["config", "util_pct_oracle", "util_ci", "alert_hit", "alert_p95_s", "alert_p99_s", "img_hit", "full_completion", "aoi_mean_s", "osc_per_min", "plan_ms"]
    with open(OUT / "results.md", "w") as fh:
        fh.write("# Phase-1 simulation results (software model of the stack - NOT yet real Linux / Mininet-WiFi)\n\n")
        fh.write(f"Seeds: train {len(train)}, val {len(val)}, test {len(test)}, OOD {len(ood)}.  Chosen on validation: q={q_best}, lambda={lam_best}.\n")
        fh.write(f"Predictor single-row inference: {inf_ms:.2f} ms (this machine).  Scheduler mean plan time: see plan_ms column.\n\n")
        for s in ("test", "OOD"):
            fh.write(f"## {s} seeds\n\n" + md(S[S.set == s].set_index("config").loc[names].reset_index(), cols, f) + "\n")
        fh.write("## Paired Wilcoxon: Proposed vs others (utility)\n\n" + md(sig_df, ["set", "vs", "mean_gain", "wilcoxon_p"], {"mean_gain": "{:.1f}", "wilcoxon_p": "{:.3f}"}) + "\n")
        fh.write("## Hysteresis sweep (test seeds)\n\n" + md(sw, ["lam", "utility", "osc_per_min", "util_pct_of_lam0"], {"utility": "{:.0f}", "osc_per_min": "{:.1f}", "util_pct_of_lam0": "{:.1f}"}) + "\n")
        fh.write("## Predictor quality\n\n" + md(pred_df, ["set", "model", "pinball_KBps", "coverage_y_ge_pred", "MAE_KBps"], {"pinball_KBps": "{:.1f}", "coverage_y_ge_pred": "{:.2f}", "MAE_KBps": "{:.1f}"}))
    print(open(OUT / "results.md").read())
    print(f"done in {time.time() - t_start:.0f} s -> ./results")


if __name__ == "__main__":
    main()
