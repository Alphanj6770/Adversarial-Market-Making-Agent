"""Which frozen policy is best under which score? Reads stored episodes only: no simulator, no policy, no promotion.

A score is J = mean profit - sum_i price_i * risk_i, or match points. A price is stated as the share theta of the incumbent's
profit that its penalty takes: price_i = theta_i * profit_H / risk_H,i. Not trading scores 0, so shares that add up to more
than 1 would rank "do nothing" above the incumbent. With one penalty the gain over the incumbent is

    J(b) - J(H) = profit_H * ((profit_b / profit_H - 1) - theta * (risk_b / risk_H - 1)),

linear in theta: theta = 0 is plain profit, and at theta = 1 the sign is that of the difference in profit per unit of risk (for
volatility: Sharpe). Whole seeds are resampled, the same ones for every policy."""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import math
import random
from collections import defaultdict
from pathlib import Path

from .metrics import percentile

RISKS = ("volatility", "inventory", "drawdown", "tail")
UNITS = {"volatility": "tick of SD", "inventory": "lot of RMS inventory", "drawdown": "tick of mean drawdown", "tail": "tick of mean loss in the worst 5 %"}
COLUMNS = ("panel", "policy", "regime", "rival", "seat", "seed", "pnl_sub", "rival_pnl_sub", "int_q2", "max_dd")
SUB, SESSION_S, DRAWS, SEED, ALPHA = 100, 150.0, 10_000, 1717, 0.05
GRID = [i / 20 for i in range(21)]
INCUMBENT = "s5h"
PANELS = {"phase4_match": "matches, 30 seeds, 9 shared rivals", "check4_core": "matches, 32 other seeds, 4 shared rivals",
          "check4_nominal": "alone in the market", "check4_stress": "alone, randomized stress markets"}
ROWS = {
    "results/objectives/phase4_rows.csv.gz": "7e9d6cae7ed85bfc2652d7728513f2d6601bb58a6e810ba26b0252f34c640013",
    "results/objectives/check4_rows.csv.gz": "0f7d400dc7afce131966d34e0e13ef7b02fa135119bfdd3b2ddc55f1b263e4ac",
}                                                                # path: SHA-256, written by scripts/objective_rows.py


class ObjectiveError(ValueError):
    pass


def read_rows(path: Path, sha256: str | None = None) -> list[dict]:
    raw = Path(path).read_bytes()
    if sha256 and hashlib.sha256(raw).hexdigest() != sha256:
        raise ObjectiveError(f"{path} is not the pinned evidence")
    rd = csv.DictReader(io.StringIO(gzip.decompress(raw).decode()))
    if tuple(rd.fieldnames or ()) != COLUMNS:
        raise ObjectiveError(f"{path}: unexpected columns")
    out = []
    for r in rd:
        r = {**r, "seat": int(r["seat"]), "seed": int(r["seed"]), "pnl_sub": int(r["pnl_sub"]), "int_q2": float(r["int_q2"]), "max_dd": float(r["max_dd"]),
             "rival_pnl_sub": int(r["rival_pnl_sub"]) if r["rival_pnl_sub"] else None}
        if not (math.isfinite(r["int_q2"]) and math.isfinite(r["max_dd"])) or r["int_q2"] < 0 or r["max_dd"] < 0:
            raise ObjectiveError(f"impossible value in {r}")
        out.append(r)
    return out


def evidence(root: Path) -> list[dict]:
    return [r for f, sha in ROWS.items() for r in read_rows(root / f, sha)]


class Sample:
    """One policy on one panel. Sums per seed, so a resample is a vector of seed counts."""

    def __init__(self, rows: list[dict], seeds: list[int]) -> None:
        at, by = {s: i for i, s in enumerate(seeds)}, defaultdict(list)
        for r in rows:
            by[at[r["seed"]]].append(r)
        self.n, self.k = len(rows), len(seeds)
        x = lambda r: r["pnl_sub"] / SUB
        per = lambda f: [math.fsum(map(f, by[i])) / len(by[i]) for i in range(self.k)]
        self.mean, self.square, self.drawdown = per(x), per(lambda r: x(r) ** 2), per(lambda r: r["max_dd"])
        self.inventory = per(lambda r: math.sqrt(r["int_q2"] / SESSION_S))
        self.sorted = sorted((x(r), at[r["seed"]]) for r in rows)
        self.match = all(r["rival_pnl_sub"] is not None for r in rows)
        if self.match:
            d = lambda r: r["pnl_sub"] - r["rival_pnl_sub"]
            self.points = per(lambda r: (d(r) > 0) + 0.5 * (d(r) == 0))
            self.margins = sorted(((d(r), at[r["seed"]]) for r in rows), reverse=True)

    def stat(self, c: list[int]) -> dict:
        avg = lambda v: math.fsum(a * b for a, b in zip(c, v)) / self.k
        mu = avg(self.mean)
        left, tail = self.n, 0.0                                      # worst 5 %, in twentieths of an episode: fractional ES
        for x, i in self.sorted:
            take = min(left, 20 * c[i])
            tail, left = tail + take * x, left - take
            if not left:
                break
        out = {"profit": mu, "volatility": math.sqrt(max(0.0, avg(self.square) - mu * mu) * self.n / (self.n - 1)), "inventory": avg(self.inventory),
               "drawdown": avg(self.drawdown), "tail": -tail / self.n}
        return out | ({"points": avg(self.points)} if self.match else {})

    def shift(self, c: list[int], points: float) -> float:
        """The smallest cash gift per episode, in ticks, that lifts this policy's points to `points` (rival unchanged)."""
        need, got = points * self.n - 1e-9, 0
        for d, i in self.margins:
            got += c[i]
            if got >= need:
                return -d / SUB
        return -self.margins[-1][0] / SUB


class Panel:
    def __init__(self, name: str, incumbent: str, rows: list[dict]) -> None:
        keys = defaultdict(set)
        for r in rows:
            k = (r["seed"], r["regime"], r["rival"], r["seat"])
            if k in keys[r["policy"]]:
                raise ObjectiveError(f"{name}: {r['policy']} has {k} twice")
            keys[r["policy"]].add(k)
        if incumbent not in keys or any(v != keys[incumbent] for v in keys.values()):
            raise ObjectiveError(f"{name}: the policies were not played on the same episodes")
        self.name, self.incumbent, self.seeds = name, incumbent, sorted({k[0] for k in keys[incumbent]})
        if len(self.seeds) < 2 or len({sum(k[0] == s for k in keys[incumbent]) for s in self.seeds}) != 1:
            raise ObjectiveError(f"{name}: too few seeds or unequal seeds")
        self.rows = rows
        self.policies = {n: Sample([r for r in rows if r["policy"] == n], self.seeds) for n in keys}

    def at(self, c: list[int]) -> dict:
        s = {n: p.stat(c) for n, p in self.policies.items()}
        h = self.policies[self.incumbent]
        if h.match:                                                    # points in ticks, zero for the incumbent
            zero = h.shift(c, s[self.incumbent]["points"])
            for v in s.values():
                v["points_ticks"] = h.shift(c, v["points"]) - zero
        return s

    def point(self) -> dict:
        return self.at([1] * len(self.seeds))

    def resamples(self, draws: int = DRAWS, seed: int = SEED) -> list[dict]:
        rng, k, out = random.Random(seed), len(self.seeds), []
        for _ in range(draws):
            c = [0] * k
            for i in rng.choices(range(k), k=k):
                c[i] += 1
            out.append(self.at(c))
        return out


def priced(h: dict, risk: str) -> bool:
    return h["profit"] > 0 and h[risk] > 0


def gain(h: dict, b: dict, risk: str, theta: float) -> float:
    if not priced(h, risk):
        raise ObjectiveError(f"{risk} has no price here: the incumbent's profit or risk is not positive")
    return h["profit"] * ((b["profit"] / h["profit"] - 1) - theta * (b[risk] / h[risk] - 1))


def break_even(h: dict, b: dict, risk: str) -> tuple[str, float | None]:
    """For which shares theta >= 0 of this penalty does b beat the incumbent: always, never, below or above a share."""
    up, more = b["profit"] / h["profit"] - 1, b[risk] / h[risk] - 1
    if up == more == 0:
        return "tie", None
    if up >= 0 >= more:
        return "always", None
    if up <= 0 <= more:
        return "never", None
    return ("below" if up > 0 else "above"), up / more


def interval(v: list[float]) -> list[float]:
    return [percentile(v, 0.025), percentile(v, 0.975)]


def analyse(p: Panel, sims: list[dict]) -> dict:
    """Per challenger: profit, points, and for every risk its change, the break-even share and the largest share (grid 0.05) up to which
    the one-sided 95 % lower bound of the gain stays above zero. A nominal level for one policy and one score."""
    pt, h, out = p.point(), p.incumbent, {}
    for n in p.policies:
        if n == h:
            continue
        a, b, d = pt[h], pt[n], [s[n]["profit"] - s[h]["profit"] for s in sims]
        res = {"profit": {"ticks": b["profit"] - a["profit"], "relative": b["profit"] / a["profit"] - 1, "ci": interval(d), "lower": percentile(d, ALPHA)}, "risks": {}}
        for k in RISKS:
            change = {"change": b[k] - a[k], "ci": interval([s[n][k] - s[h][k] for s in sims])}
            if not all(priced(s[h], k) for s in (pt, *sims)):              # e.g. a worst 5 % that still earns money: a ratio means nothing
                res["risks"][k] = {"status": "no price: the incumbent's risk is not reliably positive", **change}
                continue
            held = None
            for t in GRID:
                if percentile([gain(s[h], s[n], k, t) for s in sims], ALPHA) <= 0:
                    break
                held = t
            better, share = break_even(a, b, k)
            res["risks"][k] = {"status": "ok", **change, "relative": b[k] / a[k] - 1, "better": better, "share": share, "held_to": held}
        if "points" in a:
            q, t = [s[n]["points"] - s[h]["points"] for s in sims], [s[n]["points_ticks"] for s in sims]
            res["points"] = {"difference": b["points"] - a["points"], "ci": interval(q), "ticks": b["points_ticks"], "ticks_lower": percentile(t, ALPHA)}
            res["mix"] = {k: tolerance(cells(p, n, k)) for k in ("profit", "points")}
        out[n] = res
    return out


def regrets(s: dict, h: str, cap: float, risks) -> dict:
    """Worst shortfall, in ticks, over profit, points and every mix of penalties whose shares add up to at most `cap`. The gain is
    linear in the shares and regret is convex, so the corners of that simplex are enough."""
    v = {n: [b["profit"] - s[h]["profit"], *(gain(s[h], b, k, cap) for k in risks), *([b["points_ticks"]] if "points_ticks" in b else [])] for n, b in s.items()}
    best = [max(x) for x in zip(*v.values())]
    return {n: max(m - x for m, x in zip(best, r)) for n, r in v.items()}


def custom(p: Panel, sims: list[dict], prices: dict[str, float]) -> dict:
    """An additive score with absolute prices: ticks of profit per unit of each risk."""
    if not prices or set(prices) - set(RISKS) or any(not math.isfinite(x) or x < 0 for x in prices.values()):
        raise ObjectiveError(f"prices must be finite, not negative and for {RISKS}")
    score = lambda s: s["profit"] - math.fsum(x * s[k] for k, x in prices.items())
    pt, h = p.point(), p.incumbent
    res = {n: {"score": score(pt[n]), "gain": score(pt[n]) - score(pt[h]), "ci": interval([score(s[n]) - score(s[h]) for s in sims])} for n in p.policies}
    return {"share": 1 - score(pt[h]) / pt[h]["profit"] if pt[h]["profit"] > 0 else None, "policies": dict(sorted(res.items(), key=lambda z: (-z[1]["score"], z[0] != h, z[0])))}


def tolerance(d: dict) -> float | None:
    """The smallest part of a uniform mix of cells that must move to the worst cell before the average gain `d` is zero.
    None: positive in every cell. 0: not positive to begin with."""
    v = sorted(d.values())
    need, moved = math.fsum(v) / len(v), 0.0
    if need <= 0:
        return 0.0
    if v[0] > 0:
        return None
    for x in reversed(v):
        step = min(1 / len(v), need / (x - v[0]))
        moved, need = moved + step, need - step * (x - v[0])
        if need <= 1e-12:
            break
    return moved


def cells(p: Panel, name: str, what: str) -> dict:
    """Average gain over the incumbent in every regime x rival cell."""
    value = (lambda r: r["pnl_sub"] / SUB) if what == "profit" else (lambda r: (r["pnl_sub"] > r["rival_pnl_sub"]) + 0.5 * (r["pnl_sub"] == r["rival_pnl_sub"]))
    got = defaultdict(lambda: defaultdict(list))
    for r in p.rows:
        if r["policy"] in (name, p.incumbent):
            got[r["regime"], r["rival"]][r["policy"]].append(value(r))
    return {k: math.fsum(v[name]) / len(v[name]) - math.fsum(v[p.incumbent]) / len(v[p.incumbent]) for k, v in got.items()}


def report(rows: list[dict], prices: dict[str, float] | None = None, draws: int = DRAWS) -> dict:
    out = {"purpose": "retrospective, on seeds that earlier studies already used; it promotes nothing", "incumbent": INCUMBENT, "draws": draws, "panels": {}}
    for name, about in PANELS.items():
        p = Panel(name, INCUMBENT, [r for r in rows if r["panel"] == name])
        sims, pt = p.resamples(draws), p.point()
        ok = [k for k in RISKS if all(priced(s[INCUMBENT], k) for s in (pt, *sims))]
        d = {"about": about, "seeds": len(p.seeds), "episodes": p.policies[INCUMBENT].n, "values": pt, "priced": ok, "versus_incumbent": analyse(p, sims),
             "regret": {str(c): regrets(pt, INCUMBENT, c, ok) for c in (0, 0.25, 0.5, 0.75, 1)}}
        if prices:
            d["custom"] = {"prices": prices, **custom(p, sims, prices)}
        out["panels"][name] = d
    return out


def _share(r: dict) -> str:
    if r["status"] != "ok":
        return f"{r['change']:+.1f} (no price)"
    when = r["better"] if r["share"] is None else f"{r['better']} {r['share']:.2f}"
    return f"{100 * r['relative']:+.0f}%, {when}"


def describe(rep: dict, say=print) -> None:
    say(f"Which score would prefer which frozen policy over {rep['incumbent']}? {rep['purpose'].capitalize()}.")
    say("Risk columns: change of the risk, then the share of the incumbent's profit that a penalty on it may take while the policy still wins.")
    for name, d in rep["panels"].items():
        head = ["policy", "profit", "95% interval", "points", *RISKS]
        body = [[n, f"{x['profit']['ticks']:+.1f}", "[{:+.1f}, {:+.1f}]".format(*x["profit"]["ci"]), f"{x['points']['difference']:+.3f}" if "points" in x else "-",
                 *(_share(x["risks"][k]) for k in RISKS)] for n, x in d["versus_incumbent"].items()]
        say(f"\n{name}: {d['about']}, {d['episodes']} episodes per policy")
        w = [max(map(len, c)) for c in zip(head, *body)]
        for r in (head, *body):
            say("  " + "  ".join(x.rjust(n) for x, n in zip(r, w)))
        for c in ("0.5", "1"):
            r = sorted(d["regret"][c].items(), key=lambda z: (z[1], z[0] != rep["incumbent"], z[0]))
            say(f"  worst regret, penalties up to {c} of profit: " + ", ".join(f"{n} {v:.1f}" for n, v in r[:3]) + f"; {rep['incumbent']} {d['regret'][c][rep['incumbent']]:.1f}")
        if "custom" in d:
            z = d["custom"]
            say(f"  your score ({', '.join(f'{v:g} per {UNITS[k]}' for k, v in z['prices'].items())}; takes {100 * z['share']:.0f}% of {rep['incumbent']}'s profit"
                + (", so not trading would beat it): " if z["share"] >= 1 else "): ")
                + ", ".join(f"{n} {x['score']:.1f} ({x['gain']:+.1f} [{x['ci'][0]:+.1f}, {x['ci'][1]:+.1f}])" for n, x in z["policies"].items()))
