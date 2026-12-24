"""Per-seed data: channel trace, probe-flow ground truth, EWMA capacity forecast, predictor features."""
import numpy as np, pandas as pd
from config import *
from channel import make_channel, ewma, phy_capacity, NOISE_DBM
from stack import probe_goodput


def future_mean(x, h):
    cs = np.concatenate([[0.0], np.cumsum(x)]); n = len(x); out = np.empty(n)
    for t in range(n):
        a, b = t + 1, min(n, t + 1 + h)
        out[t] = (cs[b] - cs[a]) / (b - a) if b > a else x[-1]
    return out


def build_features(ch):
    s = pd.Series(ch["rssi"]); r = pd.Series(ch["retry"])
    df = pd.DataFrame({
        "rssi": s, "rssi_m5": s.rolling(5, min_periods=1).mean(), "rssi_m10": s.rolling(10, min_periods=1).mean(),
        "rssi_min10": s.rolling(10, min_periods=1).min(), "rssi_std10": s.rolling(10, min_periods=2).std().fillna(0),
        "rssi_slope": (s - s.shift(10)).fillna(0.0), "rssi_d3": (s - s.shift(3)).fillna(0.0),
        "retry_m10": r.rolling(10, min_periods=1).mean(), "retry_max10": r.rolling(10, min_periods=1).max(),
        "speed": ch["speed"], "elev": ch["elev"], "dist": ch["dist"], "alt": ch["alt"]})
    return df


def build_seed(seed, env="urban"):
    ch = make_channel(seed, env)
    probe = probe_goodput(ch, seed)
    ch["probe"] = probe
    ch["future_true"] = future_mean(probe, H_STEPS)
    r = ewma(ch["rssi"], 0.1)
    slope = (pd.Series(r) - pd.Series(r).shift(10)).fillna(0.0).values            # dB per second
    ch["cap_ewma"] = phy_capacity(r + slope * (H_STEPS * DT) - NOISE_DBM)           # PHY-only forecast
    ch["X"] = build_features(ch)
    return ch
