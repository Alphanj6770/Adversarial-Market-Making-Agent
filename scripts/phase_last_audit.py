"""Read-only retrospective behind PHASE_LAST_RESEARCH.md. No simulations or selection.

From the repo root: PYTHONPATH=src python3 scripts/phase_last_audit.py [--local-check4]
The optional local run requires the original, ignored CHECK 4 development shards.
"""
import argparse
import hashlib
import json
import math
import random
from collections import defaultdict
from pathlib import Path
from statistics import fmean, stdev

from aegismm.agent.bundle import load_bundle
from aegismm.config import config_hash, load_config
from aegismm.evaluation import check4_report, check4_rows, check4_stats
from aegismm.evaluation import p4_config, p4_report, p4_run, p4_stats, phase4
from aegismm.evaluation.metrics import percentile
from aegismm.quant.tail import fractional_es

P4 = Path("results/phase4/main")
FIELD = p4_report.FIELD
BOTS, RIVALS = FIELD[:6], FIELD[6:]
SEAL = "6647aff9e629c17b57843c5dc4ea77e0cffc34a88b6e2009d570385710f8fbcd"
MANIFEST = "0965fa660c76f3de33cbdd9feb03d14f970c65bce4b7a3a9fe317161b321d0d4"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def archive():
    require(sha(P4 / "SHA256SUMS") == SEAL, "different archive")
    p4_report.check_seal(P4)
    p = p4_config.load(load_config("configs/research-phase4.toml"))
    lock = json.loads((P4 / "lock.json").read_text())
    c = load_bundle(P4 / "bundles/c4_quantile.json", p.cfg.instrument)
    require(json.loads((P4 / "select.json").read_text())["champion"] == "c4_quantile"
            and config_hash(p.cfg) == lock["config_hash"]
            and dict(p.raw["sha256"], p4=c.sha256) == lock["bundles"], "config or bundle mismatch")
    tasks = phase4.plan_tasks(p, P4, lock["N"], False, False)["match"]
    require(p4_run.task_hash(tasks) == lock["tasks"]["match"]["sha256"], "task hash")
    return p, tasks


def panel(path, tasks):
    rows = phase4.load_rows(P4 / path)
    require(not any(p4_stats.unsafe(rows).values()), f"unsafe {path}")
    index = {}
    for r in rows:
        k = (r["panel"], r["regime"], r["seed"], r["lineup"], r["lat"], r["seat"])
        require(k not in index and type(r["pnl_sub"]) is int and r["pnl_sub"] / 100 == r["pnl"]
                and r["max_q_event"] <= 10 and r["checks"] > 0, f"invalid {k}")
        index[k] = r
    for t in tasks:
        lat = ";".join(f"{n}:{x}" for n, x in t.lat)
        key = (t.panel, t.regime, t.seed, "|".join(t.bots), lat)
        episode = [index.pop((*key, i)) for i in range(len(t.bots))]
        require(len({r["digest"] for r in episode}) == 1, f"digest {key}")
        for i, r in enumerate(episode):
            require((r["policy"], r["bot"], r["cell"], r["perturb"]) ==
                    (p4_run.base_name(t.bots[i]), t.bots[i], t.cell, t.perturb), f"role {key}")
            if len(episode) == 2:
                other = episode[1-i]
                r["rival"], r["y"] = other["policy"], other["pnl_sub"]
    require(not index, "extra seats")
    return rows


def metrics(rows):
    xs = [r["pnl_sub"]/100 for r in rows]
    mean, sd = fmean(xs), stdev(xs)
    downside = math.sqrt(fmean(min(x, 0)**2 for x in xs))
    m = dict(n=len(xs), seeds=len({r["seed"] for r in rows}), mean=mean, sd=sd,
             sharpe=mean/sd if sd else None, sortino=mean/downside if downside else None,
             losses=sum(x < 0 for x in xs), es=fractional_es(xs, .05),
             dd=fmean(r["max_dd"] for r in rows), worst_dd=max(r["max_dd"] for r in rows),
             rms=fmean(math.sqrt(r["int_q2"]/150) for r in rows),
             sampled=fmean(r["rms"] for r in rows), peak=max(r["max_q_event"] for r in rows),
             lots=fmean(r["lots"] for r in rows), no_trade=sum(r["lots"] == 0 for r in rows))
    if "y" in rows[0]:
        d = [r["pnl_sub"]-r["y"] for r in rows]
        m.update(points=fmean((v > 0)+.5*(v == 0) for v in d), margin=fmean(d)/100)
    return m


def paired(a, b):
    """Exploratory percentile intervals. Preserve every sibling in each paired seed."""
    def cells(rows):
        groups = defaultdict(dict)
        for r in rows:
            k = r["regime"], r["rival"], r["seat"]
            g = groups[r["seed"]]
            require(k not in g, "duplicate sibling")
            g[k] = r
        return groups
    aa, bb = cells(a), cells(b)
    require(aa.keys() == bb.keys() and all(aa[s].keys() == bb[s].keys() for s in aa), "unpaired")
    seeds = sorted(aa)
    require(len({len(g) for g in aa.values()}) == 1, "unequal block sizes")
    size = len(seeds) * len(aa[seeds[0]])

    def estimator(groups):
        # Mean, sample SD, downside and inventory need only sufficient statistics.
        blocks, ordered = [], []
        for i, seed in enumerate(seeds):
            g = list(groups[seed].values())
            xs = [r["pnl_sub"] / 100 for r in g]
            ordered.extend((x, i) for x in xs)
            m = metrics(g)
            blocks.append((m["mean"], m["points"], fmean(x*x for x in xs),
                           fmean(min(0, x)**2 for x in xs), m["rms"]))
        ordered.sort()

        def estimate(ids):
            mu, pts, m2, neg2, rms = map(fmean, zip(*(blocks[i] for i in ids)))
            sd = math.sqrt(max(0, (m2 - mu*mu) * size / (size-1)))
            counts = [0]*len(seeds)
            for i in ids:
                counts[i] += 1
            # Keep mass in twentieths of a row, including a fractional last row.
            left, total = size, 0.0
            for x, i in ordered:
                take = min(left, 20*counts[i])
                total += take*x
                left -= take
                if left == 0:
                    break
            return dict(mean=mu, points=pts, sharpe=mu/sd if sd else None,
                        sortino=mu/math.sqrt(neg2) if neg2 else None, es=total/size, rms=rms)
        return estimate

    left, right = estimator(aa), estimator(bb)
    for g, fn in ((a, left), (b, right)):
        direct = metrics(g)
        for k, v in fn(range(len(seeds))).items():
            require(v == direct[k] or (v is not None and direct[k] is not None
                    and math.isclose(v, direct[k], abs_tol=1e-9)), "bootstrap check " + k)
    rng = random.Random(1717)
    sims = defaultdict(list)
    for _ in range(10000):
        ids = rng.choices(range(len(seeds)), k=len(seeds))
        u, v = left(ids), right(ids)
        for k in u:
            if u[k] is not None and v[k] is not None:
                sims[k].append(u[k]-v[k])
    x, y = metrics(a), metrics(b)
    return {k: [x[k]-y[k], percentile(sims[k], .025), percentile(sims[k], .975)]
            if len(sims[k]) == 10000 else None for k in left(range(len(seeds)))}


def compare(groups, baseline, challenger):
    table = {n: metrics(g) for n, g in groups.items()}
    scales = dict(mean=10, points=.05, sharpe=.1, es=5, rms=-.25)
    def regret(scale):
        best = {k: max(m[k]/v for m in table.values()) for k, v in scale.items()}
        return {n: max(best[k]-m[k]/v for k, v in scale.items()) for n, m in table.items()}
    return dict(metrics=table, delta=paired(groups[challenger], groups[baseline]),
                regret=regret(scales), double_tail_scale=regret(dict(scales, es=10)),
                no_inventory=regret({k:v for k, v in scales.items() if k != "rms"}),
                by_rival={n: {o: metrics([r for r in g if r["rival"] == o])
                              for o in sorted({r["rival"] for r in g})} for n, g in groups.items()})


def local():
    root = Path("runs/check4/v1")
    path = Path("results/check4/v1/MANIFEST.json")
    require(sha(path) == MANIFEST, "different local manifest")
    files = json.loads(path.read_text())["files"]
    for name, h in files.items():
        if name.startswith("develop/"):
            require(sha(root / name) == h, name)
    rows, cells, inp = check4_report.load(root, "develop")
    require(len(cells) == 11904 and len(rows) == 21120 and inp["seeds"] == json.loads((path.parent / "develop_inputs.json").read_text())["seeds"]
            and not check4_rows.check_rows(rows, cells, inp["focals"])
            and not any(v for k, v in check4_rows.safety_counts(rows).items() if k != "would_cross"), "invalid CHECK 4")
    groups = {}
    for n in inp["focals"]:
        t = check4_stats.table(rows, n)["core"]
        groups[n] = [dict(c["row"], rival=k[2], y=c["y"]) for g in t.values() for k, c in g.items()]
    result = compare(groups, "H", "M")
    result["C-H"] = paired(groups["C"], groups["H"])
    result["counters"] = check4_rows.safety_counts(rows)
    return result


def audit(with_local):
    p, tasks = archive()
    rows = [r for r in panel("evaluate/match.csv.gz", tasks) if r["panel"] == "match"]
    out = {"scope": "retrospective only", "archive": SEAL}
    for name, rivals in (("nine", FIELD), ("external", RIVALS)):
        groups = {n: [r for r in rows if r["policy"] == n and r["rival"] in rivals] for n in BOTS}
        out[name] = compare(groups, "s5h", "p4")
        out[name]["s6r-H"] = paired(groups["s6r"], groups["s5h"])
    out["baselines"] = {n: metrics([r for r in rows if r["policy"] == n]) for n in RIVALS}
    for tag, names, split in [("validate_a", (*phase4.CORE4, "s2_fee"), "validate"),
                              ("validate_b", ("p4", "s5h", "s6r", "s4_tuned"), "validate_b")]:
        solo = panel(f"{tag}/episodes.csv.gz", phase4.solo(tag, names, p.seeds(split)))
        for suffix in ("nom", "rand"):
            key = tag + "_" + suffix
            out[key] = {n: metrics([r for r in solo if r["policy"] == n and r["panel"] == key]) for n in names}
    if with_local:
        out["local"] = local()
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-check4", action="store_true")
    print(json.dumps(audit(parser.parse_args().local_check4), indent=2, allow_nan=False))
