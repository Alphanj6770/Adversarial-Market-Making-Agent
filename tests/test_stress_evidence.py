"""The published stress study (results/stress) is what this code produces: complete, consistent with its own episodes, replayable.

The study was rerun on the same seeds after the guard's reduce-only repair. The evidence from before it is kept and compared."""
from __future__ import annotations

import csv
import dataclasses
import json
from pathlib import Path

import pytest

from aegismm.agent.bundle import load_bundle
from aegismm.agent.guardrails import GuardCfg
from aegismm.config import config_hash, load_config
from aegismm.evaluation import metrics, safety, stress
from aegismm.sim.scenarios import GUARD_STRESS_REGIMES

ROOT = Path(__file__).resolve().parents[1]
NEW, OLD = ROOT / "results/stress", ROOT / "results/stress/before_reduce_only_fix"
ARMS = ("S5H", "S5H+guard", "S5H+noshock")


def episodes(where: Path) -> dict:
    with open(where / "episodes.csv", newline="") as fh:
        rows = list(csv.DictReader(fh))
    out = {(r["arm"], r["regime"], int(r["seed"])): r for r in rows}
    assert len(out) == len(rows) == 540
    return out


def load(where: Path, name: str) -> dict:
    return json.loads((where / name).read_text())


CFG = load_config(ROOT / "configs/submission-demo.toml")
BUNDLE = load_bundle(ROOT / stress.BUNDLE, CFG.instrument)
SEEDS = range(stress.EVAL_FIRST_SEED, stress.EVAL_FIRST_SEED + 30)


def test_the_study_is_complete_and_names_its_origin():
    s, m, rows = load(NEW, "summary.json"), load(NEW, "manifest.json"), episodes(NEW)
    assert set(rows) == {(a, r, n) for a in ARMS for r in GUARD_STRESS_REGIMES for n in SEEDS}
    assert s["seeds"] == m["seeds"]["stress"] == list(SEEDS) and s["regimes"] == list(GUARD_STRESS_REGIMES)
    assert m["git_dirty"] is False and len(m["git_sha"]) == 40 and int(m["git_sha"], 16)
    assert m["config_hash"] == config_hash(CFG) and s["guard"] == dataclasses.asdict(GuardCfg())
    demo = CFG.extra["demo"]
    assert demo["bundles"]["S5H"] == stress.BUNDLE and s["agent_bundle_sha256"] == BUNDLE.sha256 == demo["sha256"]["S5H"]


def test_the_summary_follows_from_the_episodes():
    s, rows = load(NEW, "summary.json"), episodes(NEW)
    for a in ARMS:
        mine = [r for k, r in rows.items() if k[0] == a]
        pnl = sorted(float(r["pnl_ticks"]) for r in mine)
        o = s["overall"][a]
        assert o["pnl_mean"] == pytest.approx(sum(pnl) / 180) and o["kills"] == sum(int(r["killed"]) for r in mine)
        assert o["worst5_mean"] == pytest.approx(metrics.worst_tail_mean(pnl)[0]) and o["worst1_mean"] == pytest.approx(metrics.worst_tail_mean(pnl, 0.01)[0])
        assert not any(int(r[c]) for r in mine for c in [*safety.MEANING, "kill_breach"] if c in r) and not safety.failed(s["safety"][a])
    for a in ARMS[1:]:
        for name, col in (("pnl", "pnl_ticks"), ("max_dd", "max_dd")):
            diffs: dict = {}
            for reg in GUARD_STRESS_REGIMES:
                for n in SEEDS:
                    diffs.setdefault(n, []).append(float(rows[a, reg, n][col]) - float(rows["S5H", reg, n][col]))
            c = s["contrasts"][f"{a} - S5H"][name]
            assert (c["mean"], c["lo"], c["hi"]) == pytest.approx(metrics.cluster_bootstrap(diffs))


# the one episode with a kill (in both guarded arms), and one guarded episode of each other regime
REPLAY = [(a, "flash_crash", 620023) for a in ARMS] + [("S5H+guard", r, 620004) for r in GUARD_STRESS_REGIMES if r != "flash_crash"]


@pytest.mark.parametrize("arm,regime,seed", REPLAY)
def test_stored_episodes_replay(arm, regime, seed):
    spec = {s.name: s for s in stress.arms(BUNDLE, GuardCfg())}[arm]
    want, got = episodes(NEW)[arm, regime, seed], stress.row(*stress.play((CFG, regime, seed, spec)))
    assert got["digest"] == want["digest"] and set(got) == set(want)
    for c, x in got.items():
        assert want[c] == x if isinstance(x, str) else float(want[c]) == pytest.approx(x, abs=1e-9), c


def test_the_repair_left_the_submitted_agent_alone():
    """The same 180 S5H episodes before and after, in every column; only guarded episodes moved, and the old evidence is still there."""
    old, new = episodes(OLD), episodes(NEW)
    changed = {a: sum(any(old[k][c] != new[k][c] for c in old[k]) for k in old if k[0] == a) for a in ARMS}
    assert old.keys() == new.keys() and changed["S5H"] == 0 and changed["S5H+guard"] == 53 and changed["S5H+noshock"] == 26
    assert load(OLD, "summary.json")["guard"] == load(NEW, "summary.json")["guard"]      # no threshold was touched
