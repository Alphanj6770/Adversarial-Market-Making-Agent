"""Study B selection: every deployable form of every trained arm, scored on the `select` split only."""
from __future__ import annotations

import dataclasses
import math
from pathlib import Path

from ..agent.bundle import build_rl_bundle, save_bundle, sha
from ..config import config_hash, to_jsonable
from ..rl.p4_train import COMPONENTS, FOLLOW, MIN_GAIN, Arm, arms_of, maker, replicas, resource
from ..rl.pipeline import freeze_net
from ..sim.scenarios import TUNE_REGIMES
from .p4_config import P4, StageError, bundle_bot, read, spec_digest, write
from .p4_run import Task, play
from .p4_stats import select as rows_of
from .p4_stats import summary
from .runner import BotSpec


def forms(p: P4, a: Arm, reps: list[dict], norm: dict) -> dict[str, BotSpec]:
    """Deployable forms of one arm. Single replicas are evaluated for training variance but cannot be selected."""
    g, out = p.raw["select"], {}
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


def stage_select(p: P4, out: Path, ctx: dict) -> dict:
    """One sweep over every form of every trained arm plus the frozen references, all on the `select` seeds.

    If at least two of the four component arms beat c2_child by MIN_GAIN, the sweep is stored as select_first.json and a
    second call, after the combined arm is trained, scores only that arm and closes the selection."""
    known, first = arms_of(out), out / "select_first.json"
    before = read(first) if first.is_file() else None
    if before and (before["made_by"]["code_hash"], before["made_by"]["config_hash"]) != (ctx["code"], config_hash(p.cfg)):
        raise StageError("the code or configuration changed since the first selection")
    arms = [FOLLOW] if before else [a for a in known if (out / "train" / a).is_dir()]
    if before is None and set(arms) != set(known):
        raise StageError(f"selection compares all declared arms; not trained: {sorted(set(known) - set(arms))}")
    norm, specs, reps, trained = read(out / "normalizer.json"), {}, {}, {}
    for a in arms:
        reps[a] = [read(out / "train" / a / f"{r}.json") for r in range(replicas(p, a))]
        made = {(r["code_hash"], r["config_hash"]) for r in reps[a]}
        if len(made) != 1 or any(r["setting"] != to_jsonable(dataclasses.asdict(known[a])) for r in reps[a]):
            raise StageError(f"the replicas of {a} were trained with different code, configuration or settings")
        if any(r.get("normalizer_sha256", sha(norm)) != sha(norm) for r in reps[a]):      # not recorded by the published study
            raise StageError(f"{a} was trained with another normalizer than the one in this run")
        trained[a] = dict(zip(("code_hash", "config_hash"), made.pop()))
        specs.update({f"{a}:{f}": b for f, b in forms(p, known[a], reps[a], norm).items()})
    if before is None:
        specs.update({n: p.bots[n] for n in ("s5h", "s6r", "s4_tuned", "s4_joint")})
    tasks = score_tasks(list(specs), p.seeds("select"))
    print(f"selection: {len(specs)} candidates, {len(tasks)} episodes", flush=True)
    rows, made_by = play(p, ctx, specs, tasks, out / "shards" / ("select_follow" if before else "select"), chunk=40)
    table = {n: scores(p, rows_of(rows, policy=n), n) for n in specs}
    winners: dict[str, str] = {}
    (out / "bundles").mkdir(parents=True, exist_ok=True)
    for a in arms:
        ok = [t for n, t in table.items() if n.startswith(f"{a}:") and ":single" not in n and not t["infeasible"]]
        if not ok:
            continue
        w = max(ok, key=lambda t: t["J"])
        winners[a] = w["name"]
        _save(p, out, known[a], a, w, specs[w["name"]], reps[a])
    if before:
        table = {**{t["name"]: t for t in before["table"]}, **table}
        winners, trained = {**before["winners"], **winners}, {**before["trained_with"], **trained}
        made_by = {**made_by, "bots": {**before["made_by"]["bots"], **made_by["bots"]}}
    J = {a: table[w]["J"] for a, w in winners.items()}
    res = {"split": "select", "seeds": p.raw["seeds"]["select"], "made_by": made_by, "trained_with": trained, "table": list(table.values()),
           "winners": winners, "follow_up": before["follow_up"] if before else [c for c in COMPONENTS if J.get(c, -math.inf) - J.get("c2_child", math.inf) >= MIN_GAIN],
           "settings": {a: dataclasses.asdict(known[a]) for a in trained}}
    if before is None and len(res["follow_up"]) > 1:
        write(first, res)
        return res
    if not winners:
        raise StageError("no trained form is feasible on the selection seeds")
    champ = max(winners, key=J.get)
    res.update(champion=champ, champion_form=winners[champ])
    write(out / "select.json", res)
    return res


def _save(p: P4, out: Path, a: Arm, name: str, w: dict, b: BotSpec, reps: list[dict]) -> None:
    """Freeze the winner of one arm. The file must load back to exactly the policy that was scored."""
    meta = {"algorithm": a.learner, "arm": name, "form": w["name"].split(":", 1)[1], "question": a.question,
            "replica_seeds": [r["seed"] for r in reps], "episodes_per_replica": reps[0]["episodes"], "privileged_training_potential": a.potential}
    raw = build_rl_bundle(b.rl, b.cfg, p.cfg.instrument, {k: p.raw["seeds"][k] for k in ("train", "select")}, meta, {"select": w},
                          {"config": config_hash(p.cfg)}, "4")
    f = out / "bundles" / f"{name}.json"
    if f.exists():                                                 # an interrupted selection: the same policy may stay, another may not
        if spec_digest(bundle_bot(name, f, p.cfg)) != spec_digest(b):
            raise StageError(f"{f} holds another policy")
        return
    save_bundle(raw, f)
    if spec_digest(bundle_bot(name, f, p.cfg)) != spec_digest(b):
        raise StageError(f"the bundle of {name} does not load back to the selected policy")


def training_report(out: Path) -> dict:
    """Curves, action shares, invalid episodes and cost of every replica, without the weights."""
    rep = {}
    for f in sorted((out / "train").glob("*/*.json")):
        d = read(f)
        rep.setdefault(d["arm"], []).append({k: v for k, v in d.items() if k != "nets"})
    return to_jsonable(rep)
