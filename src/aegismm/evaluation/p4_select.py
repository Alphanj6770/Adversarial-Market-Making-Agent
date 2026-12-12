"""Study B selection: every deployable form of every trained arm, scored on the `select` split only."""
from __future__ import annotations

from pathlib import Path

from ..agent.bundle import build_rl_bundle, save_bundle
from ..config import config_hash, to_jsonable
from ..rl.p4_train import ARMS, maker, replicas, resource
from ..rl.pipeline import freeze_net
from ..sim.scenarios import TUNE_REGIMES
from .p4_config import P4, StageError, read, write
from .p4_run import Task, run_tasks
from .p4_stats import select as rows_of
from .p4_stats import summary
from .runner import BotSpec


def forms(p: P4, arm: str, reps: list[dict], norm: dict) -> dict[str, BotSpec]:
    """Deployable forms of one arm. Single replicas are evaluated for training variance but cannot be selected."""
    a, g, out = ARMS[arm], p.raw["select"], {}
    net = lambda key, rs, gate=None: maker(p, "", resource(p, a, norm, "network", nets=tuple(freeze_net(r["nets"][key]) for r in rs), gate=gate))
    keys = ["1.0", "0.8"] + (["1.0:cvar"] if a.learner == "quantile" else [])
    for i, r in enumerate(reps):
        out[f"single{i}"] = net("1.0", [r])
    for k in keys:
        out[f"mean@{k}"] = net(k, reps)
    if a.learner in ("ddqn", "quantile"):                          # logits have no tick scale, so no margin applies to them
        for k in ["1.0"] + (["1.0:cvar"] if a.learner == "quantile" else []):
            for m in g["margins"]:
                for c in g["c"]:
                    out[f"gate@{k}-m{m}-c{c}"] = net(k, reps, {"margin": m, "c": c})
    return out


def score_tasks(names, seeds) -> list[Task]:
    return [Task(f"select_{u}", r, s, (n,), perturb=u) for u in ("none", "train") for s in seeds for r in TUNE_REGIMES for n in names]


def scores(p: P4, rows: list[dict], name: str) -> dict:
    """Mean of J over the nominal and the randomized panel (the Phase 3 selection score) plus feasibility on both."""
    g, out, bad = p.gates, {}, []
    for u in ("none", "train"):
        s = summary(rows_of(rows, policy=name, perturb=u))
        out[u] = {k: s[k] for k in ("J", "mean", "es5", "rms", "uptime", "fills", "lots")}
        if s["es5"] < g["es5_floor"] or s["rms"] > g["rms_cap"] or s["uptime"] < g["uptime_floor"] or any(s["unsafe"].values()):
            bad.append(u)
    return {"name": name, "J": (out["none"]["J"] + out["train"]["J"]) / 2, "infeasible": bad, **out}


def stage_select(p: P4, out: Path, arms=None) -> dict:
    """One sweep over every form of every trained arm plus the frozen references, all on the `select` seeds."""
    arms = arms or tuple(a for a in ARMS if (out / "train" / a).is_dir())
    norm, specs, reps = read(out / "normalizer.json"), {}, {}
    for arm in arms:
        reps[arm] = [read(out / "train" / arm / f"{r}.json") for r in range(replicas(p, arm))]
        specs.update({f"{arm}:{f}": b for f, b in forms(p, arm, reps[arm], norm).items()})
    specs.update({n: p.bots[n] for n in ("s5h", "s6r", "s4_tuned", "s4_joint")})
    tasks = score_tasks(list(specs), p.seeds("select"))
    print(f"selection: {len(specs)} candidates, {len(tasks)} episodes", flush=True)
    rows, _ = run_tasks(p.cfg, specs, tasks, p.workers, out / "shards" / "select", config_hash(p.cfg), chunk=40)
    table = {n: scores(p, rows_of(rows, policy=n), n) for n in specs}
    winners = {}
    for arm in arms:
        ok = [t for n, t in table.items() if n.startswith(f"{arm}:") and ":single" not in n and not t["infeasible"]]
        if not ok:
            continue
        w = max(ok, key=lambda t: t["J"])
        winners[arm] = w["name"]
        meta = {"algorithm": ARMS[arm].learner, "arm": arm, "form": w["name"].split(":", 1)[1], "question": ARMS[arm].question,
                "replica_seeds": [r["seed"] for r in reps[arm]], "episodes_per_replica": reps[arm][0]["episodes"],
                "privileged_training_potential": ARMS[arm].potential}
        split = {k: p.raw["seeds"][k] for k in ("train", "select")}
        b = specs[w["name"]]
        raw = build_rl_bundle(b.rl, b.cfg, p.cfg.instrument, split, meta, {"select": w}, {"config": config_hash(p.cfg)}, "4")
        (out / "bundles").mkdir(parents=True, exist_ok=True)
        if (out / "bundles" / f"{arm}.json").exists():
            raise StageError(f"bundle of {arm} already exists")
        save_bundle(raw, out / "bundles" / f"{arm}.json")
    champ = max(winners, key=lambda a: table[winners[a]]["J"])
    res = {"split": "select", "seeds": p.raw["seeds"]["select"], "table": list(table.values()), "winners": winners, "champion": champ,
           "champion_form": winners[champ]}
    write(out / "select.json", res)
    return res


def training_report(out: Path) -> dict:
    """Curves, action shares, invalid episodes and cost of every replica, without the weights."""
    rep = {}
    for f in sorted((out / "train").glob("*/*.json")):
        d = read(f)
        rep.setdefault(d["arm"], []).append({k: v for k, v in d.items() if k != "nets"})
    return to_jsonable(rep)
