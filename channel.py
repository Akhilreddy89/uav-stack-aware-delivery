"""3D mobility + Al-Hourani LoS/NLoS + Nakagami-m fading + rate adaptation (A2G link model)."""
import numpy as np
from config import DT, N_STEPS

FC = 5.2e9
EIRP_DBM = 33.0
NOISE_DBM = -91.0
GCS_H = 10.0
L_CORR = 40.0               # LoS/NLoS state decorrelation distance (m)
# Al-Hourani et al. (2014) environment parameters (verify against the paper before citing)
ENVS = {
    "urban": dict(a=9.61, b=0.16, eta_los=1.0, eta_nlos=20.0, speed=15.0),
    "dense": dict(a=12.08, b=0.11, eta_los=1.6, eta_nlos=23.0, speed=22.0),   # OOD regime
}
SNR_REQ = np.array([3.0, 6.0, 10.0, 15.0, 19.0])
RATE_BPS = np.array([6.5, 13.0, 26.0, 39.0, 52.0]) * 1e6 * 0.12 / 8.0    # bytes/s (UAV's share)
MAC_EFF = 0.8
RA_MARGIN = 2.0


def ewma(x, alpha):
    y = np.empty_like(x, dtype=float)
    acc = float(x[0])
    for i, v in enumerate(x):
        acc = alpha * v + (1 - alpha) * acc
        y[i] = acc
    return y


def mcs_index(snr_db):
    return np.searchsorted(SNR_REQ, snr_db, side="right") - 1


def phy_capacity(snr_db):
    idx = mcs_index(snr_db - RA_MARGIN)
    return np.where(idx >= 0, RATE_BPS[np.maximum(idx, 0)] * MAC_EFF, 0.0)


def gauss_markov(rng, n, v_mean, alpha=0.97, rmax=320.0, zmin=60.0, zmax=150.0):
    pos = np.zeros((n, 3)); spd = np.zeros(n)
    r0 = rng.uniform(40, 250); ph = rng.uniform(0, 2 * np.pi)
    pos[0] = [r0 * np.cos(ph), r0 * np.sin(ph), rng.uniform(zmin + 10, zmax - 10)]
    s = v_mean; th = rng.uniform(0, 2 * np.pi); ps = 0.0
    thm = th; spd[0] = s
    k = np.sqrt(1 - alpha ** 2)
    for t in range(1, n):
        s = alpha * s + (1 - alpha) * v_mean + k * rng.normal(0, 2.0)
        s = max(s, 3.0)
        r = np.hypot(pos[t - 1, 0], pos[t - 1, 1])
        if r > 0.85 * rmax:
            thm = np.arctan2(-pos[t - 1, 1], -pos[t - 1, 0])
        else:
            thm += rng.normal(0, 0.05)
        th = alpha * th + (1 - alpha) * thm + k * rng.normal(0, 0.3)
        ps = np.clip(alpha * ps + k * rng.normal(0, 0.15), -0.3, 0.3)
        x = pos[t - 1, 0] + s * DT * np.cos(th)
        y = pos[t - 1, 1] + s * DT * np.sin(th)
        z = pos[t - 1, 2] + s * DT * np.sin(ps)
        if z < zmin or z > zmax:
            ps = -ps; z = np.clip(z, zmin, zmax)
        rr = np.hypot(x, y)
        if rr > rmax:
            x *= rmax / rr; y *= rmax / rr
        pos[t] = [x, y, z]; spd[t] = s
    return pos, spd


def make_channel(seed, env_name="urban"):
    env = ENVS[env_name]
    rng = np.random.default_rng(seed)
    pos, spd = gauss_markov(rng, N_STEPS, env["speed"])
    dx = np.hypot(pos[:, 0], pos[:, 1]); dz = pos[:, 2] - GCS_H
    d3 = np.sqrt(dx ** 2 + dz ** 2)
    elev = np.degrees(np.arctan2(dz, dx))
    p_los = 1.0 / (1.0 + env["a"] * np.exp(-env["b"] * (elev - env["a"])))
    los = np.zeros(N_STEPS, dtype=bool)
    st = rng.random() < p_los[0]
    sw = rng.random(N_STEPS); dr = rng.random(N_STEPS)
    for t in range(N_STEPS):
        if sw[t] < min(1.0, spd[t] * DT / L_CORR):
            st = dr[t] < p_los[t]
        los[t] = st
    fspl = 20 * np.log10(d3) + 20 * np.log10(FC) - 147.55
    pl = fspl + np.where(los, env["eta_los"], env["eta_nlos"])
    m = np.where(los, 3.0, 1.0)
    fad = np.array([rng.gamma(mi, 1.0 / mi, 4).mean() for mi in m])
    rssi_true = EIRP_DBM - pl + 10 * np.log10(np.maximum(fad, 1e-3))
    snr = rssi_true - NOISE_DBM
    rssi_meas = rssi_true + rng.normal(0, 1.0, N_STEPS)
    snr_ew = ewma(snr, 0.25)                                 # rate-adaptation lag
    idx = mcs_index(snr_ew - RA_MARGIN)
    req = np.where(idx >= 0, SNR_REQ[np.maximum(idx, 0)], 0.0)
    loss = np.where(idx >= 0, 1.0 / (1.0 + np.exp((snr - (req - 1.0)) / 1.2)), 1.0)
    goodput = np.where(idx >= 0, RATE_BPS[np.maximum(idx, 0)] * (1 - loss) * MAC_EFF, 0.0)
    retry = np.clip(loss + rng.normal(0, 0.03, N_STEPS), 0, 1)
    smooth_rssi = EIRP_DBM - (fspl + 8.0)                    # distance-only (log-distance style) reference
    return dict(seed=seed, env=env_name, pos=pos, speed=spd, dist=d3, elev=elev, alt=pos[:, 2],
                los=los, rssi=rssi_meas, rssi_true=rssi_true, snr=snr, loss=loss,
                goodput=goodput, retry=retry, rssi_smooth=smooth_rssi)
