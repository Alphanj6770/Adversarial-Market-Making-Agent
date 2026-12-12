"""Study B of Phase 4: which change to the Phase 3 learner, if any, produces a better quoting policy?

Every arm keeps the Phase 3 network size, action catalogue, masks, engine and interaction budget (2,000 episodes) and
differs from its reference arm in ONE respect. Replica r of every arm uses optimizer seed 450000+r and the same training
seed range, so arms are compared on matched randomness. Only the `train`
split is ever read here; selection lives in evaluation/p4_select.py, outside the package that trains."""
from __future__ import annotations

import dataclasses
import random
import time
from concurrent.futures import as_completed
from dataclasses import dataclass
from pathlib import Path

from ..agent.bundle import sha
from ..agent.catalog import ACTION_IDS
from ..agent.observation import HISTORY_LENGTHS, fields
from ..agent.selector import SelectorSpec
from ..config import config_hash
from ..evaluation.match import OPPONENTS
from ..evaluation.p4_config import P4, StageError, read, write
from ..evaluation.runner import BotSpec
from ..sim.scenarios import TUNE_REGIMES
from .domain_randomization import TRAIN_BOUNDS, sample
from .environment import Scenario, TradingEnv
from .pipeline import pool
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
# the one change each of these arms makes to c2_child, for the single declared follow-up arm
COMPONENTS = {"c3_compete": {"obs_version": 2}, "c4_quantile": {"learner": "quantile"}, "c5_history": {"history": 4}, "c6_potential": {"potential": True}}
FOLLOW = "f1_combined"
MIN_GAIN = 2.0


def combined(components) -> Arm:
    change = {k: v for c in components for k, v in COMPONENTS[c].items()}
    return dataclasses.replace(ARMS["c2_child"], reference="c2_child", question=f"do {' and '.join(components)} still help when combined?", **change)


def arms_of(out: Path) -> dict[str, Arm]:
    """The declared arms, plus the follow-up once the first selection has named at least two components that helped."""
    f = out / "select_first.json"
    return {**ARMS, FOLLOW: combined(read(f)["follow_up"])} if f.is_file() else ARMS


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


def make_job(p: P4, name: str, r: int, norm: dict, arms: dict = ARMS) -> dict:
    a, t = arms[name], p.raw["train"]
    return {"arm": name, "replica": r, "cfg": p.cfg, "maker": maker(p, "learner", resource(p, a, norm)), "learner": a.learner,
            "gamma": t["gamma"], "seed": p.seeds("replicas")[r], "episodes": t["episodes"], "seeds": tuple(p.raw["seeds"]["train"]),
            "reward": RewardCfg(t["lam_inventory"], t["lam_message"], t["gamma"] if a.potential else None),
            "mix": {"randomize": t["randomize"], "opponent": t["opponent"] if a.opponents else 0.0,
                    "opponents": rivals(p) if a.opponents else ()}}


def replicas(p: P4, arm: str) -> int:
    return p.raw["train"]["pilot_replicas" if arm in FEASIBILITY else "replicas"]


def stage_train(p: P4, out: Path, code: str, arms=None) -> None:
    """Replica by replica across arms, so an interruption leaves balanced evidence. Finished replicas are never rerun."""
    known = arms_of(out)
    arms = arms or tuple(known)
    if set(arms) - set(known):
        raise StageError(f"unknown arms {sorted(set(arms) - set(known))}; {FOLLOW} exists only after the first selection asks for it")
    norm = read(out / "normalizer.json")
    todo = [(a, r) for r in range(p.raw["train"]["replicas"]) for a in arms
            if r < replicas(p, a) and not (out / "train" / a / f"{r}.json").exists()]
    if not todo:
        return
    print(f"training {len(todo)} replicas of {p.raw['train']['episodes']} episodes", flush=True)
    t0 = time.time()
    with pool(min(p.workers, len(todo))) as ex:
        fut = {ex.submit(_train, make_job(p, a, r, norm, known)): (a, r) for a, r in todo}
        for f in as_completed(fut):
            a, r = fut[f]
            res = f.result()
            write(out / "train" / a / f"{r}.json", {"arm": a, "replica": r, "code_hash": code, "config_hash": config_hash(p.cfg),
                                                     "normalizer_sha256": sha(norm), "setting": dataclasses.asdict(known[a]), **res})
            print(f"  {a}/{r} {res['wall_s']:.0f}s last-50 mean {res['curve'][-1]['pnl_mean_50']:.1f} ({time.time() - t0:.0f}s)", flush=True)


assert all(a.history in HISTORY_LENGTHS for a in ARMS.values())
