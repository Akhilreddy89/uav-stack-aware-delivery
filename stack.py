"""Software model of a TCP-like / QUIC-like transport pipe: Mathis cap, RTO exponential back-off, slow recovery."""
import numpy as np
from config import DT

MSS = 1448.0
RTT = 0.05


class Pipe:
    def __init__(self, rng, kind="tcp"):
        p = dict(tcp=dict(rto_min=0.2, rto_cap=6.4, grow=1.35),
                 quic=dict(rto_min=0.1, rto_cap=1.6, grow=1.6))[kind]
        self.rto_min, self.rto_cap, self.grow = p["rto_min"], p["rto_cap"], p["grow"]
        self.rng = rng
        self.stall_until = -1.0
        self.k = 0
        self.cw = 1.0
        self.good = 0

    def stalled(self, now):
        return now < self.stall_until

    def step(self, now, link_Bps, loss, backlog):
        """Bytes delivered during this DT step."""
        if now < self.stall_until or backlog <= 0:
            return 0.0
        if loss > 0.15 and self.rng.random() < min(0.9, (loss - 0.15) * 1.5):
            self.stall_until = now + min(self.rto_min * (2 ** self.k), self.rto_cap)
            self.k += 1; self.cw = 0.1; self.good = 0
            return 0.0
        cap = MSS * 1.22 / (RTT * np.sqrt(max(loss, 0.002)))
        rate = min(link_Bps, cap) * self.cw
        self.cw = min(1.0, self.cw * self.grow + 0.02)
        if loss < 0.1:
            self.good += 1
            if self.good >= 5:
                self.k = 0
        return min(backlog, rate * DT)


def probe_goodput(ch, seed):
    """Saturating probe flow -> ground-truth deliverable goodput (bytes/s) per step (labels for the predictor)."""
    pipe = Pipe(np.random.default_rng(seed + 777), "tcp")
    out = np.zeros(len(ch["loss"]))
    for t in range(len(out)):
        out[t] = pipe.step(t * DT, ch["goodput"][t], ch["loss"][t], float("inf")) / DT
    return out
