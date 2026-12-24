"""Closed-loop companion-computer simulator: sensing -> capacity estimate -> scheduler -> dispatcher -> stack -> GCS."""
import time
from collections import deque
import numpy as np
from config import *
from stack import Pipe
from scheduler import plan_representations
from workload import make_workload

OFFS = {"udp_tel": [0.0], "udp_alert": [0.0, 0.25, 0.75, 1.75],
        "udp_img": [0.0, 0.25, 0.75, 1.75, 3.75, 7.75],
        "quic": [0.0, 0.1, 0.3, 0.7, 1.5, 3.1, 6.3, 12.7]}

CONFIGS = {
    "1 Static MQTT/TCP":        dict(ctrl="fifo", transport="tcp",  small="tcp_fifo", cap=None,       b0=False, hyst=False),
    "2 Static MQTT/QUIC":       dict(ctrl="fifo", transport="quic", small="quic",     cap=None,       b0=False, hyst=False),
    "3 Static priority":        dict(ctrl="prio", transport="tcp",  small="udp",      cap=None,       b0=False, hyst=False),
    "4 Reactive goodput":       dict(ctrl="util", transport="tcp",  small="udp",      cap="reactive", b0=True,  hyst=True),
    "5 EWMA proactive":         dict(ctrl="util", transport="tcp",  small="udp",      cap="ewma",     b0=True,  hyst=True),
    "6 Proposed (ML+B0+hyst)":  dict(ctrl="util", transport="tcp",  small="udp",      cap="ml",       b0=True,  hyst=True),
    "7 Ablation: no hysteresis": dict(ctrl="util", transport="tcp", small="udp",      cap="ml",       b0=True,  hyst=False),
    "8 Ablation: no B0":        dict(ctrl="util", transport="tcp",  small="udp",      cap="ml",       b0=False, hyst=True),
    "9 Oracle":                 dict(ctrl="util", transport="tcp",  small="udp",      cap="oracle",   b0=True,  hyst=True),
}
PROPOSED = "6 Proposed (ML+B0+hyst)"


def simulate(ch, seed, cfg, lam=LAMBDA_DEFAULT, trace=False):
    rng = np.random.default_rng(seed * 31 + 5)
    items = make_workload(seed)
    pipe = Pipe(rng, "quic" if cfg["transport"] == "quic" else "tcp")
    ctrl = cfg["ctrl"]; lam = lam if cfg["hyst"] else 0.0
    queue = deque(); st = dict(B0=0.0)
    pending, locked, small = [], [], []
    prev = {}; switches = 0; plan_ms = []
    gp = 150e3; ptr = 0
    b0_tr = np.zeros(N_STEPS); c_tr = np.zeros(N_STEPS)

    def commit(it, rep, nbytes):
        if it.rep is None:
            it.rep = rep; it.total = it.sizes[rep]; pending.remove(it); locked.append(it)
        nb = min(nbytes, it.total - it.committed)
        it.committed += nb; queue.append([it, nb]); st["B0"] += nb
        if it.committed >= it.total - 1e-6:
            locked.remove(it)
        return nb

    def send_small(it, now, offs):
        small.append([it, [now + o for o in offs], 0])

    for t in range(N_STEPS):
        now = t * DT
        # 1. arrivals
        while ptr < len(items) and items[ptr].t_gen <= now:
            it = items[ptr]; ptr += 1
            if it.kind in ("tel", "alert"):
                if cfg["small"] == "tcp_fifo":
                    it.rep = "small"; it.total = it.sizes["small"]; queue.append([it, it.total]); st["B0"] += it.total
                elif cfg["small"] == "quic":
                    send_small(it, now, OFFS["quic"])
                else:
                    send_small(it, now, OFFS["udp_tel"] if it.kind == "tel" else OFFS["udp_alert"])
            elif ctrl == "fifo":
                it.rep = "full"; it.total = it.sizes["full"]; queue.append([it, it.total]); st["B0"] += it.total
            else:
                pending.append(it)
        # 2. small-datagram attempts (CoAP / QUIC streams)
        if small:
            keep = []
            for ent in small:
                it, times, k = ent; ok_done = False
                while times and times[0] <= now + 1e-9:
                    times.pop(0)
                    ok = it.rnd[min(k, 7)] > ch["loss"][t] and not (cfg["small"] == "quic" and pipe.stalled(now))
                    k += 1; ent[2] = k
                    if ok:
                        it.done = now + ONE_WAY; ok_done = True; break
                if not ok_done and times:
                    keep.append(ent)
            small = keep
        # 3. controllers
        if ctrl == "fifo" and t % REPLAN_STEPS == 0:                       # MQTT5 message-expiry of unstarted items
            nq = deque(e for e in queue if not (e[0].delivered <= 0 and now > e[0].deadline))
            if len(nq) != len(queue):
                queue = nq; st["B0"] = sum(e[1] for e in queue)
        elif ctrl == "prio":
            alive = []
            for p in pending:
                if now >= p.deadline: p.expired = True
                else: alive.append(p)
            pending[:] = alive
            while st["B0"] < SNDBUF_SMALL:
                if locked:
                    cand = min(locked, key=lambda i: i.deadline)
                elif pending:
                    cand = min(pending, key=lambda i: i.deadline)
                else:
                    break
                commit(cand, "full", CHUNK)
        elif ctrl == "util" and t % REPLAN_STEPS == 0:
            alive = []
            for p in pending:
                if now >= p.deadline:
                    p.expired = True
                elif p.deadline - now <= LAST_CHANCE:                       # last-chance alert-only fallback
                    p.rep = "alert"; p.total = p.sizes["alert"]; send_small(p, now, OFFS["udp_img"]); prev.pop(p.id, None)
                else:
                    alive.append(p)
            pending[:] = alive
            capname = cfg["cap"]
            C = gp if capname == "reactive" else float(ch["cap_" + capname][t] if capname != "oracle" else ch["future_true"][t])
            t0 = time.perf_counter()
            labels = plan_representations(now, pending, locked, C, st["B0"] if cfg["b0"] else 0.0, lam, prev)
            plan_ms.append((time.perf_counter() - t0) * 1000.0)
            for p in pending:
                new = labels[p.id]; old = prev.get(p.id)
                if old is not None and old != new:
                    switches += 1
                prev[p.id] = new
            room = (C * H_COMMIT - st["B0"]) if cfg["b0"] else C * REPLAN_STEPS * DT
            cands = sorted([i for i in locked] + [p for p in pending if labels[p.id] in ("roi", "full")],
                           key=lambda i: i.deadline)
            for it in cands:
                if room <= 0: break
                rep = it.rep if it.rep else labels[it.id]
                remaining = it.sizes[rep] - (it.committed if it.rep else 0.0)
                while room > 0 and remaining > 1e-6:
                    nb = commit(it, rep, min(CHUNK, remaining)); room -= nb; remaining -= nb
            c_tr[t:t + REPLAN_STEPS] = C
        # 4. transport
        d = pipe.step(now, ch["goodput"][t], ch["loss"][t], st["B0"])
        if st["B0"] > 0:
            gp = 0.9 * gp + 0.1 * d / DT
        while d > 1e-9 and queue:
            ent = queue[0]; take = min(d, ent[1]); ent[1] -= take; d -= take; st["B0"] -= take
            it = ent[0]; it.delivered += take
            if ent[1] <= 1e-9:
                queue.popleft()
            if it.delivered >= it.total - 1e-6 and it.done is None:
                it.done = now + ONE_WAY
        b0_tr[t] = st["B0"]
    out = score(items, switches, plan_ms)
    if trace:
        out["b0_trace"] = b0_tr; out["c_trace"] = c_tr; out["items"] = items
    return out


def score(items, switches, plan_ms):
    util = 0.0; hit = dict(tel=[0, 0], alert=[0, 0], img=[0, 0]); lat = []; useful = 0.0; full_ok = [0, 0]
    tel_pairs = []; ev = []
    for it in items:
        ok = it.done is not None and it.done <= it.deadline
        hit[it.kind][1] += 1
        if ok:
            hit[it.kind][0] += 1
            if it.kind in ("tel", "alert"):
                util += it.value; useful += it.sizes["small"]
            else:
                util += it.value * Q_REP[it.rep]; useful += it.sizes[it.rep]
        if it.kind == "alert":
            lat.append(it.done - it.t_gen if it.done is not None else np.inf)
        if it.kind == "tel" and it.done is not None:
            tel_pairs.append((it.done, it.t_gen))
        if it.kind == "img" and it.rep == "full":
            full_ok[1] += 1; full_ok[0] += int(ok)
    # Age of Information of the telemetry stream
    grid = np.arange(0, T_SIM, DT); aoi = grid.copy()
    if tel_pairs:
        tel_pairs.sort(); dts = np.array([p[0] for p in tel_pairs]); gens = np.maximum.accumulate([p[1] for p in tel_pairs])
        j = np.searchsorted(dts, grid, side="right") - 1
        aoi = np.where(j >= 0, grid - gens[np.maximum(j, 0)], grid)
    return dict(utility=util, tel_hit=hit["tel"][0] / hit["tel"][1], alert_hit=hit["alert"][0] / max(hit["alert"][1], 1),
                img_hit=hit["img"][0] / hit["img"][1], full_completion=full_ok[0] / max(full_ok[1], 1),
                aoi_mean=float(aoi.mean()), aoi_peak=float(aoi.max()), goodput_KBps=useful / T_SIM / 1024.0,
                osc_per_min=switches / (T_SIM / 60.0), plan_ms=float(np.mean(plan_ms)) if plan_ms else 0.0,
                alert_lat=lat)
