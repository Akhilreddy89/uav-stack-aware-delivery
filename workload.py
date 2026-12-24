"""Mission workload: Stream A (telemetry, alerts) and Stream B (images)."""
import numpy as np
from config import *


class Item:
    __slots__ = ("id", "kind", "t_gen", "deadline", "value", "sizes", "rep", "total",
                 "committed", "delivered", "done", "expired", "rnd")

    def __init__(self, id, kind, t_gen, deadline, value, sizes):
        self.id, self.kind, self.t_gen, self.deadline = id, kind, t_gen, deadline
        self.value, self.sizes = value, sizes
        self.rep = None; self.total = 0.0; self.committed = 0.0; self.delivered = 0.0
        self.done = None; self.expired = False; self.rnd = None


def make_workload(seed):
    rng = np.random.default_rng(seed + 12345)
    items = []; n = 0
    for k in range(int(T_SIM) - 2):                       # telemetry, 1 Hz, 600 B, 1 s deadline
        t = k + rng.uniform(0, 0.2)
        items.append(Item(n, "tel", t, t + 1.0, VALUE_TEL, {"small": 600.0})); n += 1
    t = rng.exponential(10.0)                             # critical survivor alerts, ~0.1 /s
    while t < T_SIM - 5:
        items.append(Item(n, "alert", t, t + 1.0, VALUE_ALERT, {"small": 700.0})); n += 1
        t += rng.exponential(10.0)
    t = 2.0                                               # images every 1.5-2.5 s, deadline 10-40 s
    while t < 140.0:
        val = VALUE_SURVIVOR if rng.random() < 0.3 else VALUE_ROUTINE
        sizes = {"full": rng.uniform(0.5e6, 2.0e6), "roi": rng.uniform(30e3, 80e3), "alert": 600.0}
        items.append(Item(n, "img", t, t + rng.uniform(10, 40), val, sizes)); n += 1
        t += rng.uniform(1.5, 2.5)
    for it in items:
        it.rnd = rng.random(8)
    items.sort(key=lambda i: i.t_gen)
    return items
