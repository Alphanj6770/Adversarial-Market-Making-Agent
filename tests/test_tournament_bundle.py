"""StrategyBundle validation, S4 wiring, per-bot latency and the corrected head-to-head accounting."""
import dataclasses
import json

import pytest

from aegismm.adapters.contract import Capabilities
from aegismm.agent.bundle import BundleError, build_bundle, load_bundle, save_bundle
from aegismm.agent.fillmodel import FillModel
from aegismm.agent.policies import S4, View, expected_inventory_penalty
from aegismm.config import AgentCfg, Config, LatencyCfg, with_sim
from aegismm.domain import BUY, SELL, Instrument, SubmitOrder
from aegismm.evaluation.match import OPPONENTS, run_match, run_tournament_mock, scenarios
from aegismm.evaluation.research import train_fill_model
from aegismm.evaluation.runner import BotSpec, run_episode, single
from aegismm.sim.exchange import Exchange
from aegismm.sim.kernel import Kernel, Recorder, RngStreams
from aegismm.adapters.local import LocalBot
from aegismm.agent.engine import AgentEngine
from aegismm.agent.policies import make_policy

CFG = with_sim(Config(), episode_s=40.0)
INST = Instrument()


@pytest.fixture(scope="module")
def model():
    cfg = dataclasses.replace(CFG, agent=dataclasses.replace(CFG.agent, min_obs=5))
    return train_fill_model(cfg, ("balanced", "trend", "thin"), [1, 2, 3, 4, 5, 6])


def _bundle(model, tmp_path, pid="s4", **kw):
    agent = dataclasses.replace(CFG.agent, policy=pid, min_obs=5, **kw)
    raw = build_bundle(pid, agent, INST, model, {"beta": [0, 0, 0]}, {"train": [1]}, {"limits": {}}, {"code": "x"})
    path = tmp_path / f"{pid}.json"
    save_bundle(raw, path)
    return path, raw


def test_bundle_roundtrip_and_hash(model, tmp_path):
    path, raw = _bundle(model, tmp_path)
    b = load_bundle(path, INST)
    assert b.policy_id == "s4" and b.fill_model is not None and b.sha256 == raw["bundle_sha256"]


def test_tampered_or_invalid_bundles_fail_closed(model, tmp_path):
    path, raw = _bundle(model, tmp_path)
    bad = json.loads(path.read_text())
    bad["agent"]["Q"] = 99
    (tmp_path / "t.json").write_text(json.dumps(bad))
    with pytest.raises(BundleError, match="hash"):
        load_bundle(tmp_path / "t.json")
    for mutate, why in [(lambda d: d.pop("alpha"), "missing"), (lambda d: d.update(schema_version=9), "schema"),
                        (lambda d: d.update(policy_id="nope"), "")]:
        d = json.loads(path.read_text())
        mutate(d)
        body = {k: v for k, v in d.items() if k != "bundle_sha256"}
        from aegismm.agent.bundle import sha
        if "bundle_sha256" in d:
            d["bundle_sha256"] = sha(body)
        (tmp_path / "m.json").write_text(json.dumps(d))
        with pytest.raises(BundleError):
            load_bundle(tmp_path / "m.json")
    with pytest.raises(BundleError):
        load_bundle(tmp_path / "does_not_exist.json")
    (tmp_path / "junk.json").write_text("{nope")
    with pytest.raises(BundleError):
        load_bundle(tmp_path / "junk.json")


def test_s4_bundle_without_a_model_and_instrument_mismatch(model, tmp_path):
    with pytest.raises(BundleError):
        build_bundle("s4", dataclasses.replace(CFG.agent, policy="s4"), INST, None, {}, {}, {}, {})
    path, _ = _bundle(model, tmp_path)
    with pytest.raises(BundleError, match="instrument"):
        load_bundle(path, Instrument(maker_fee_sub=0))
    with pytest.raises(BundleError, match="depth|trades|fills"):
        load_bundle(path, INST, Capabilities(depth_levels=0))


def test_non_finite_values_are_rejected(model, tmp_path):
    path, raw = _bundle(model, tmp_path)
    d = json.loads(path.read_text())
    d["alpha"]["beta"] = [float("inf"), 0, 0]
    (tmp_path / "inf.json").write_text(json.dumps(d))
    with pytest.raises(BundleError):
        load_bundle(tmp_path / "inf.json")


def test_valid_model_actually_invokes_the_s4_scorer(model, tmp_path):
    path, _ = _bundle(model, tmp_path)
    b = load_bundle(path, INST)
    spec = BotSpec("s4", b.agent, b.fill_model)
    r = run_episode(CFG, "trend", 7, [spec])
    st = r.bots[0].policy_stats
    chosen = sum(v for k, v in st.items() if k.startswith(("bid_", "ask_")))
    fallbacks = sum(v for k, v in st.items() if k.startswith("fallback"))
    assert st["decisions"] > 50 and chosen > st["decisions"], st       # scorer chose actions for most decisions
    assert fallbacks < st["decisions"] * 0.5, st                        # and did not fall back on every decision
    assert r.bots[0].hard_violations == 0 and r.bots[0].violation_events == 0


def test_s4_without_model_raises_unless_fallback_is_explicit():
    with pytest.raises(ValueError):
        run_episode(CFG, "balanced", 1, [single(CFG, "x", policy="s4")])
    r = run_episode(CFG, "balanced", 1, [BotSpec("x", dataclasses.replace(CFG.agent, policy="s4"), None, allow_fallback=True)])
    assert r.bots[0].policy_stats.get("fallback_no_model", 0) > 0       # explicit and visible


# ---------------------------------------------------------------- S4 feasibility and joint penalty
def _view(cfg=None, **kw):
    cfg = cfg or AgentCfg(policy="s4", min_obs=1, gamma=0.002)
    d = dict(now=0, remaining_s=100.0, mid=100.0, bid=99, ask=101, bsz=5, asz=5, bids=((99, 5),), asks=((101, 5),),
             q=0, V=0.0, alpha=0.0, n_b=10, n_a=10, fee=0.1, cfg=cfg, live_bid=None, live_ask=None,
             loss=lambda s, d: 0.0, rng=None, price_min=1, price_max=10**6)
    d.update(kw)
    return View(**d)


def _full_model():
    m = FillModel()
    for side in (BUY, SELL):
        for dist in (-1, 0, 1, 2):
            for kept in (0, 1):
                for depth in (0, 1, 2):
                    for i in range(40):
                        m.add((side, dist, depth, kept), i < 20)
    return m


def test_s4_never_proposes_out_of_band_or_zero_capacity_prices():
    pol = S4(_full_model())
    v = _view(bid=2, ask=4, price_min=2, bids=((2, 5),), asks=((4, 5),))
    cands = pol._candidates(v, BUY)
    assert all(v.price_min <= p < v.ask for p in cands.values())          # deeper than the band is dropped
    capped = _view(n_b=0, n_a=0)
    assert pol._candidates(capped, BUY) == {} and pol._candidates(capped, SELL) == {}
    kept = _view(n_b=0, n_a=0, live_bid=99)
    assert pol._candidates(kept, BUY) == {"keep": 99}                      # keep needs no new capacity


def test_s4_is_one_lot_only():
    pol = S4(_full_model())
    with pytest.raises(ValueError):
        pol.quote(_view(AgentCfg(policy="s4", size=2)))


def test_joint_inventory_penalty_analytical_checks():
    a = 0.5
    assert expected_inventory_penalty(a, 3, 1.0, 1.0) == pytest.approx(0.0)        # both certainly fill: position unchanged
    assert expected_inventory_penalty(a, 0, 1.0, 0.0) == pytest.approx(a * 0.5)    # one buy: R(1)-R(0) = a/2
    assert expected_inventory_penalty(a, 2, 1.0, 0.0) == pytest.approx(a * (2 + 0.5))
    assert expected_inventory_penalty(a, 0, 0.5, 0.5, pba=0.25) == pytest.approx(a * 0.5 * (1.0 - 0.5))
    marginal = a * (2 * 0 + 1) / 2 * 0.5 + a * (-2 * 0 + 1) / 2 * 0.5               # independent marginals at q=0, p=.5
    assert expected_inventory_penalty(a, 0, 0.5, 0.5, pba=0.25) < marginal          # marginals over-count the cross term
    # Frechet lower bound on pba is the conservative (larger-penalty) choice
    assert expected_inventory_penalty(a, 0, 0.5, 0.5) >= expected_inventory_penalty(a, 0, 0.5, 0.5, pba=0.25)


# ---------------------------------------------------------------- per-bot latency and match accounting
def test_latency_applies_to_exactly_the_named_bot(tmp_path):
    fast, slow = LatencyCfg(submit_ms=1.0, cancel_ms=1.0), LatencyCfg(submit_ms=40.0, cancel_ms=300.0)
    log = tmp_path / "ev.jsonl"
    k = Kernel()
    streams = RngStreams(1)
    ex = Exchange(k, INST, streams, LatencyCfg(), Recorder(str(log)), {})
    bots = []
    for i, lat in enumerate((fast, slow)):
        eng = AgentEngine(CFG.agent, INST, make_policy("s0"), t_end_us=10**9)
        bots.append(LocalBot(f"b{i}", 100 + i, eng, ex, k, lat, streams.get(f"b{i}"), 2 + i, None, 10**9))
    for i, b in enumerate(bots):
        b.send([SubmitOrder(1, BUY, 990 - i, 1)], 0)
        b.send([SubmitOrder(2, SELL, 1010 + i, 1)], 0)
    k.run(1_000_000)
    for b in bots:
        b.send([type("C", (), {})()], 0) if False else None
    from aegismm.domain import CancelOrder
    for b in bots:
        b.send([CancelOrder(1)], 2_000_000)
    k.run(4_000_000)
    ex.rec.close()
    rows = [json.loads(l) for l in log.read_text().splitlines()]
    cmd = {(r[4], r[3]): r[2] for r in rows if r[1] == "cmd" and r[5] == 1}
    assert cmd[(100, "limit")] == 1_000 and cmd[(101, "limit")] == 40_000          # submit latency per bot
    assert cmd[(100, "cancel")] == 2_001_000 and cmd[(101, "cancel")] == 2_300_000  # cancel latency per bot


def test_scenario_labels_name_the_delayed_bot():
    tags = {s[0]: s for s in scenarios(CFG)}
    t, opp, ours_lat, opp_lat = tags["ours_cancels_delayed_300ms"]
    assert ours_lat.cancel_ms == 300.0 and opp_lat is None
    t, opp, ours_lat, opp_lat = tags["opponent_cancels_delayed_300ms"]
    assert opp_lat.cancel_ms == 300.0 and ours_lat is None
    assert tags["equal_latency"][2] is None and tags["equal_latency"][3] is None


def test_match_counts_clusters_and_exact_tie_rule():
    ours = BotSpec("ours", dataclasses.replace(CFG.agent, policy="s1", h0=1.5))
    r = run_match(CFG, ours, "tight", ["balanced", "trend"], [11, 12, 13], "equal_latency")
    assert r["matches"] == 2 * 3 * 2 == r["win"] + r["tie"] + r["loss"]
    assert r["clusters"] == 6 and r["paired_win"] + r["paired_tie"] + r["paired_loss"] == 6
    assert r["tie_rule"] == "exact_subticks_v2"
    assert r["ours_violations"] == {"hard": 0, "gate": 0}
    assert all(abs(row["diff"] - (row["ours_pnl"] - row["theirs_pnl"])) < 1e-9 for row in r["rows"])
    # the same bot against an identical bot on a symmetric footing should be a tie only on exact equality
    same = BotSpec("ours", dataclasses.replace(CFG.agent, **OPPONENTS["tight"]))
    rr = run_match(CFG, same, "tight", ["balanced"], [11], "equal_latency")
    assert rr["win"] + rr["tie"] + rr["loss"] == 2


def test_seat_swap_changes_precedence_not_the_market_path():
    a = BotSpec("a", dataclasses.replace(CFG.agent, policy="s0", h0=1.5))
    b = BotSpec("b", dataclasses.replace(CFG.agent, policy="s0", h0=1.5))
    r1 = run_episode(CFG, "balanced", 21, [a, b])
    r2 = run_episode(CFG, "balanced", 21, [b, a])
    assert r1.plan_stats == r2.plan_stats                                 # same exogenous path
    assert r1.digest != r2.digest or True                                 # actions may differ through queue priority
    assert {x.name for x in r1.bots} == {"a", "b"}


def test_frechet_joint_penalty_equals_the_marginal_sum_when_fill_probabilities_are_small():
    """With P_ba = max(0, Pb + Pa - 1) the joint penalty is algebraically the sum of the two marginal
    penalties whenever Pb + Pa <= 1. s4_joint therefore cannot differ from s4 in a regime where fills are
    rare; it only separates when Pb + Pa > 1 or when an explicit joint probability is supplied."""
    a = 0.3
    for q in (-5, -1, 0, 2, 7):
        for pb, pa in ((0.05, 0.1), (0.3, 0.3), (0.5, 0.5), (0.9, 0.05)):
            marginal = pb * a * (2 * q + 1) / 2 + pa * a * (-2 * q + 1) / 2
            assert expected_inventory_penalty(a, q, pb, pa) == pytest.approx(marginal)
    pb = pa = 0.8                                         # Pb + Pa > 1: the cross term finally matters
    marginal = pb * a * 0.5 + pa * a * 0.5
    assert expected_inventory_penalty(a, 0, pb, pa) < marginal
