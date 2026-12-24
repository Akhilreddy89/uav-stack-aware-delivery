"""Deadline-prefix mission-utility scheduler: greedy multiple-choice knapsack (upgrade ladder) + EDF prefix feasibility + hysteresis."""
from config import Q_REP, W_CAP

LABEL = ["low", "low", "roi", "full"]          # defer, alert, roi, full


def _hull(b, w):
    """Upper concave hull of (bytes, utility) option points (indices ascending in bytes)."""
    h = [0]
    for k in range(1, len(b)):
        if w[k] <= w[h[-1]]:
            continue
        while len(h) >= 2:
            s1 = (w[h[-1]] - w[h[-2]]) / max(b[h[-1]] - b[h[-2]], 1e-9)
            s2 = (w[k] - w[h[-1]]) / max(b[k] - b[h[-1]], 1e-9)
            if s1 <= s2:
                h.pop()
            else:
                break
        h.append(k)
    return h


def plan_representations(now, pending, locked, C, B0, lam, prev):
    """Return {item_id: label} for unstarted items.  locked = partially committed items (fixed representation)."""
    def budget(d):
        return max(0.0, C * min(max(d - now, 0.0), W_CAP) - B0)

    ent = []      # (deadline, idx_in_pending or -1, fixed_bytes)
    opts = []
    for i, it in enumerate(pending):
        b = [0.0, it.sizes["alert"], it.sizes["roi"], it.sizes["full"]]
        w = [0.0, it.value * Q_REP["alert"], it.value * Q_REP["roi"], it.value * Q_REP["full"]]
        p = prev.get(it.id)
        if p is not None:
            for k in range(4):
                if LABEL[k] == p:
                    w[k] += lam
        opts.append((b, w, _hull(b, w)))
        ent.append((it.deadline, i, 0.0))
    for it in locked:
        ent.append((it.deadline, -1, it.total - it.committed))
    ent.sort(key=lambda e: e[0])
    level = [0] * len(pending)                    # position on each item's hull
    cur_bytes = [0.0] * len(pending)

    def feasible():
        cum = 0.0
        for d, i, fb in ent:
            cum += fb if i < 0 else cur_bytes[i]
            if cum > budget(d) + 1e-9:
                return False
        return True

    steps = []
    for i, (b, w, h) in enumerate(opts):
        for j in range(1, len(h)):
            db = b[h[j]] - b[h[j - 1]]; dw = w[h[j]] - w[h[j - 1]]
            steps.append((dw / max(db, 1e-9), i, j))
    steps.sort(key=lambda s: -s[0])
    blocked = set()
    for eff, i, j in steps:
        if i in blocked or level[i] != j - 1:
            continue
        old = cur_bytes[i]
        cur_bytes[i] = opts[i][0][opts[i][2][j]]
        if feasible():
            level[i] = j
        else:
            cur_bytes[i] = old; blocked.add(i)
    return {pending[i].id: LABEL[opts[i][2][level[i]]] for i in range(len(pending))}
