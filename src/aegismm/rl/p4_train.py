"""Study B of Phase 4: which change to the Phase 3 learner, if any, produces a better quoting policy?

Every arm keeps the Phase 3 network size, action catalogue, masks, engine and interaction budget (2,000 episodes) and
differs from its reference arm in ONE respect. Replica r of every arm uses optimizer seed 450000+r and the same training
seed range, so arms are compared on matched randomness. Only the `train` and `select` splits are ever read here."""
from __future__ import annotations

import dataclasses
import random
import time
from concurrent.futures import as_completed
from dataclasses import dataclass
from pathlib import Path

from ..agent.bundle import build_rl_bundle, save_bundle
from ..agent.catalog import ACTION_IDS
from ..agent.observation import HISTORY_LENGTHS, fields
from ..agent.selector import SelectorSpec
from ..config import config_hash, to_jsonable
from ..evaluation.match import OPPONENTS
from ..evaluation.p4_config import P4, StageError, read, write
from ..evaluation.p4_run import Task, run_tasks
from ..evaluation.p4_stats import select as rows_of
from ..evaluation.p4_stats import summary
from ..evaluation.runner import BotSpec
from ..sim.scenarios import TUNE_REGIMES
from .domain_randomization import TRAIN_BOUNDS, sample
from .environment import Scenario, TradingEnv
from .pipeline import freeze_net, pool
from .rewards import RewardCfg


@dataclass(frozen=True)
class Arm:
    reference: str | None           # the arm this one is compared with
    question: str
    opponents: bool = True
    tuned_child: bool = True        # S4_tuned instead of S4_joint as the mathematical S4 inside the catalogue
    obs_version: int = 1
    history: int = 1
    learner: str = "ddqn"           # ddqn | quantile | ppo | dsac
    potential: bool = False


ARMS = {
    "c0_s6r": Arm(None, "does the Phase 3 S6R recipe reproduce on fresh seeds?", opponents=False, tuned_child=False),
    "c1_rivals": Arm("c0_s6r", "do frozen rivals during training help a randomized learner?", tuned_child=False),
    "c2_child": Arm("c1_rivals", "does a better mathematical child help, given S4_tuned beat S4_joint in random markets?"),
    "c3_compete": Arm("c2_child", "do public replenishment, queue and best-age features help?", obs_version=2),
    "c4_quantile": Arm("c2_child", "does learning the return distribution help the mean or the tail?", learner="quantile"),
    "c5_history": Arm("c2_child", "does one to three seconds of observation history help?", history=4),
    "c6_potential": Arm("c2_child", "does charging adverse selection at the fill, not at the mark, help?", potential=True),
    "p1_ppo": Arm("c2_child", "is an on-policy learner competitive at the same interaction budget?", learner="ppo"),
    "p2_dsac": Arm("c2_child", "is maximum-entropy off-policy learning competitive at the same budget?", learner="dsac"),
}
FEASIBILITY = ("p1_ppo", "p2_dsac")


def rivals(p: P4) -> tuple:
    """The Phase 3 training pool. Improver and RefillResponder are test-only and are not importable from here."""
    rule = [BotSpec(f"opp_{n}", dataclasses.replace(p.cfg.agent, **kw)) for n, kw in OPPONENTS.items()]
    return (*rule, *(dataclasses.replace(p.bots[n], name=f"opp_{n}") for n in ("s2_fee", "s4_joint")))


def children(p: P4, tuned: bool) -> dict:
    ch = dict(p.bots["s5h"].rl.children)
    if tuned:
        ch["s4_joint"] = dataclasses.replace(p.bots["s4_tuned"].cfg, policy="s4_joint")
    return ch


def resource(p: P4, a: Arm, norm: dict, mode: str = "linear", **kw) -> SelectorSpec:
    n = len(fields(a.obs_version))
    shape = {"mean": tuple(norm["mean"][:n]) * a.history, "scale": tuple(norm["scale"][:n]) * a.history,
             "obs_version": a.obs_version, "history": a.history}
    if mode == "linear" and "nets" not in kw:                     # placeholder: the trainer supplies the actions
        k = len(ACTION_IDS["hybrid"])
        kw["nets"] = (((tuple((0.0,) * n * a.history for _ in range(k)), (0.0,) * k),),)
    return SelectorSpec("hybrid", children(p, a.tuned_child), p.bots["s5h"].rl.fill_model, mode, **shape, **kw)


def maker(p: P4, name: str, spec: SelectorSpec) -> BotSpec:
    return BotSpec(name, dataclasses.replace(p.bots["s5h"].cfg, policy="s5_hybrid"), None, rl=spec)


# ====================================================================== normalizer
def _observe(args) -> list:
    cfg, bot, sc = args
    env = TradingEnv(cfg, bot, RewardCfg())
    x, mask = env.reset(sc)
    rng, rows, done = random.Random(sc.seed), [], x is None
    while not done:
        rows.append(x)
        legal = [i for i, ok in enumerate(mask) if ok]
        x, mask, _, done, _ = env.step(legal[rng.randrange(len(legal))])
    return rows


def stage_normalizer(p: P4, out: Path, n: int = 40) -> dict:
    """Feature means and scales from a uniformly random policy on training seeds; shared by every arm."""
    seeds, opp = p.seeds("train", n), rivals(p)
    bot = maker(p, "collect", SelectorSpec("hybrid", children(p, True), p.bots["s5h"].rl.fill_model, "random", obs_version=2))
    jobs = [(p.cfg, bot, Scenario(r, s, None if i % 2 else sample(s, r, TRAIN_BOUNDS), None, (opp[i % len(opp)],) if i % 4 >= 2 else (), i % 2))
            for i, s in enumerate(seeds) for r in TUNE_REGIMES]
    with pool(p.workers) as ex:
        rows = [x for part in ex.map(_observe, jobs, chunksize=4) for x in part]
    r9 = lambda v: float(f"{v:.9g}")
    d, m = len(rows[0]), len(rows)
    mean = [sum(r[i] for r in rows) / m for i in range(d)]
    sd = [(sum((r[i] - mean[i]) ** 2 for r in rows) / m) ** 0.5 for i in range(d)]
    norm = {"mean": [r9(v) for v in mean], "scale": [r9(max(0.05, v)) for v in sd], "n": m, "seeds": [seeds[0], seeds[-1]],
            "fields": list(fields(2))}
    write(out / "normalizer.json", norm)
    return norm


# ====================================================================== training
def _train(job: dict) -> dict:
    from .dqn import DQNCfg, Mix, train_maker
    from .extensions import QuantileAgent, train_dsac, train_ppo
    mix, common = Mix(**job["mix"]), (job["cfg"], job["maker"], job["reward"])
    rest = (mix, job["seeds"], job["episodes"], job["seed"])
    if job["learner"] == "ppo":
        return train_ppo(*common, job["gamma"], *rest)
    if job["learner"] == "dsac":
        return train_dsac(*common, job["gamma"], *rest)
    return train_maker(*common, DQNCfg(gamma=job["gamma"]), *rest, (0.5, 0.8, 1.0),
                       learner=QuantileAgent if job["learner"] == "quantile" else None)


def make_job(p: P4, name: str, r: int, norm: dict) -> dict:
    a, t = ARMS[name], p.raw["train"]
    return {"arm": name, "replica": r, "cfg": p.cfg, "maker": maker(p, "learner", resource(p, a, norm)), "learner": a.learner,
            "gamma": t["gamma"], "seed": p.seeds("replicas")[r], "episodes": t["episodes"], "seeds": tuple(p.raw["seeds"]["train"]),
            "reward": RewardCfg(t["lam_inventory"], t["lam_message"], t["gamma"] if a.potential else None),
            "mix": {"randomize": t["randomize"], "opponent": t["opponent"] if a.opponents else 0.0,
                    "opponents": rivals(p) if a.opponents else ()}}


def replicas(p: P4, arm: str) -> int:
    return p.raw["train"]["pilot_replicas" if arm in FEASIBILITY else "replicas"]


def stage_train(p: P4, out: Path, code: str, arms=tuple(ARMS)) -> None:
    """Replica by replica across arms, so an interruption leaves balanced evidence. Finished replicas are never rerun."""
    norm = read(out / "normalizer.json")
    todo = [(a, r) for r in range(p.raw["train"]["replicas"]) for a in arms
            if r < replicas(p, a) and not (out / "train" / a / f"{r}.json").exists()]
    if not todo:
        return
    print(f"training {len(todo)} replicas of {p.raw['train']['episodes']} episodes", flush=True)
    t0 = time.time()
    with pool(min(p.workers, len(todo))) as ex:
        fut = {ex.submit(_train, make_job(p, a, r, norm)): (a, r) for a, r in todo}
        for f in as_completed(fut):
            a, r = fut[f]
            res = f.result()
            write(out / "train" / a / f"{r}.json", {"arm": a, "replica": r, "code_hash": code, "config_hash": config_hash(p.cfg),
                                                     "setting": dataclasses.asdict(ARMS[a]), **res})
            print(f"  {a}/{r} {res['wall_s']:.0f}s last-50 mean {res['curve'][-1]['pnl_mean_50']:.1f} ({time.time() - t0:.0f}s)", flush=True)


# ====================================================================== selection (tuning split only)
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


def stage_select(p: P4, out: Path, arms=tuple(ARMS)) -> dict:
    """One sweep over every form of every arm plus the frozen references, all on the `select` seeds."""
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


assert all(a.history in HISTORY_LENGTHS for a in ARMS.values())
