"""P0-5 / P0-6 / P0-7: fail-closed research, config validation, strict budgets, replay as evidence."""
import json
import math
import pytest

from aegismm.agent.risk import RiskGate
from aegismm.config import AgentCfg, Config, SeedsCfg, from_dict, with_sim
from aegismm.domain import BUY, SELL, RequestSnapshot, SubmitOrder
from aegismm.evaluation.replay import replay_log
from aegismm.evaluation.research import NoFeasibleConfig, ResearchCfg, grid_eval, pick
from aegismm.evaluation.runner import run_episode, single
from aegismm import cli

from harness import book, engine

CFG = with_sim(Config(), episode_s=20.0)


# ---------------------------------------------------------------- P0-5
def test_invariant_checks_are_on_by_default():
    assert AgentCfg().check_invariants is True


def test_selection_with_no_feasible_candidate_fails_closed():
    rows = grid_eval(CFG, ResearchCfg(workers=1), ["balanced"], [1], {"policy": "idle"}, [{}], "t")
    assert not rows[0]["feasible"] and "uptime" in rows[0]["infeasible_reasons"]
    with pytest.raises(NoFeasibleConfig):
        pick(rows, "deployment", required=True)
    # a baseline may fall back, but is flagged non-qualifying
    assert pick(rows, "baseline", required=False)["status"] == "INFEASIBLE_BASELINE_NONQUALIFYING"


def test_feasibility_refuses_unrun_invariant_checks():
    from aegismm.evaluation.research import feasibility
    a = dict(hard_violations=0, gate_violations=0, violation_events=0, invariant_checks_min=0, integrity_incidents=0,
             unscorable=0, unclean_shutdowns=0, uptime=0.9, rms_inv=1.0, worst5_mean=0.0)
    assert "invariant_checks_not_run" in feasibility(a, ResearchCfg())


def test_replay_rejects_unknown_rows_and_ops(tmp_path):
    p = tmp_path / "events.jsonl"
    r = run_episode(CFG, "balanced", 1, [single(CFG, "S0", policy="s0")], record_path=str(p))
    assert replay_log(p, CFG, r.digest)["ok"]
    lines = p.read_text().splitlines()
    p.write_text("\n".join(lines + ['[999999,"mystery",1,2,3]']) + "\n")
    assert not replay_log(p, CFG)["ok"]
    bad = [l.replace('"cancel"', '"explode"', 1) for l in lines]
    p.write_text("\n".join(bad) + "\n")
    assert not replay_log(p, CFG)["ok"]


def test_match_with_missing_or_invalid_bundle_fails(tmp_path):
    cfgp = tmp_path / "c.toml"
    cfgp.write_text("[sim]\nepisode_s = 15.0\n")
    assert cli.main(["--config", str(cfgp), "--out", str(tmp_path), "match", "--seeds", "1",
                     "--bundle", str(tmp_path / "missing.json")]) != 0
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert cli.main(["--config", str(cfgp), "--out", str(tmp_path), "match", "--seeds", "1", "--bundle", str(bad)]) != 0
    assert cli.main(["--config", str(cfgp), "--out", str(tmp_path), "match", "--seeds", "1"]) != 0   # no bot at all


def test_s4_without_a_model_is_an_error_not_a_silent_fallback():
    spec = single(CFG, "x", policy="s4")
    with pytest.raises(ValueError):
        run_episode(CFG, "balanced", 1, [spec])


# ---------------------------------------------------------------- P0-6
@pytest.mark.parametrize("d", [
    {"sim": {"step_ms": 0}},
    {"sim": {"episode_s": float("nan")}},
    {"sim": {"sample_ms": 0}},
    {"latency": {"heartbeat_ms": 0.0}},
    {"agent": {"gamma": float("nan")}},
    {"agent": {"horizon_s": -1.0}},
    {"agent": {"min_obs": 0}},
    {"seeds": {"train": [1, 2], "val": [2, 3], "test": [4]}},
    {"seeds": {"train": [], "val": [2], "test": [4]}},
    {"agnt": {"Q": 3}},
])
def test_invalid_configuration_is_rejected(d):
    with pytest.raises((ValueError, TypeError)):
        from_dict(d)


def test_message_budget_is_a_hard_cap():
    g = RiskGate(10, msgs_per_s=1.0, burst=5, credit_sub=10**12, subticks=100)
    sent = sum(g.take_message(0, priority=True) for _ in range(100))
    assert sent <= 5


def test_snapshot_request_respects_the_budget():
    e = engine("s0", msgs_per_s=1.0, msg_burst=2.0)
    e.on_event(book(0, 1), 0)
    e.risk._tokens = 0.0                      # budget exhausted
    e.paused = True
    e._need_snapshot = True
    assert not any(isinstance(a, RequestSnapshot) for a in e.decide(1000))
    assert any(isinstance(a, RequestSnapshot) for a in e.decide(1_200_000))   # one token refilled


def test_submissions_cannot_use_the_cancel_reserve():
    g = RiskGate(10, msgs_per_s=0.0, burst=4, credit_sub=10**12, subticks=100, cancel_reserve_frac=0.5)
    subs = sum(g.take_message(0) for _ in range(10))
    cancels = sum(g.take_message(0, priority=True) for _ in range(10))
    assert subs == 2 and cancels == 2 and g.tokens >= 0


def test_terminal_reduce_only_counts_pending_sells():
    from aegismm.agent.orders import CANCEL_PENDING
    e = engine("s0", check_invariants=False, drain_s=30.0, final_cancel_s=1.0, h0=1.0)
    e.t_end = 20_000_000
    e.ledger.inventory = 1
    for px in (1001, 1002):
        o = e.orders.new_order(SELL, px, 1, 0, 0)
        o.state = CANCEL_PENDING                    # cancels requested, fills still possible
    e.on_event(book(15_000_000, 1), 15_000_000)
    acts = e.decide(15_000_000)
    assert not [a for a in acts if isinstance(a, SubmitOrder) and a.side == SELL]


def test_research_run_ids_do_not_overwrite(tmp_path):
    cfgp = tmp_path / "c.toml"
    cfgp.write_text("[sim]\nepisode_s = 15.0\n")
    args = ["--config", str(cfgp), "--out", str(tmp_path), "research", "--quick"]
    first = cli.main(args)
    assert first in (0, 3, 4)      # success, or fail-closed (infeasible / risk gate); both leave evidence
    runs = list(tmp_path.glob("p2-*"))
    assert len(runs) == 1
    before = (runs[0] / "manifest.json").read_text()
    assert cli.main(args) == 2, "second run must refuse to overwrite the first run's evidence"
    assert (runs[0] / "manifest.json").read_text() == before
    # quick and full runs are distinct artifacts
    assert cli._run_id(cli._cfg(str(cfgp)), True) != cli._run_id(cli._cfg(str(cfgp)), False)


def test_missing_default_config_fails_loudly(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "ROOT", tmp_path)          # a tree with no configs/ directory
    with pytest.raises(SystemExit, match="config not found"):
        cli._cfg(None)
