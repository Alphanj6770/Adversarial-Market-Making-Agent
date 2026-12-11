"""Deterministic demo, liquidation, conservation, idle benchmark, full-run invariants."""
import json

from aegismm.config import Config, config_hash, from_dict, with_sim
from aegismm.domain import BUY, SELL, Instrument
from aegismm.evaluation.metrics import decompose, markouts, paired_bootstrap, worst_tail_mean
from aegismm.evaluation.replay import replay_log
from aegismm.evaluation.runner import run_episode, single
from aegismm.evaluation.scoring import liquidate
from aegismm.sim.book import Book
import pytest

CFG = with_sim(Config(), episode_s=60.0)


def test_same_seed_same_digest_and_pnl():
    spec = single(CFG, "S3", policy="s3")
    a = run_episode(CFG, "trend", 11, [spec])
    b = run_episode(CFG, "trend", 11, [spec])
    assert a.digest == b.digest and a.bots[0].pnl == b.bots[0].pnl
    c = run_episode(CFG, "trend", 12, [spec])
    assert c.digest != a.digest


def test_recorded_run_replays(tmp_path):
    spec = single(CFG, "S3", policy="s3", log_decisions=True)
    p = tmp_path / "events.jsonl"
    r = run_episode(CFG, "burst", 4, [spec], record_path=str(p))
    rep = replay_log(p, CFG, r.digest)
    assert rep["ok"], rep["errors"]
    # tampering is detected
    lines = p.read_text().splitlines()
    i = next(i for i, l in enumerate(lines) if '"fill"' in l)
    row = json.loads(lines[i])
    row[3] += 1
    lines[i] = json.dumps(row, separators=(",", ":"))
    p.write_text("\n".join(lines) + "\n")
    assert not replay_log(p, CFG, r.digest)["ok"]


def test_idle_makes_nothing_and_all_policies_respect_limits():
    idle = run_episode(CFG, "balanced", 2, [single(CFG, "idle", policy="idle")]).bots[0]
    assert idle.fills == 0 and idle.pnl == 0.0
    for pol in ("s0", "s1", "s2", "s3"):
        for reg in ("balanced", "trend", "burst", "thin", "mixed"):
            r = run_episode(CFG, reg, 6, [single(CFG, pol, policy=pol, check_invariants=True, Q=4)])
            b = r.bots[0]
            assert r.book_conserved
            assert b.hard_violations == 0 and b.gate_violations == 0, (pol, reg)
            assert abs(b.final_inv) <= 4


def test_attribution_reproduces_marked_wealth_exactly():
    r = run_episode(CFG, "trend", 3, [single(CFG, "S1", policy="s1")], keep_engines=True)
    assert abs(r.bots[0].attribution["residual"]) < 1e-6


def test_final_seconds_cancel_and_reduce_only():
    cfg = with_sim(Config(), episode_s=60.0)
    r = run_episode(cfg, "trend", 8, [single(cfg, "S1", policy="s1", log_decisions=True)], keep_engines=True)
    log = r.bots[0].engine.decision_log
    late = [d for d in log if d["t"] > (60 - 3) * 1_000_000]
    assert late and all("SubmitOrder" not in d["acts"] for d in late)
    drain = [d for d in log if (60 - 10) * 1_000_000 < d["t"] <= (60 - 3) * 1_000_000]
    for d in drain:   # reduce-only: no bid while long, no ask while short
        if d.get("desired_bid") is not None:
            assert d["q"] <= 0


def test_liquidation_walks_depth_with_taker_fees_and_reports_remainder():
    inst = Instrument()
    b = Book(inst)
    b.limit(1, 1, BUY, 99, 2)
    b.limit(1, 2, BUY, 98, 1)
    liq = liquidate(b, owner=9, cash_sub=-300 * 100, inventory=5, inst=inst, mid_ref=100.0, stress_ticks=10.0)
    # sells 2@99 + 1@98 (3 lots, taker fee 0.2/lot); 2 lots unliquidated valued at (100 - 10)
    assert liq.unliquidated == 2
    assert liq.pnl_liquidated == pytest.approx(-300 + 99 * 2 + 98 - 3 * 0.2)
    assert liq.stress_adj == pytest.approx(2 * 90)
    assert liq.terminal_pnl == pytest.approx(liq.pnl_liquidated + liq.stress_adj)


def test_statistics_helpers():
    m, lo, hi = paired_bootstrap({"a": [1.0, 1.2, 0.8, 1.0], "b": [1.1, 0.9]})
    assert lo <= m <= hi and 0.8 < m < 1.2
    assert worst_tail_mean([5, -10, 3, 1, 2, 0, 4, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18]) == (-10, 1)


def test_config_rejects_unknown_keys_and_hashes_stably():
    with pytest.raises(ValueError):
        from_dict({"agent": {"gama": 1}})
    assert config_hash(Config()) == config_hash(Config())
    assert config_hash(Config()) != config_hash(with_sim(Config(), episode_s=61.0))
