"""Phase 3 research pipeline: prepare -> controls -> pilot -> train -> select -> lock -> evaluate.

Each stage reads only what earlier stages froze and refuses to overwrite its own output. Test, stress and match seeds are
reachable only through `stage_evaluate` / `stage_match`, which first verify lock.json (bundles, configuration, code)."""
from __future__ import annotations

import csv
import dataclasses
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from multiprocessing import get_context
from pathlib import Path

from ..agent.bundle import build_bundle, build_rl_bundle, load_bundle, save_bundle, sha
from ..agent.catalog import HYBRID_IDS
from ..agent.observation import DIM, SIGNAL_FIELDS
from ..agent.selector import SelectorSpec
from ..config import Config, config_hash, to_jsonable, with_latency
from ..evaluation import metrics
from ..evaluation.match import OPPONENTS, run_match
from ..evaluation.research import ResearchCfg, feasibility, objective
from ..evaluation.runner import BotSpec, aggregate, run_episode
from ..sim.adversary import make_controller
from ..sim.scenarios import PHASE2_TEST, STRESS_REGIMES, TUNE_REGIMES
from .domain_randomization import STRESS_BOUNDS, TRAIN_BOUNDS, sample
from .rewards import RewardCfg

ROOT = Path(__file__).resolve().parents[3]
HISTORICAL = set(range(1, 9)) | set(range(101, 109)) | set(range(1001, 1013)) | set(range(2001, 2025)) | \
    set(range(3001, 3017)) | set(range(4001, 4031)) | set(range(5001, 5031))
ARMS = ("s5m", "s5h", "s5d", "s6r", "s6a", "s7")
FROZEN = ("s2_fee", "s3_alpha", "s4_joint")
# rivals never seen in training or selection: a queue-preserving inventory-aware rule and a very patient one
UNSEEN_OPPONENTS = {"queue_keeper": dict(policy="s3_guarded", gamma=0.01, k=1.2, w=0.0, hysteresis=1),
                    "patient": dict(policy="s2_fee", gamma=0.02, k=0.9, w=0.0, beta=(0.0, 0.0, 0.0))}


class StageError(RuntimeError):
    pass


# ====================================================================== configuration
@dataclass(frozen=True)
class P3:
    cfg: Config
    rc: ResearchCfg
    raw: dict
    children: dict
    fill_model: object

    def seeds(self, name: str, n: int | None = None) -> list[int]:
        lo, hi = self.raw["seeds"][name]
        s = list(range(lo, hi + 1))
        return s if n is None else s[:n]

    @property
    def workers(self) -> int:
        return self.raw.get("workers") or max(1, (os.cpu_count() or 2) - 1)


def load(cfg: Config) -> P3:
    raw = cfg.extra.get("phase3")
    if raw is None:
        raise ValueError("configuration has no [phase3] section")
    seen = dict.fromkeys(HISTORICAL, "an earlier phase")
    for name, (lo, hi) in raw["seeds"].items():
        for s in range(lo, hi + 1):
            if s in seen:
                raise ValueError(f"seed {s} of {name} was already used by {seen[s]}")
            seen[s] = name
    d = ROOT / raw["children"]
    b = {n: load_bundle(d / f"{n}.json", cfg.instrument) for n in FROZEN}
    ch = {n: x.agent for n, x in b.items()}
    ch["s3"] = dataclasses.replace(ch["s4_joint"], policy="s3")
    return P3(cfg, ResearchCfg.from_cfg(cfg), raw, ch, b["s4_joint"].fill_model)


def selector(p: P3, kind: str, mode: str, **kw) -> SelectorSpec:
    return SelectorSpec(kind, p.children, p.fill_model, mode, **kw)


def bot(p: P3, name: str, spec: SelectorSpec) -> BotSpec:
    return BotSpec(name, dataclasses.replace(p.children["s4_joint"], policy=f"s5_{spec.kind}"), None, rl=spec)


def frozen_bot(p: P3, name: str) -> BotSpec:
    return BotSpec(name, p.children[name], p.fill_model if name == "s4_joint" else None)


def freeze_net(net) -> tuple:
    """Nested lists -> tuples at 9 significant digits: exactly what the bundle stores and the runtime uses."""
    r = lambda w: float(f"{float(w):.9g}")
    return tuple((tuple(tuple(map(r, row)) for row in W), tuple(map(r, b))) for W, b in net)


# ====================================================================== parallel evaluation
@dataclass(frozen=True)
class Cell:
    regime: str
    seed: int
    perturb: object | None = None
    adversary: tuple | None = None


def nominal(regimes, seeds) -> list[Cell]:
    return [Cell(r, s) for r in regimes for s in seeds]


def perturbed(regimes, seeds, bounds) -> list[Cell]:
    return [Cell(r, s, sample(s, r, bounds)) for r in regimes for s in seeds]


_W: dict = {}


def _init(cfg, specs, cells):
    _W.update(cfg=cfg, specs=specs, cells=cells)


def _run(ij):
    s, c = _W["specs"][ij[0]], _W["cells"][ij[1]]
    r = run_episode(_W["cfg"], c.regime, c.seed, [s], perturb=c.perturb, adversary=make_controller(c.adversary, c.seed))
    return ij, r.bots[0]


def pool(n: int, **kw) -> ProcessPoolExecutor:
    return ProcessPoolExecutor(max_workers=n, mp_context=get_context("spawn"), **kw)


def run_cells(cfg: Config, specs: list[BotSpec], cells: list[Cell], workers: int) -> dict:
    """{name: {(regime, seed): BotResult}}; every policy sees the same markets, so results pair by cell."""
    out: dict = {s.name: {} for s in specs}
    if len(out) != len(specs) or len({(c.regime, c.seed) for c in cells}) != len(cells):
        raise ValueError("policy names and cells must be unique")
    jobs = [(i, j) for j in range(len(cells)) for i in range(len(specs))]
    with pool(workers, initializer=_init, initargs=(cfg, specs, cells)) as ex:
        for (i, j), b in ex.map(_run, jobs, chunksize=max(1, min(32, len(jobs) // (workers * 8)))):
            out[specs[i].name][(cells[j].regime, cells[j].seed)] = b
    return out


def val_cells(p: P3, split: str, n: int | None = None) -> dict:
    s = p.seeds(split, n)
    return {"nominal": nominal(TUNE_REGIMES, s), "perturbed": perturbed(TUNE_REGIMES, s, TRAIN_BOUNDS)}


def score(p: P3, specs: list[BotSpec], sets: dict) -> list[dict]:
    """Selection score: mean of J over the nominal and the perturbed set; feasible only if feasible on both."""
    parts = {k: run_cells(p.cfg, specs, cells, p.workers) for k, cells in sets.items()}
    rows = []
    for s in specs:
        row = {"name": s.name, "J": 0.0, "infeasible": []}
        for k, res in parts.items():
            a = aggregate(res, s.name)
            j = objective(a, p.rc)
            row["J"] += j / len(parts)
            row["infeasible"] += [f"{k}:{w}" for w in feasibility(a, p.rc)]
            row[k] = {"J": j, **{m: a[m] for m in ("pnl_mean", "pnl_sd", "worst5_mean", "rms_inv", "uptime", "fills")}}
        rows.append(row)
    return rows


def best(rows: list[dict], required: bool = True) -> dict:
    """Highest J among feasible rows. required=False (one arm) may return an infeasible row, which keeps its flags
    and therefore can never become the champion."""
    ok = [r for r in rows if not r["infeasible"]]
    if not ok and required:
        raise StageError("no candidate satisfied the predeclared limits")
    return max(ok or rows, key=lambda r: r["J"])


def write(path: Path, obj) -> None:
    if path.exists():
        raise StageError(f"refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(to_jsonable(obj), indent=1, default=str))


def read(path: Path):
    if not path.is_file():
        raise StageError(f"missing {path}: run the earlier stage first")
    return json.loads(path.read_text())


# ====================================================================== prepare
def _collect(args):
    """Random-policy transitions on training seeds: (action, immediate shaped reward, raw observation)."""
    import random
    from .environment import Scenario, TradingEnv
    cfg, maker, reward, regime, seed, pert = args
    env = TradingEnv(cfg, maker, reward)
    x, mask = env.reset(Scenario(regime, seed, pert))
    rng, rows, done = random.Random(seed), [], x is None
    while not done:
        legal = [i for i, ok in enumerate(mask) if ok]
        a = legal[rng.randrange(len(legal))]
        x0 = x
        x, mask, r, done, info = env.step(a)
        rows.append((a, r, x0))
    return rows


def stage_prepare(p: P3, out: Path, manifest: dict, smoke: bool = False) -> None:
    write(out / "manifest.json", manifest)
    seeds = p.seeds("smoke")[:2] if smoke else p.seeds("train")[:40]
    maker = bot(p, "collect", selector(p, "hybrid", "random"))
    rcfg = RewardCfg(2.0, p.raw["train"]["lam_message"])
    jobs = [(p.cfg, maker, rcfg, c.regime, c.seed, c.perturb) for s in val_like(seeds) for c in s]
    with pool(p.workers) as ex:
        rows = [r for rs in ex.map(_collect, jobs, chunksize=2) for r in rs]
    n = len(rows)
    mean = [sum(r[2][i] for r in rows) / n for i in range(DIM)]
    sd = [(sum((r[2][i] - mean[i]) ** 2 for r in rows) / n) ** 0.5 for i in range(DIM)]
    r9 = lambda v: float(f"{v:.9g}")
    norm = {"mean": [r9(v) for v in mean], "scale": [r9(max(0.05, v)) for v in sd], "n": n, "seeds": [seeds[0], seeds[-1]]}
    write(out / "normalizer.json", norm)
    write(out / "bandit.json", {"n": n, "fits": {str(lam): _bandit(rows, norm, lam) for lam in (1.0, 100.0, 10000.0)}})


def val_like(seeds):
    half = len(seeds) // 2
    return nominal(TUNE_REGIMES, seeds[:half]), perturbed(TUNE_REGIMES, seeds[half:], TRAIN_BOUNDS)


def _bandit(rows, norm, lam: float) -> list:
    """Per action: theta = (lam I + Z'Z)^-1 Z'r with an unpenalized intercept, as a one-layer network."""
    import torch
    from .dqn import normalized
    k, W, b = len(HYBRID_IDS), [], []
    for a in range(k):
        sel = [r for r in rows if r[0] == a]
        Z = torch.tensor([normalized(r[2], norm["mean"], norm["scale"], ()) for r in sel], dtype=torch.float64)
        y = torch.tensor([r[1] for r in sel], dtype=torch.float64)
        zm, ym = Z.mean(0), y.mean()
        Zc = Z - zm
        th = torch.linalg.solve(lam * torch.eye(DIM, dtype=torch.float64) + Zc.T @ Zc, Zc.T @ (y - ym))
        W.append(th.tolist())
        b.append(float(ym - zm @ th))
    return [[W, b]]


def _norm(out: Path) -> dict:
    n = read(out / "normalizer.json")
    return {"mean": tuple(n["mean"]), "scale": tuple(n["scale"])}


# ====================================================================== controls
def stage_controls(p: P3, out: Path) -> None:
    sets, res = val_cells(p, "val_a"), {}
    fam = {"frozen": {n: frozen_bot(p, n) for n in FROZEN}}
    s4 = p.children["s4_joint"]
    # the parameters S4 actually reads (it ignores k and w)
    fam["s4_tuned"] = {f"g{g}-m{m}-L{L}": BotSpec("", dataclasses.replace(s4, gamma=g, min_gain=m, L_cap=L), p.fill_model)
                       for g in (0.004, 0.005, 0.006, 0.007, 0.008, 0.012) for m in (0.0, 0.01, 0.02) for L in (0.0, 4.0)}
    fam["static"] = {HYBRID_IDS[a]: bot(p, "", selector(p, "hybrid", "static", action=a)) for a in range(1, 12)}
    fam["heuristic"] = {f"q{q}-v{v}-w{w}": bot(p, "", selector(p, "hybrid", "heuristic", params={
        "q_hi": q, "vol_ratio_hi": v, "base": 6, "wide": w, "only_bid": 7, "only_ask": 8}))
        for q in (0.3, 0.5) for v in (0.7, 1.2) for w in (0, 2)}
    nm = _norm(out)
    fam["bandit"] = {f"ridge{lam}-m{m}": bot(p, "", selector(p, "hybrid", "linear", nets=(freeze_net(net),), **nm,
                                             gate=None if m is None else {"margin": m, "c": 0.0}))
                     for lam, net in read(out / "bandit.json")["fits"].items() for m in (None, 0.1)}
    fam["random"] = {"uniform": bot(p, "", selector(p, "hybrid", "random"))}
    specs = [dataclasses.replace(s, name=f"{f}:{n}") for f, d in fam.items() for n, s in d.items()]
    rows = score(p, specs, sets)
    by = {s.name: s for s in specs}
    for f in fam:
        mine = [r for r in rows if r["name"].startswith(f + ":")]
        if f == "frozen":
            continue
        win = best(mine, required=False)
        res[f] = win["name"]
        nm_ = {"static": "static_best"}.get(f, f)
        _save(p, out / "bundles" / f"{nm_}.json", dataclasses.replace(by[win["name"]], name=nm_), {"selected": win})
    for n in FROZEN:
        _save(p, out / "bundles" / f"{n}.json", frozen_bot(p, n), {"source": "Phase 2 frozen parameters"})
    write(out / "controls.json", {"split": "val_a", "rows": rows, "selected": res})


def _save(p: P3, path: Path, s: BotSpec, validation: dict, training: dict | None = None) -> None:
    if path.exists():
        raise StageError(f"refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    split = {k: list(v) for k, v in p.raw["seeds"].items() if k in ("train", "val_a", "val_b")}
    h = {"config": config_hash(p.cfg)}
    if s.rl is None:
        raw = build_bundle(s.cfg.policy, s.cfg, p.cfg.instrument, s.fill_model, {"beta": list(s.cfg.beta)}, split,
                           to_jsonable(validation), h)
    else:
        raw = build_rl_bundle(s.rl, s.cfg, p.cfg.instrument, split, training or {}, validation, h)
    save_bundle(raw, path)


def load_bots(p: P3, d: Path) -> dict[str, BotSpec]:
    out = {}
    for f in sorted(d.glob("*.json")):
        b = load_bundle(f, p.cfg.instrument)
        out[f.stem] = BotSpec(f.stem, b.agent, b.fill_model, rl=b.rl)
    return out


# ====================================================================== training
def _train(job: dict) -> dict:
    from .dqn import DQNCfg, train_maker
    return train_maker(job["cfg"], job["maker"], job["reward"], DQNCfg(**job["dqn"]), job["mix"], job["seeds"],
                       job["episodes"], job["seed"], job.get("checkpoints", (0.8, 1.0)), job.get("init"),
                       job.get("eps_start", 1.0))


def _adv(job: dict) -> dict:
    from .dqn import train_adversary
    return train_adversary(job["cfg"], job["maker"], job["reward"], job["seeds"], job["episodes"], job["seed"])


def placeholder(p: P3, kind: str, nm: dict, **kw) -> SelectorSpec:
    """Untrained resource with the right shapes: the trainer supplies the actions."""
    from ..agent.catalog import ACTION_IDS
    k = len(ACTION_IDS[kind])
    return selector(p, kind, "linear", nets=(((tuple((0.0,) * len(nm["mean"]) for _ in range(k)), (0.0,) * k),),), **nm, **kw)


def job(p: P3, nm: dict, kind: str, gamma: float, lam_i: float, episodes: int, seed: int, mix=None, tag: str = "",
        **kw) -> dict:
    from .dqn import Mix
    scale = 0.1 if gamma < 1 else 0.02            # keeps undiscounted 600-step values in a trainable range
    return {"tag": tag, "cfg": p.cfg, "maker": bot(p, "learner", placeholder(p, kind, nm, **kw.pop("ablate", {}))),
            "reward": RewardCfg(lam_i, p.raw["train"]["lam_message"]), "dqn": {"gamma": gamma, "reward_scale": scale},
            "mix": mix or Mix(), "seeds": tuple(p.raw["seeds"]["train"]), "episodes": episodes, "seed": seed, **kw}


def _parallel(fn, jobs: list[dict], workers: int) -> list[dict]:
    with pool(min(workers, len(jobs))) as ex:
        return list(ex.map(fn, jobs))


def net_bot(p: P3, name: str, kind: str, nets: list, nm: dict, gate=None, **kw) -> BotSpec:
    return bot(p, name, selector(p, kind, "network", nets=tuple(freeze_net(n) for n in nets), gate=gate, **nm, **kw))


def stage_pilot(p: P3, out: Path) -> None:
    """Hyper-parameters only: mean validation J over replicas (not the best replica) decides."""
    c, nm = p.raw["pilot"], _norm(out)
    grid = [(g, li) for g in c["gamma"] for li in c["lam_inventory"]]
    jobs = [job(p, nm, "hybrid", g, li, c["episodes"], 100 + r, tag=f"g{g}-i{li}") for g, li in grid for r in range(c["replicas"])]
    res = _parallel(_train, jobs, p.workers)
    specs = [net_bot(p, f"{j['tag']}#{i % c['replicas']}", "hybrid", [r["nets"]["1.0"]], nm)
             for i, (j, r) in enumerate(zip(jobs, res))]
    rows = score(p, specs, val_cells(p, "val_a", 15))
    table = []
    for g, li in grid:
        js = [r["J"] for r in rows if r["name"].startswith(f"g{g}-i{li}#")]
        table.append({"gamma": g, "lam_inventory": li, "J_mean": sum(js) / len(js), "J_replicas": js,
                      "pnl_nominal": sum(r["nominal"]["pnl_mean"] for r in rows if r["name"].startswith(f"g{g}-i{li}#")) / len(js)})
    win = max((t for t in table if t["gamma"] > 0), key=lambda t: t["J_mean"])
    win0 = max((t for t in table if t["gamma"] == 0), key=lambda t: t["J_mean"])
    write(out / "pilot.json", {"table": table, "chosen": win, "chosen_myopic": win0, "rows": rows,
                               "train": [{k: v for k, v in r.items() if k != "nets"} | {"tag": j["tag"]} for j, r in zip(jobs, res)]})


def rivals(p: P3) -> tuple:
    """Frozen analytical pool for S7 (none of the UNSEEN_OPPONENTS)."""
    rule = [BotSpec(f"opp_{n}", dataclasses.replace(p.cfg.agent, **kw)) for n, kw in OPPONENTS.items()]
    return (*rule, dataclasses.replace(frozen_bot(p, "s2_fee"), name="opp_s2_fee"),
            dataclasses.replace(frozen_bot(p, "s4_joint"), name="opp_s4_joint"))


def stage_train(p: P3, out: Path, arms=ARMS) -> None:
    from .dqn import Mix
    c, nm, pil = p.raw["train"], _norm(out), read(out / "pilot.json")
    g, li = pil["chosen"]["gamma"], pil["chosen"]["lam_inventory"]
    E, R = c["episodes"], c["replicas"]
    rand = Mix(randomize=c["randomize"])
    plan = {"s5h": ("hybrid", g, li, None), "s5m": ("hybrid", 0.0, pil["chosen_myopic"]["lam_inventory"], None),
            "s5d": ("direct", g, li, None), "s6r": ("hybrid", g, li, rand),
            "s7": ("hybrid", g, li, Mix(opponent=c["opponent"], opponents=rivals(p)))}
    jobs = [job(p, nm, *plan[a][:3], E, 1000 + r, plan[a][3], tag=f"{a}/{r}", checkpoints=(0.5, 0.8, 1.0))
            for a in arms if a in plan for r in range(R) if not (out / "train" / a / f"{r}.json").exists()]
    if jobs:
        with pool(p.workers) as ex:
            for j, r in zip(jobs, ex.map(_train, jobs)):
                write(out / "train" / f"{j['tag']}.json", r)
    if "s6a" in arms:
        _train_s6a(p, out, nm, g, li)


def _train_s6a(p: P3, out: Path, nm: dict, g: float, li: float) -> None:
    """Alternating best responses. The maker starts from S6R at half its budget and receives the other half, so the total
    maker interaction equals S6R's. The adversary always plays against a frozen maker and vice versa."""
    from .dqn import Mix
    c = p.raw["train"]
    E, R, rounds = c["episodes"], c["replicas"], c["adversary_rounds"]
    nets = [read(out / "train" / "s6r" / f"{r}.json")["nets"]["0.5"] for r in range(R)]
    pools: list[list] = [[("random",), ("rule",)] for _ in range(R)]
    log = []
    for k in range(rounds):
        adv = _parallel(_adv, [{"cfg": p.cfg, "maker": net_bot(p, "maker", "hybrid", [nets[r]], nm),
                                "reward": RewardCfg(li, c["lam_message"]), "seeds": tuple(p.raw["seeds"]["train"]),
                                "episodes": c["adversary_episodes"], "seed": 5000 + 10 * k + r} for r in range(R)], p.workers)
        for r in range(R):
            pools[r] += [("learned", freeze_net(adv[r]["net"]))] * 2          # learned opponents weigh double
        n = E // 2 // rounds
        mix = [Mix(randomize=c["randomize"], adversary=0.6, adversaries=tuple(pools[r])) for r in range(R)]
        res = _parallel(_train, [job(p, nm, "hybrid", g, li, n, 2000 + 10 * k + r, mix[r], init=nets[r], eps_start=0.25,
                                     checkpoints=(1.0,)) for r in range(R)], p.workers)
        nets = [x["nets"]["1.0"] for x in res]
        log.append({"round": k, "adversary": [{q: v for q, v in a.items() if q != "net"} for a in adv],
                    "maker": [{q: v for q, v in x.items() if q != "nets"} for x in res]})
    for r in range(R):
        write(out / "train" / "s6a" / f"{r}.json", {"nets": {"1.0": nets[r]}, "seed": 2000 + r, "episodes": E,
                                                     "adversary_net": adv[r]["net"], "curve": res[r]["curve"],
                                                     "action_counts": res[r]["action_counts"]})
    write(out / "train" / "s6a_log.json", log)


# ====================================================================== selection
def forms(p: P3, arm: str, reps: list[dict], nm: dict) -> dict[str, BotSpec]:
    """Single replicas, ensembles and gated ensembles of one arm."""
    kind = "direct" if arm == "s5d" else "hybrid"
    out = {}
    for ck in [k for k in ("0.8", "1.0") if k in reps[0]["nets"]]:
        for i, r in enumerate(reps):
            out[f"single{i}@{ck}"] = net_bot(p, "", kind, [r["nets"][ck]], nm)
        out[f"ensemble@{ck}"] = net_bot(p, "", kind, [r["nets"][ck] for r in reps], nm)
    for m in p.raw["select"]["margins"]:
        for c in p.raw["select"]["c"]:
            out[f"gate-m{m}-c{c}"] = net_bot(p, "", kind, [r["nets"]["1.0"] for r in reps], nm, {"margin": m, "c": c})
    return out


def stage_select(p: P3, out: Path, arms=ARMS) -> None:
    nm, sets = _norm(out), val_cells(p, "val_a")
    winners, table = {}, {}
    for arm in arms:
        reps = [read(out / "train" / arm / f"{r}.json") for r in range(p.raw["train"]["replicas"])]
        cand = forms(p, arm, reps, nm)
        rows = score(p, [dataclasses.replace(s, name=n) for n, s in cand.items()], sets)
        win = best(rows, required=False)
        table[arm] = rows
        winners[arm] = win["name"]
        meta = {"algorithm": "masked_double_dqn", "arm": arm, "form": win["name"],
                "replica_seeds": [r["seed"] for r in reps], "episodes_per_replica": reps[0]["episodes"]}
        _save(p, out / "bundles" / f"{arm}.json", dataclasses.replace(cand[win["name"]], name=arm), {"val_a": win}, meta)
        print(f"  {arm}: {win['name']} J={win['J']:.1f} {win['infeasible'] or ''}", flush=True)
    ctl = {r["name"]: r for r in read(out / "controls.json")["rows"]}
    infeasible = {a for a in arms if next(r for r in table[a] if r["name"] == winners[a])["infeasible"]}
    infeasible |= {{"static": "static_best"}.get(f, f) for f, n in read(out / "controls.json")["selected"].items()
                   if ctl[n]["infeasible"]}
    # champion on fresh validation seeds; controls that could be deployed compete on equal terms
    bots = load_bots(p, out / "bundles")
    rows = score(p, [b for n, b in bots.items() if n != "random"], val_cells(p, "val_b"))
    champ = best([r for r in rows if r["name"] not in FROZEN and r["name"] not in infeasible])
    write(out / "select.json", {"val_a": table, "arm_winners": winners, "val_b": rows, "champion": champ["name"],
                                "champion_row": champ})


# ====================================================================== lock and evaluation
PAIRS = (("s4_tuned", "s4_joint"), ("static_best", "s4_joint"), ("heuristic", "s4_joint"), ("bandit", "s4_joint"),
         ("s5m", "s4_joint"), ("s5h", "s4_joint"), ("s5d", "s4_joint"), ("s6r", "s4_joint"), ("s6a", "s4_joint"), ("s7", "s4_joint"),
         ("s5h", "static_best"), ("s5h", "heuristic"), ("s5h", "bandit"), ("s5h", "s5m"), ("s5d", "s5h"), ("s6r", "s5h"),
         ("s6a", "s6r"), ("s7", "s5h"), ("s5h", "s2_fee"),
         ("s5h", "s4_tuned"), ("s6r", "s4_tuned"), ("s6a", "s4_tuned"))      # learning must also beat plain re-tuning


def stage_lock(p: P3, out: Path, code: str, git: dict) -> None:
    sel = read(out / "select.json")
    write(out / "lock.json", {
        "locked_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "config_hash": config_hash(p.cfg), "code_hash": code, **git,
        "bundles": {f.stem: json.loads(f.read_text())["bundle_sha256"] for f in sorted((out / "bundles").glob("*.json"))},
        "champion": sel["champion"], "primary": [sel["champion"], p.raw["promotion"]["baseline"]],
        "secondary": [list(x) for x in dict.fromkeys((*PAIRS, *(x for x in ((sel["champion"], "s4_tuned"),)
                                                               if x[0] != x[1])))], "promotion": p.raw["promotion"], "seeds": p.raw["seeds"],
        "test_regimes": list(PHASE2_TEST), "stress_bounds": STRESS_BOUNDS})


def verify_lock(p: P3, out: Path, code: str) -> dict:
    lk = read(out / "lock.json")
    now = {f.stem: json.loads(f.read_text())["bundle_sha256"] for f in sorted((out / "bundles").glob("*.json"))}
    for what, a, b in (("configuration", lk["config_hash"], config_hash(p.cfg)), ("code", lk["code_hash"], code),
                       ("bundles", lk["bundles"], now)):
        if a != b:
            raise StageError(f"{what} changed after the lock; the test seeds stay closed")
    return lk


def contrast(res: dict, a: str, b: str, boot: int) -> dict:
    ds, dr = {}, {}
    for (reg, sd), x in res[a].items():
        d = x.pnl - res[b][(reg, sd)].pnl
        ds.setdefault(sd, []).append(d)
        dr.setdefault(reg, []).append(d)
    m, lo, hi = metrics.cluster_bootstrap(ds, boot)
    _, lo2, hi2 = metrics.paired_bootstrap(dr, min(boot, 2000))
    wide = (lo, hi) if hi - lo >= hi2 - lo2 else (lo2, hi2)
    flat = [x for v in ds.values() for x in v]
    return {"a": a, "b": b, "mean": m, "ci_seed_cluster": [lo, hi], "ci_regime_stratified": [lo2, hi2], "ci": list(wide),
            "p": metrics.bootstrap_p(ds), "win_frac": sum(x > 0 for x in flat) / len(flat), "n": len(flat), "clusters": len(ds)}


def _summ(p: P3, res: dict) -> dict:
    out = {}
    for n in res:
        a = aggregate(res, n)
        rs = list(res[n].values())
        out[n] = {**a, "J": objective(a, p.rc), "infeasible": feasibility(a, p.rc),
                  "messages": sum(r.orders_sent + r.cancels_sent for r in rs) / len(rs),
                  "execution": sum(r.attribution["execution"] for r in rs) / len(rs),
                  "revaluation": sum(r.attribution["revaluation"] for r in rs) / len(rs),
                  "halted": sum(r.counters.get("halted", 0) for r in rs),
                  "nonfinite": sum(r.policy_stats.get("nonfinite_withdraw", 0) for r in rs),
                  "actions": _actions(rs)}
    return out


def latency(p: P3, specs: list[BotSpec]) -> dict:
    """Decision time (engine + policy, invariant checks on) in ONE process with nothing else running. Nominal test
    regimes on debug seeds; per-episode p50 / p99 and the worst single decision, in microseconds."""
    out = {}
    for s in specs:
        ns = []
        for g in PHASE2_TEST:
            ns += run_episode(p.cfg, g, p.seeds("smoke")[0], [s], keep_engines=True).bots[0].engine.decision_ns
        ns.sort()
        out[s.name] = {"p50_us": ns[len(ns) // 2] / 1e3, "p99_us": ns[int(len(ns) * 0.99)] / 1e3, "max_us": ns[-1] / 1e3, "n": len(ns)}
    return out


def _actions(rs) -> dict:
    tot: dict = {}
    for r in rs:
        for k, v in r.policy_stats.items():
            if k.startswith("a_") or k == "switches":
                tot[k] = tot.get(k, 0) + v
    n = sum(v for k, v in tot.items() if k.startswith("a_"))
    return {k: v / n for k, v in sorted(tot.items())} if n else {}


def stage_evaluate(p: P3, out: Path, code: str) -> dict:
    lk = verify_lock(p, out, code)
    ev = out / "evaluate"
    if ev.exists():
        raise StageError("the locked evaluation already ran; its seeds are spent")
    ev.mkdir()
    t0, champ, base = time.time(), lk["champion"], lk["promotion"]["baseline"]
    bots = load_bots(p, out / "bundles")
    W, nm = p.workers, _norm(out)
    lat = latency(p, list(bots.values()))
    # every training replica of every arm is also evaluated: no best-replica reporting
    reps = []
    for arm in ARMS:
        kind = "direct" if arm == "s5d" else "hybrid"
        for r in range(p.raw["train"]["replicas"]):
            reps.append(net_bot(p, f"{arm}#{r}", kind, [read(out / "train" / arm / f"{r}.json")["nets"]["1.0"]], nm))
    res = run_cells(p.cfg, [*bots.values(), *reps], nominal(PHASE2_TEST, p.seeds("test")), W)
    S = _summ(p, res)
    prim = contrast(res, champ, base, p.rc.boot)
    sec = [contrast(res, a, b, p.rc.boot) for a, b in lk["secondary"]]
    adj = metrics.holm({i: c["p"] for i, c in enumerate(sec)})
    for i, c in enumerate(sec):
        c["p_holm"] = adj[i]

    sr = p.seeds("stress")
    arms = {"perturbed": (p.cfg, list(bots.values()), perturbed(TUNE_REGIMES, sr, STRESS_BOUNDS))}
    core = [bots[n] for n in dict.fromkeys((champ, base, "s2_fee", "s5h", "s6r", "s6a"))]
    for a in ("neutral", "random", "rule"):
        arms[f"adversary_{a}"] = (p.cfg, core, [Cell(r, s, None, (a,)) for r in TUNE_REGIMES for s in sr])
    # learned adversaries: the pool the S6A replicas trained against, rotated over cells
    nets = [freeze_net(read(out / "train" / "s6a" / f"{r}.json")["adversary_net"]) for r in range(p.raw["train"]["replicas"])]
    arms["adversary_learned"] = (p.cfg, core, [Cell(r, s, None, ("learned", nets[(i + j) % len(nets)]))
                                               for i, r in enumerate(TUNE_REGIMES) for j, s in enumerate(sr)])
    T = p.cfg.sim.episode_s
    faults = with_latency(p.cfg, drop_private_from_s=T * 0.3, drop_private_to_s=T * 0.3 + 4.0, fill_dup_prob=0.2)
    arms["ops_faults"] = (faults, core, nominal(("balanced", "burst"), sr))
    fee = dataclasses.replace(p.cfg, instrument=dataclasses.replace(p.cfg.instrument, maker_fee_sub=40, taker_fee_sub=80))
    arms["fee_high"] = (fee, core, nominal(("balanced", "trend"), sr))
    A = {}
    for k, (c, sp, cells) in arms.items():
        r = run_cells(c, sp, cells, W)
        A[k] = {"summary": _summ(p, r), "vs_baseline": [contrast(r, s.name, base, 2000) for s in sp if s.name != base]}
    result = {"stage": "evaluate", "lock": lk, "primary": prim, "secondary": sec, "summary": S, "arms": A,
              "replicas": {arm: [S[f"{arm}#{r}"]["pnl_mean"] for r in range(p.raw["train"]["replicas"])] for arm in ARMS},
              "by_regime": [{"policy": n, "regime": g, "stress_family": g in STRESS_REGIMES,
                             "pnl_mean": _mean([b.pnl for k, b in res[n].items() if k[0] == g])} for n in bots for g in PHASE2_TEST],
              "latency": lat, "promotion": promotion(p, lk, S, prim, A, lat), "wall_s": time.time() - t0}
    with open(ev / "episodes.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["policy", "regime", "seed", "pnl", "fills", "rms_inv", "uptime", "max_dd", "hard", "violations"])
        for n in res:
            for (g, s), b in sorted(res[n].items()):
                w.writerow([n, g, s, b.pnl, b.fills, round(b.rms_inv, 4), round(b.uptime, 4), round(b.max_dd, 2),
                            b.hard_violations, b.violation_events])
    write(ev / "summary.json", result)
    return result


def _mean(xs) -> float | None:
    return sum(xs) / len(xs) if xs else None


def promotion(p: P3, lk: dict, S: dict, prim: dict, arms: dict, lat: dict) -> dict:
    """The predeclared rule, clause by clause."""
    c, b, r = S[lk["champion"]], S[lk["promotion"]["baseline"]], lk["promotion"]
    pert = arms["perturbed"]["summary"][lk["champion"]]
    safe = ("hard_violations", "gate_violations", "violation_events", "integrity_incidents", "unscorable", "unclean_shutdowns",
            "halted", "nonfinite")
    cl = {"primary_ci_above_zero": prim["ci"][0] > 0, "J_not_below_baseline": c["J"] >= b["J"],
          "es5_within_margin": c["worst5_mean"] >= b["worst5_mean"] - r["es5_margin"],
          "rms_within_margin": c["rms_inv"] <= b["rms_inv"] + r["rms_margin"],
          "positive_nominal_and_perturbed": c["pnl_mean"] > 0 and pert["pnl_mean"] > 0,
          "feasible_on_both": not c["infeasible"] and not pert["infeasible"],
          "zero_safety_failures": all(c[k] == 0 and pert[k] == 0 for k in safe) and c["invariant_checks_min"] > 0,
          "p99_within_budget": lat[lk["champion"]]["p99_us"] <= r["p99_ms"] * 1000}
    return {"clauses": cl, "promote": all(cl.values()),
            "deploy": lk["champion"] if all(cl.values()) else lk["promotion"]["baseline"]}


# ====================================================================== head-to-head
def _match(args):
    return run_match(*args)


def stage_match(p: P3, out: Path, code: str) -> list:
    lk = verify_lock(p, out, code)
    bots = load_bots(p, out / "bundles")
    ours = [bots[n] for n in dict.fromkeys((lk["champion"], lk["promotion"]["baseline"], "s7", "s2_fee"))]
    opp = {n: BotSpec(f"opp_{n}", dataclasses.replace(p.cfg.agent, **kw)) for n, kw in {**OPPONENTS, **UNSEEN_OPPONENTS}.items()}
    for n in ("s2_fee", "s4_joint", lk["champion"]):
        opp[n] = dataclasses.replace(bots[n], name=f"opp_{n}")
    jobs = [(p.cfg, me, o, list(TUNE_REGIMES), p.seeds("match"), "equal_latency") for me in ours for n, o in opp.items() if n != me.name]
    slow = dataclasses.replace(p.cfg.latency, cancel_ms=300.0)
    jobs += [(p.cfg, me, opp["tight"], list(TUNE_REGIMES), p.seeds("match"), "ours_cancels_delayed_300ms", slow) for me in ours]
    with pool(p.workers) as ex:
        res = list(ex.map(_match, jobs))
    flat = [{k: v for k, v in r.items() if k != "rows"} | {
        "ours_pnl": _mean([x["ours_pnl"] for x in r["rows"] if x["valid"]]), "theirs_pnl": _mean([x["theirs_pnl"] for x in r["rows"] if x["valid"]]),
        "unseen_opponent": r["opponent"] in UNSEEN_OPPONENTS} for r in res]
    write(out / "match" / "summary.json", flat)
    return flat


def ablation_spec() -> dict:
    """No forecast and no toxicity: the actions that use them and the matching inputs are removed together."""
    return {"banned": tuple(HYBRID_IDS.index(n) for n in ("s3_alpha", "s3_full", "s4_joint", "s4_bid_only", "s4_ask_only")),
            "zeroed": SIGNAL_FIELDS + ("s4_bid/4", "s4_ask/4", "s4_has_bid", "s4_has_ask")}


def split_hash(p: P3) -> str:
    return sha(to_jsonable(p.raw["seeds"]))
