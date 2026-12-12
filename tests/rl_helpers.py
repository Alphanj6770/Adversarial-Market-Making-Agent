"""Shared fixtures for the Phase 3 tests (no torch)."""
import dataclasses
import random
from pathlib import Path

from aegismm.agent.bundle import load_bundle
from aegismm.agent.observation import DIM
from aegismm.agent.selector import SelectorSpec
from aegismm.config import load_config, with_latency, with_sim
from aegismm.evaluation.runner import BotSpec

ROOT = Path(__file__).resolve().parents[1]
CFG = with_sim(load_config(ROOT / "configs" / "research-phase2.toml"), episode_s=45.0)
FAULTS = with_latency(CFG, drop_private_from_s=14.0, drop_private_to_s=18.0, fill_dup_prob=0.2, jitter_ms=10.0)
_B = {n: load_bundle(ROOT / "results/phase2/bundles" / f"{n}.json") for n in ("s2_fee", "s3_alpha", "s4_joint")}
FM = _B["s4_joint"].fill_model
CHILDREN = {n: b.agent for n, b in _B.items()}
CHILDREN["s3"] = dataclasses.replace(CHILDREN["s4_joint"], policy="s3")
SEED = 90003


def spec(mode="random", kind="hybrid", **kw):
    return SelectorSpec(kind, CHILDREN, FM, mode, **kw)


def bot(s, name="x"):
    return BotSpec(name, dataclasses.replace(CHILDREN["s4_joint"], policy=f"s5_{s.kind}"), None, rl=s)


def child_bot(name, as_="x"):
    return BotSpec(as_, CHILDREN[name], FM if name == "s4_joint" else None)


def net(k=12, seed=0, h=8):
    r = random.Random(seed)
    lay = lambda i, o: (tuple(tuple(r.gauss(0, 0.3) for _ in range(i)) for _ in range(o)), tuple(r.gauss(0, 0.1) for _ in range(o)))
    return (lay(DIM, h), lay(h, k))


NORM = {"mean": (0.0,) * DIM, "scale": (1.0,) * DIM}
