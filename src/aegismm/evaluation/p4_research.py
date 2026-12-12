"""Estimator studies of Phase 4: fill hazards, queue position, toxic flow and the arrival intensity of the analytical
control. Evaluation only. Estimators are fitted on the `fit` seeds and judged on the `holdout` seeds; whether a better
estimate also makes money is a separate question, answered on the `pilot` seeds by `economic`.

A window is one (decision, side) with a working order. It lasts until the next decision (250 ms). A new order is live
only after it reaches the venue, so its exposure is shorter than the window. The order is never cancelled inside a
window by the strategy, because cancels are sent at decisions; a fill ends the exposure."""
from __future__ import annotations

import math
import random
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from multiprocessing import get_context
from pathlib import Path

from ..agent.catalog import HYBRID_IDS
from ..agent.competition import CompetitionTracker
from ..agent.fillmodel import key_of
from ..agent.research import HAZARD_FIELDS, GlftPolicy, S4Variant, SizedS2, Variant, hazard_x, logistic_x, queue_ahead, signed_x
from ..domain import BUY, SELL, US, BookUpdate
from ..quant.glft import fit_intensity
from ..quant.queueing import HazardModel, cumulative_incidence
from ..quant.toxicity import LogisticLoss, PressureFilter, fit_rho, fit_scale, pr_area
from ..sim.scenarios import TUNE_REGIMES
from .metrics import percentile
from .p4_config import P4, origin, read, write
from .p4_run import Task, code_guard, perturbation, play
from .p4_stats import boot_ci, contrast, summary
from .p4_stats import select as rows_of
from .runner import BOT_OWNER0, BotSpec, EpisodeSession

WINDOW_S = 0.25
FIT_SEEDS, HOLDOUT_SEEDS = 20, 20
Z95 = 1.96


class _Life:
    """Venue-side life of our orders: acceptance, removal and first fill."""

    def __init__(self, owner: int) -> None:
        self.o, self.start, self.end, self.fill = owner, {}, {}, {}

    def __call__(self, row) -> None:
        if row[0] == "cmd" and row[3] == self.o:
            (self.start if row[2] == "limit" else self.end).setdefault(row[4], row[1])
        elif row[0] == "fill" and self.o in (row[5], row[7]):
            self.fill.setdefault(row[6] if row[5] == self.o else row[8], row[1])


def _true_ahead(ex, owner: int, cid: int) -> int | None:
    """Exact lots queued before our order at the venue. Hidden from the agent; used only to score the estimator."""
    o = ex.book.orders.get((owner, cid))
    if o is None or not o.live:
        return None
    n = 0
    for other in ex.book.levels[o.price]:
        if other is o:
            return n
        n += other.rem if other.live else 0
    return None


def collect(cfg, spec: BotSpec, rival: BotSpec | None, regime: str, seed: int, perturb: str) -> dict:
    """Windows, order lives, trade tape and forward moves of one episode."""
    life, trk, filt = _Life(BOT_OWNER0), CompetitionTracker(), PressureFilter(0.1)
    bots = [spec] + ([rival] if rival else [])
    s = EpisodeSession(cfg, regime, seed, bots, perturb=perturbation(Task("x", regime, seed, ("x",), perturb=perturb)), sink=life)
    eng, ex, fm = s.live[0][0].engine, s.ex, spec_model(spec)
    rows, tape, prev = [], [], eng._observe
    horizon = int(spec.cfg.horizon_s * US)                        # that of the forecast and of the incumbent's loss labels
    epoch = [0]

    def public(ev, now, orders, ep):
        trk.on_public(ev, now, orders, ep)
        if ep != epoch[0]:
            epoch[0] = ep
            filt.reset()
        if not isinstance(ev, BookUpdate):
            filt.update(ev.ts / 1e6, ev.aggressor)
            tape.append((ev.ts / 1e6, ev.aggressor))
        if prev is not None:
            prev(ev, now, orders, ep)

    eng._observe, eng.policy.needs_context = public, True          # the context is derived state; building it changes nothing
    finish = eng.finish

    def wrapped(p, quote):
        before = {d: eng.orders.working(d) for d in (BUY, SELL)}
        ages = {d: (p.now - w.sent_ts) / 1e6 if w else 0.0 for d, w in before.items()}
        acts = finish(p, quote)
        v = p.view
        if v is None:
            return acts
        for d in (BUY, SELL):
            w = eng.orders.working(d)
            if w is None:
                continue
            kept = before[d] is w
            depth = max(0, v.level(d, w.price) - (w.remaining if kept else 0))
            est = queue_ahead(v, d, w.price, kept, trk, eng.orders)
            rows.append({"t": p.now, "d": d, "cid": w.cid, "kept": kept, "delta": d * (v.mid - w.price), "dist": v.dist(d, w.price),
                         "pm": fm.p(key_of(d, v.dist(d, w.price), depth, kept))[0], "x": hazard_x(v, d, w.price, trk, kept, ages[d] if kept else 0.0, est),
                         "depth": depth, "est": est, "known": trk.ahead(w.cid) is not None, "true": _true_ahead(ex, BOT_OWNER0, w.cid) if kept else None,
                         "m0": v.mid, "a0": v.alpha, "L": v.loss(d, v.dist(d, w.price)), "f": filt.predict(p.now / 1e6),
                         "lx": logistic_x(v), "z": trk.z(d, p.now)[0], "vt": v.V * v.tau})
        return acts

    eng.finish = wrapped
    s.k.run(s.T)
    s.finalize()
    out = []
    for r in rows:
        a, e, f = life.start.get(r["cid"]), life.end.get(r["cid"]), life.fill.get(r["cid"])
        t1 = r["t"] + int(WINDOW_S * US)
        if t1 > s.T or a is None or (BOT_OWNER0, r["cid"]) not in ex.book.orders:         # refused orders never rested
            continue
        hit = f is not None and r["t"] < f <= t1
        lo, hi = max(r["t"], a), min(x for x in (t1, f, e) if x is not None)
        mh = ex.mid_at(r["t"] + horizon) if r["t"] + horizon <= s.T else None
        out.append({**{k: v for k, v in r.items() if k != "cid"}, "live": max(0.0, (hi - lo) / 1e6), "hit": int(hit),
                    "move": None if mh is None else mh - r["m0"]})
    lives = []
    for cid, a in life.start.items():
        ends = [(t, k) for t, k in ((life.fill.get(cid), "fill"), (life.end.get(cid), "cancel")) if t is not None]
        t, k = min(ends) if ends else (s.T, "censored")
        lives.append(((t - a) / 1e6, k))
    return {"regime": regime, "seed": seed, "rows": out, "lives": lives, "tape": tape}


def spec_model(spec: BotSpec):
    return spec.rl.fill_model if spec.rl is not None else spec.fill_model


_G: dict = {}


def _init(cfg, specs) -> None:
    _G.update(cfg=cfg, specs=specs)


def _collect(job) -> dict:
    who, rival, regime, seed, pert = job
    return {"who": who, "rival": rival, **collect(_G["cfg"], _G["specs"][who], _G["specs"][rival] if rival else None, regime, seed, pert)}


def probes(p: P4) -> dict[str, BotSpec]:
    """`random` gives randomized support over legal behaviours; `s4_tuned` is an on-policy check; `tight` is a rival."""
    import dataclasses
    from ..agent.selector import SelectorSpec
    ref = p.bots["s5h"]
    rnd = dataclasses.replace(ref, name="random", rl=SelectorSpec("hybrid", ref.rl.children, ref.rl.fill_model, "random"))
    return {"random": rnd, "s4_tuned": p.bots["s4_tuned"],
            "tight": BotSpec("opp_tight", dataclasses.replace(p.cfg.agent, policy="s0", h0=1.0))}


SETS = {"random": ("random", None), "random_vs_rival": ("random", "tight"), "s4_tuned": ("s4_tuned", None)}


def gather(p: P4, split: str, n: int, workers: int, sets=tuple(SETS)) -> dict[str, list[dict]]:
    jobs = [(*SETS[k], r, s, "train" if s % 2 else "none") for k in sets for s in p.seeds(split, n) for r in TUNE_REGIMES]
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn"), initializer=_init, initargs=(p.cfg, probes(p))) as ex:
        res = list(ex.map(_collect, jobs, chunksize=2))
    out = defaultdict(list)
    for k, j, r in zip((k for k in sets for _ in range(n * len(TUNE_REGIMES))), jobs, res):
        out[k].append(r)
    return out


# ====================================================================== fill probability
def _logloss(q: float, y: int) -> float:
    q = min(1 - 1e-6, max(1e-6, q))
    return -(math.log(q) if y else math.log(1 - q))


def calibration(eps: list[dict], models: dict) -> dict:
    """Brier score, log loss, reliability by decile and per stratum; uncertainty over whole seeds."""
    out, per = {}, {m: defaultdict(lambda: [0.0, 0]) for m in models}
    n = sum(len(e["rows"]) for e in eps)
    for name, f in models.items():
        q = [(f(r), r["hit"], e["seed"], r) for e in eps for r in e["rows"]]
        for v, y, s, _ in q:
            per[name][s][0] += (v - y) ** 2
            per[name][s][1] += 1
        srt, dec = sorted(q, key=lambda t: t[0]), []
        for i in range(10):
            part = srt[i * n // 10:(i + 1) * n // 10]
            dec.append({"predicted": sum(t[0] for t in part) / len(part), "observed": sum(t[1] for t in part) / len(part), "n": len(part)})
        strata = defaultdict(list)
        for v, y, _, r in q:
            strata[f"dist{max(-1, min(2, r['dist']))}-{'kept' if r['kept'] else 'new'}"].append((v, y))
        out[name] = {"brier": sum((v - y) ** 2 for v, y, *_ in q) / n, "log_loss": sum(_logloss(v, y) for v, y, *_ in q) / n,
                     "mean_predicted": sum(t[0] for t in q) / n, "observed": sum(t[1] for t in q) / n,
                     "ece": sum(abs(d["predicted"] - d["observed"]) * d["n"] for d in dec) / n, "deciles": dec,
                     "strata": {k: {"n": len(v), "predicted": sum(a for a, _ in v) / len(v), "observed": sum(b for _, b in v) / len(v)}
                                for k, v in sorted(strata.items())}}
    base = next(iter(models))
    for name in models:
        if name != base:
            d = {s: per[name][s][0] / per[name][s][1] - per[base][s][0] / per[base][s][1] for s in per[name]}
            out[name]["brier_minus_" + base] = boot_ci(d, 2000)
    out["n"] = n
    return out


def shift(prob: float, b: float, z: float) -> float:
    return prob if b == 0 or not 0 < prob < 1 else 1 / (1 + math.exp(-(math.log(prob / (1 - prob)) - b * z)))


def queue_error(eps: list[dict]) -> dict:
    """Tracked queue estimate against the venue truth, and against simply reading the displayed size."""
    r = [(x["est"], x["depth"], x["true"]) for e in eps for x in e["rows"] if x["true"] is not None and x["known"]]
    kept = sum(1 for e in eps for x in e["rows"] if x["true"] is not None)
    n = len(r)
    f = lambda i: {"mae": sum(abs(t[i] - t[2]) for t in r) / n, "bias": sum(t[i] - t[2] for t in r) / n,
                   "exact": sum(abs(t[i] - t[2]) < 0.5 for t in r) / n}
    return {"n": n, "coverage": n / kept, "mean_true": sum(t[2] for t in r) / n, "tracked": f(0), "displayed": f(1)}


# ====================================================================== both sides at once, and orders of several lots
def joint_fills(eps: list[dict], gamma: float) -> dict | None:
    """Windows with a bid and an ask working. S4 charges inventory risk with P(both fill) = 0, which overstates the cost by
    a P(both), a = gamma V tau. Dependence is the covariance of fill minus predicted probability inside an episode: neither a
    mixture of busy and quiet windows nor a fill model that is wrong on average for an episode can look like dependence."""
    per = defaultdict(list)
    for e in eps:
        g = defaultdict(dict)
        for r in e["rows"]:
            g[r["t"]][r["d"]] = r
        w = [(w[BUY], w[SELL]) for w in g.values() if len(w) == 2]
        if w:
            eb, ea = (sum(x[i]["hit"] - x[i]["pm"] for x in w) / len(w) for i in (0, 1))
            per[e["seed"]] += [(b["hit"], a["hit"], b["pm"], a["pm"], b["vt"], eb, ea) for b, a in w]
    x = [t for v in per.values() for t in v]
    if not x or len(per) < 2:
        return None
    m = lambda f, v=x: sum(f(*t) for t in v) / len(v)
    pb, pa = m(lambda b, a, *_: b), m(lambda b, a, *_: a)
    return {"n": len(x), "bid": pb, "ask": pa, "both": m(lambda b, a, *_: b * a), "bounds": [max(0.0, pb + pa - 1), min(pb, pa)],
            "independent": m(lambda b, a, qb, qa, *_: qb * qa),
            "covariance": boot_ci({s: m(lambda b, a, qb, qa, _, eb, ea: (b - qb - eb) * (a - qa - ea), v) for s, v in per.items()}, 2000),
            "overstated_cost_ticks": gamma * m(lambda b, a, qb, qa, vt, *_: vt * b * a)}


SIZES = ((2, 2), (1, 3))


def executed(cfg, spec: BotSpec, regime: str, seed: int, perturb: str) -> list[tuple[int, int]]:
    """(lots sent, lots executed) of every accepted order."""
    sent, done = {}, defaultdict(int)

    def sink(row) -> None:
        if row[0] == "cmd" and row[2] == "limit" and row[3] == BOT_OWNER0:
            sent[row[4]] = row[7]
        elif row[0] == "fill":
            for o, c in ((row[5], row[6]), (row[7], row[8])):
                if o == BOT_OWNER0:
                    done[c] += row[4]
    s = EpisodeSession(cfg, regime, seed, [spec], perturb=perturbation(Task("x", regime, seed, ("x",), perturb=perturb)), sink=sink)
    s.k.run(s.T)
    s.finalize()
    return [(n, done[c]) for c, n in sent.items() if (BOT_OWNER0, c) in s.ex.book.orders]      # refused orders never rested


def _executed(job) -> list[tuple[int, int]]:
    (up, down), regime, seed, pert = job
    return executed(_G["cfg"], _G["specs"][f"{up}-{down}"], regime, seed, pert)


def quantity_outcomes(orders: list[tuple[int, int]]) -> dict:
    """Per order size: Pr(X >= j), E X and E X^2 = sum (2j - 1) Pr(X >= j), and how often a touched order is cut short."""
    out = {}
    for n in sorted({n for n, _ in orders}):
        x = [d for m, d in orders if m == n]
        tail = [sum(v >= j for v in x) / len(x) for j in range(1, n + 1)]
        hit = [v for v in x if v]
        out[str(n)] = {"orders": len(x), "at_least": tail, "mean": sum(tail), "second_moment": sum((2 * j - 1) * t for j, t in enumerate(tail, 1)),
                       "partial_share": sum(v < n for v in hit) / len(hit) if hit else None}
    return out


def stage_sizes(p: P4, split: str, n: int, workers: int) -> dict:
    import dataclasses
    s2 = p.bots["s2_fee"]
    specs = {f"{u}-{d}": dataclasses.replace(s2, name=f"size:{u}-{d}", factory=partial(SizedS2, s2.cfg, u, d)) for u, d in SIZES}
    jobs = [(z, r, s, "train" if s % 2 else "none") for z in SIZES for s in p.seeds(split, n) for r in TUNE_REGIMES]
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn"), initializer=_init, initargs=(p.cfg, specs)) as ex:
        res = list(ex.map(_executed, jobs, chunksize=2))
    return {f"{u}-{d}": quantity_outcomes([t for j, r in zip(jobs, res) if j[0] == (u, d) for t in r]) for u, d in SIZES}


# ====================================================================== toxic flow
def toxicity(fit: list[dict], hold: list[dict]) -> tuple[dict, dict]:
    """Common labels: our fills inside the window, residual e = d[(m(t+h) - m0) - alpha0] at the horizon h of the forecast
    alpha0, which is also the horizon of the incumbent's own loss labels. The event is e < 0.
    Every score is turned into a probability by a one-feature logistic fit on the fit split, so ranking and calibration
    are compared on equal terms."""
    def events(eps):
        return [(e["seed"], r, r["d"] * (r["move"] - r["a0"])) for e in eps for r in e["rows"] if r["hit"] and r["move"] is not None]
    tr, te = events(fit), events(hold)
    rho, rho_loss = fit_rho([e["tape"] for e in fit])
    lag = [(2 * r["f"] - 1, r["move"]) for e in fit for r in e["rows"] if r["move"] is not None and r["d"] == BUY]
    u = fit_scale(lag)
    models = {d: LogisticLoss.fit([(signed_x(r["lx"], d), y) for _, r, y in tr if r["d"] == d]) for d in (BUY, SELL)}
    flow_fit = [(abs(r["lx"][0]), -y) for _, r, y in tr]          # S4 subtracts the expected loss E[-e], gains included
    kappa = max(0.0, fit_scale(flow_fit))
    scores = {"residual_L": lambda r: r["L"], "abs_flow": lambda r: abs(r["lx"][0]), "signed_flow": lambda r: -r["d"] * r["lx"][0],
              "filter": lambda r: -r["d"] * (2 * r["f"] - 1), "logistic": lambda r: models[r["d"]].p(signed_x(r["lx"], r["d"])),
              "none": lambda r: 0.0}
    out = {"events_fit": len(tr), "events_holdout": len(te), "prevalence": sum(y < 0 for *_, y in te) / len(te),
           "mean_loss": sum(max(0.0, -y) for *_, y in te) / len(te), "rho": rho, "rho_log_loss": rho_loss, "filter_scale_u": u,
           "flow_ticks": kappa, "estimators": {}}
    for n, f in scores.items():
        try:
            cal = LogisticLoss.fit([((f(r),), y) for _, r, y in tr], lam=1e-4).p if n != "none" else None
        except ValueError:
            cal = None
        base = sum(y < 0 for *_, y in tr) / len(tr)
        q = [(cal((f(r),)) if cal else base, int(y < 0), s, max(0.0, -y), f(r)) for s, r, y in te]
        per, ref = defaultdict(list), defaultdict(list)
        for v, y, s, *_ in q:
            per[s].append((v - y) ** 2)
            ref[s].append((base - y) ** 2)
        d = {s: sum(per[s]) / len(per[s]) - sum(ref[s]) / len(ref[s]) for s in per}
        out["estimators"][n] = {"pr_area": pr_area([(v, y) for v, y, *_ in q]), "brier": sum((v - y) ** 2 for v, y, *_ in q) / len(q),
                                "log_loss": sum(_logloss(v, y) for v, y, *_ in q) / len(q),
                                "rank_corr_with_loss": _spearman([t[4] for t in q], [t[3] for t in q]),
                                "brier_minus_constant": boot_ci(d, 2000) if n != "none" else None}
    par = {"rho": rho, "u": u, "flow_ticks": kappa, "logistic": {str(d): {"mean": m.mean, "scale": m.scale, "beta": m.beta, "mu1": m.mu1,
                                                                          "mu0": m.mu0} for d, m in models.items()}}
    return out, par


def _ranks(x: list) -> list:
    o, r, i = sorted(range(len(x)), key=x.__getitem__), [0.0] * len(x), 0
    while i < len(o):
        j = i
        while j < len(o) and x[o[j]] == x[o[i]]:
            j += 1
        for k in o[i:j]:
            r[k] = (i + j - 1) / 2
        i = j
    return r


def _spearman(a: list, b: list) -> float | None:
    ra, rb = _ranks(a), _ranks(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    va, vb = sum((x - ma) ** 2 for x in ra), sum((x - mb) ** 2 for x in rb)
    return None if va == 0 or vb == 0 else sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / math.sqrt(va * vb)


# ====================================================================== arrival intensity
def intensity(fit: list[dict], hold: list[dict]) -> dict:
    """A exp(-k delta) with delta the distance from the decision mid, by exposure likelihood, checked out of sample."""
    def agg(eps):
        g = defaultdict(lambda: [0.0, 0])
        for e in eps:
            for r in e["rows"]:
                g[r["delta"]][0] += r["live"]
                g[r["delta"]][1] += r["hit"]
        return [(d, x, n) for d, (x, n) in sorted(g.items())]
    A, k, info = fit_intensity([(d, x, n) for d, x, n in agg(fit) if 0 < d <= 5])
    rows = [{"delta": d, "live_s": x, "fills": n, "observed_rate": n / x if x else None, "predicted_rate": A * math.exp(-k * d)}
            for d, x, n in agg(hold) if 0 < d <= 5]
    return {"A": A, "k": k, "fit": info, "holdout": rows}


def stage_estimators(p: P4, out: Path, ctx: dict, workers: int | None = None) -> None:
    W = workers or p.workers
    fit, hold = gather(p, "fit", FIT_SEEDS, W), gather(p, "holdout", HOLDOUT_SEEDS, W)
    rng = random.Random(1)
    haz = {}
    for tag, sets in (("hazard", ("random",)), ("hazard_with_rival", ("random", "random_vs_rival"))):
        rows = [(r["x"], r["live"], r["hit"]) for s in sets for e in fit[s] for r in e["rows"] if r["live"] > 0]
        haz[tag] = HazardModel.fit(HAZARD_FIELDS, rng.sample(rows, min(60_000, len(rows))))
    sub = 0.002
    prob = lambda m: lambda r: m.p(r["x"], WINDOW_S - (0.0 if r["kept"] else sub))
    models = {"fill_model": lambda r: r["pm"], "refill_b0.25": lambda r: shift(r["pm"], 0.25, r["z"]),
              "refill_b0.5": lambda r: shift(r["pm"], 0.5, r["z"]), **{k: prob(m) for k, m in haz.items()}}
    tox, par = toxicity(fit["random"], hold["random"])
    inten = {s: intensity(fit[s], hold[s]) for s in ("random", "random_vs_rival")}
    grid = [0.25, 0.5, 1.0, 2.0, 5.0, 10.0]
    inc = {s: {"grid_s": grid, "fill": cumulative_incidence([x for e in hold[s] for x in e["lives"]], grid),
               "cancel": cumulative_incidence([x for e in hold[s] for x in e["lives"]], grid, "cancel"),
               "naive_fill_share": [_naive([x for e in hold[s] for x in e["lives"]], g) for g in grid],
               "orders": sum(len(e["lives"]) for e in hold[s])} for s in hold}
    code_guard(ctx)()
    write(out / "estimators.json", {
        "made_by": origin(p.cfg, ctx["code"], {**probes(p), "s2_fee": p.bots["s2_fee"]}),
        "fit_seeds": [p.seeds("fit")[0], p.seeds("fit")[FIT_SEEDS - 1]], "holdout_seeds": [p.seeds("holdout")[0], p.seeds("holdout")[HOLDOUT_SEEDS - 1]],
        "window_s": WINDOW_S, "horizon_s": p.bots["s4_tuned"].cfg.horizon_s, "fill": {s: calibration(hold[s], models) for s in hold}, "queue": {s: queue_error(hold[s]) for s in hold},
        "joint": {s: joint_fills(hold[s], p.bots["s4_tuned"].cfg.gamma) for s in hold}, "sizes": stage_sizes(p, "holdout", HOLDOUT_SEEDS, W),
        "incidence": inc, "toxicity": tox, "toxicity_on_policy": toxicity(fit["s4_tuned"], hold["s4_tuned"])[0], "intensity": inten,
        "parameters": {"hazard": {k: m.to_json() for k, m in haz.items()}, "toxicity": par,
                       "intensity": {"A": inten["random"]["A"], "k": inten["random"]["k"]}}})


def _naive(lives, t: float) -> float | None:
    """Share filled by t among orders that were not cancelled by t: the estimate that ignores competing cancels."""
    keep = [1 if k == "fill" and d <= t else 0 for d, k in lives if d > t or k == "fill"]
    return sum(keep) / len(keep) if keep else None


# ====================================================================== economic value (pilot seeds)
# Inputs of the frozen S5H by meaning; together they are the whole observation. A removed group is replaced by its
# training average, which shows what this network relies on, not what a network trained without the group would earn.
INPUT_GROUPS = {
    "inventory": ("q/Q", "|q|/Q", "ub/Q", "ua/Q", "room_bid/2Q", "room_ask/2Q", "pending_cancel_bid", "pending_cancel_ask", "credit_ok", "as_shift/2"),
    "clock": ("elapsed/T", "tau/cap", "drain"),
    "moves": ("move_1s/2", "move_1s_ok", "move_5s/4", "move_5s_ok", "move_20s/8", "move_20s_ok"),
    "book": ("spread/4", "wmid-mid", "log_bid_size", "log_ask_size", "log_bid_depth", "log_ask_depth"),
    "signals": ("flow", "ofi", "alpha/2", "loss_bid/2", "loss_ask/2", "loss_weight_bid", "loss_weight_ask"),
    "volatility": ("sqrt_V", "log_V_ratio"),
    "orders": ("bid_live", "ask_live", "bid_sent", "ask_sent", "bid_dist/4", "ask_dist/4", "bid_age", "ask_age", "bid_touch_moved", "ask_touch_moved"),
    "transport": ("recv_age", "source_age", "trade_age", "tokens", "fill_rate", "signed_fills"),
    "children": ("s2_bid/4", "s2_ask/4", "s3a_bid/4", "s3a_ask/4", "s4_bid/4", "s4_ask/4", "s4_has_bid", "s4_has_ask")}
ACTION_GROUPS = {"one_sided": ("s4_bid_only", "s4_ask_only", "s2_fee_bid_only", "s2_fee_ask_only"), "width": ("s2_fee_wide", "s2_fee_tight"),
                 "forecast": ("s3_alpha", "s3_full"), "s2_family": ("s2_fee", "s2_fee_wide", "s2_fee_tight", "s2_fee_bid_only", "s2_fee_ask_only"),
                 "keep": ("keep",)}


def economic_bots(p: P4, est: dict) -> tuple[dict[str, BotSpec], dict[str, str]]:
    """-> (bots, group of each bot). One term of S4_tuned is replaced at a time; everything else is identical."""
    import dataclasses
    base, par = p.bots["s4_tuned"], est["parameters"]
    tp = par["toxicity"]
    logi = {int(d): LogisticLoss(*(tuple(m[k]) for k in ("mean", "scale", "beta")), m["mu1"], m["mu0"]) for d, m in tp["logistic"].items()}
    hz = {k: HazardModel(tuple(m["names"]), tuple(m["mean"]), tuple(m["scale"]), tuple(m["beta"])) for k, m in par["hazard"].items()}
    var = {"base": Variant(), "loss_zero": Variant(loss="zero"), "loss_flow": Variant(loss="flow", flow_ticks=tp["flow_ticks"]),
           "loss_logistic": Variant(loss="logistic", logistic=logi), "alpha_zero": Variant(alpha="zero"),
           "alpha_filter": Variant(alpha="filter", rho=tp["rho"] or 0.1, u=tp["u"]), "refill_b0.25": Variant(prob="refill", b=0.25),
           "refill_b0.5": Variant(prob="refill", b=0.5), "hazard": Variant(prob="hazard", hazard=hz["hazard"])}
    bots, group = {}, {}
    for n, v in var.items():
        bots[f"s4:{n}"] = dataclasses.replace(base, name=f"s4:{n}", factory=partial(S4Variant, base.cfg, base.fill_model, v))
        group[f"s4:{n}"] = "s4_terms"
    flat = dataclasses.replace(base.cfg, beta=(0.0, 0.0, 0.0))    # alpha_zero keeps loss labels learned under the fitted forecast;
    bots["s4:no_forecast"] = dataclasses.replace(base, name="s4:no_forecast", cfg=flat, factory=partial(S4Variant, flat, base.fill_model, Variant()))
    group["s4:no_forecast"] = "s4_terms"                          # this control learns them without any forecast
    A, k = par["intensity"]["A"], par["intensity"]["k"]
    for g in (0.001, 0.004, 0.01):
        bots[f"glft:{g}"] = dataclasses.replace(base, name=f"glft:{g}", factory=partial(GlftPolicy, base.cfg, A, k, g))
        bots[f"s4:gamma{g}"] = dataclasses.replace(base, name=f"s4:gamma{g}", cfg=dataclasses.replace(base.cfg, gamma=g))
        group[f"glft:{g}"] = group[f"s4:gamma{g}"] = "glft"
    learned = p.bots["s5h"]
    add = lambda n, g, **kw: (bots.update({n: dataclasses.replace(learned, name=n, rl=dataclasses.replace(learned.rl, **kw))}), group.update({n: g}))
    add("s5h:base", "s5h_inputs")
    for n, names in INPUT_GROUPS.items():
        add(f"s5h:no_{n}", "s5h_inputs", zeroed=names)
    for n, ids in ACTION_GROUPS.items():
        add(f"s5h:ban_{n}", "s5h_actions", banned=tuple(HYBRID_IDS.index(i) for i in ids))
    s2 = p.bots["s2_fee"]
    for up, down in ((1, 1), (1, 2), (2, 2), (1, 3)):
        n = f"size:{up}-{down}"
        bots[n] = dataclasses.replace(s2, name=n, factory=partial(SizedS2, s2.cfg, up, down))
        group[n] = "size"
    return bots, group


def stage_economic(p: P4, out: Path, ctx: dict) -> None:
    est = read(out / "estimators.json")
    bots, group = economic_bots(p, est)
    tasks = [Task(f"econ_{u}", r, s, (n,), perturb=u) for u in ("none", "stress") for s in p.seeds("pilot") for r in TUNE_REGIMES for n in bots]
    rows, made = play(p, ctx, bots, tasks, out / "shards" / "economic", chunk=40)
    ref = {"s4_terms": "s4:base", "s5h_inputs": "s5h:base", "s5h_actions": "s5h:base", "glft": "s4:gamma0.004", "size": "size:1-1"}
    res = {}
    for u in ("none", "stress"):
        R = rows_of(rows, perturb=u)
        res[u] = {n: {"group": group[n], **{k: v for k, v in summary(rows_of(R, policy=n)).items() if k != "by_class"},
                      "vs_reference": None if n == ref[group[n]] else contrast(R, n, ref[group[n]])} for n in bots}
    write(out / "economic.json", {"split": "pilot", "made_by": made, "reference": ref, "panels": res})


def median(x: list) -> float:
    return percentile(x, 0.5)
