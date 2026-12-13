"""The handoff rule, the two wrappers and their pinned manifests."""
import copy
import dataclasses
import json
import math
import pickle
import random

import pytest

from aegismm.agent.bundle import BundleError, load_bundle, sha
from aegismm.agent.composite import build_composite, load_composite
from aegismm.agent.engine import AgentEngine
from aegismm.agent.handoff import C, H, Handoff, HandoffPolicy, HandoffRule, overlapping, reach
from aegismm.agent.policies import Quote
from aegismm.domain import BUY, SELL, BookUpdate
from aegismm.evaluation import check4_trace as tr
from aegismm.evaluation.check4_stages import inference_replay, sample
from aegismm.evaluation.p4_run import Task, run_task
from aegismm.evaluation.runner import BotSpec, EpisodeSession
from c3_helpers import view
from c4_helpers import SETUP
from rl_helpers import ROOT

M, MP = HandoffRule(False), HandoffRule(True)
CFG = SETUP.cfg
SEED = 410005                                                                   # an old debug seed


# ---------------------------------------------------------------------- the rule
def modes(rule, steps, epoch=0):
    s = Handoff(rule)
    return "".join(s.step(*x, *((epoch,) if len(x) == 5 else ())) for x in steps)


def test_reach_counts_every_executable_lot_on_both_ends():
    assert reach(3, 2, 0) == 5 and reach(-3, 0, 2) == 5 and reach(0, 1, 1) == 1 and reach(4, 0, 9) == 5 and reach(-4, 9, 0) == 5
    r = random.Random(1)
    for _ in range(500):
        q, ub, ua = r.randint(-10, 10), r.randint(0, 3), r.randint(0, 3)
        assert reach(q, ub, ua) == max(abs(q + b - a) for b in range(ub + 1) for a in range(ua + 1))        # every combination of fills


@pytest.mark.parametrize("rule", (M, MP))
def test_thresholds_are_exact(rule):
    quiet = (0, 1, 1, 0, 0)
    assert modes(rule, [quiet, (3, 1, 0, 0, 0), (4, 1, 0, 0, 0)]) == "CCH"                  # 4 is not enough, 5 is
    assert modes(rule, [(-4, 0, 1, 0, 0), (3, 1, 0, 0, 0)] * 3) == "HHHHHH"                 # 4 neither enters nor releases
    assert modes(rule, [(5, 0, 1, 0, 0), (2, 1, 0, 0, 0), (2, 1, 0, 0, 0)]) == "HHC"        # 3 twice in a row releases
    assert modes(rule, [(5, 0, 1, 0, 0), (2, 1, 0, 0, 0), (3, 1, 0, 0, 0), (2, 1, 0, 0, 0), (2, 1, 0, 0, 0)]) == "HHHHC"     # 4 starts the count again
    assert modes(rule, [(3, 2, 0, 1, 0)]) == "H"                                           # q=3 with two bids reaches 5 although one is being cancelled


def test_only_mp_reacts_to_overlapping_cancels():
    over = (0, 2, 0, 1, 0)
    assert overlapping(2, 0, 1, 0) and overlapping(0, 2, 0, 1) and overlapping(2, 1, 2, 0)
    assert not overlapping(1, 1, 1, 1) and not overlapping(2, 0, 0, 0) and not overlapping(1, 2, 1, 0)     # opposing orders are no overlap
    assert modes(M, [over, over]) == "CC" and modes(MP, [over, over]) == "HH"
    assert modes(MP, [over, (0, 1, 0, 0, 0), over, (0, 1, 0, 0, 0), (0, 1, 0, 0, 0)]) == "HHHHC"          # a repeated overlap restarts the count


def test_a_new_epoch_forgets_the_mode_before_the_rule_is_applied():
    s = Handoff(M)
    assert [s.step(5, 0, 0, 0, 0, 0), s.step(4, 0, 0, 0, 0, 0), s.step(4, 0, 0, 0, 0, 1), s.step(5, 0, 0, 0, 0, 2)] == [H, H, C, H]
    s = Handoff(M)
    s.step(5, 0, 0, 0, 0, 0), s.step(0, 0, 0, 0, 0, 0)
    assert s.step(5, 0, 0, 0, 0, 1) == H and s.clear == 0


def test_properties_of_the_rule_over_random_histories():
    r = random.Random(3)
    for _ in range(200):
        a, b = Handoff(M), Handoff(MP)
        for _ in range(80):
            q, ub, ua = r.randint(-8, 8), r.randint(0, 2), r.randint(0, 2)
            x = (q, ub, ua, r.randint(0, ub), r.randint(0, ua), r.random() < .02)
            m, mp = a.step(*x), b.step(*x)
            assert m == C or mp == H                                              # whatever M hands over, MP hands over
            assert reach(q, ub, ua) < 5 or (m, mp) == (H, H)
            mirrored = (-q, ua, ub, x[4], x[3], x[5])
            assert overlapping(*mirrored[1:5]) == overlapping(*x[1:5]) and reach(*mirrored[:3]) == reach(*x[:3])


@pytest.mark.parametrize("kw", [{"enter": 3}, {"release": -1}, {"clocks": 0}, {"enter": True}, {"overlap": 1}])
def test_malformed_rules_are_refused(kw):
    with pytest.raises(ValueError):
        HandoffRule(**{"overlap": False, **kw})


# ---------------------------------------------------------------------- the wrapper
def make(name):
    return SETUP.bots[name].factory()


class Forced(HandoffPolicy):
    """The wrapper with its rule replaced by a constant."""
    def __init__(self, mode, h, c):
        super().__init__(M, h, c)
        self.state.step = lambda *a: mode


class ForcedFactory:
    def __init__(self, mode):
        self.mode = mode

    def __call__(self):
        return Forced(self.mode, SETUP.bots["H"].rl, SETUP.bots["C"].rl)


@pytest.mark.parametrize("mode", (H, C))
@pytest.mark.parametrize("kw", [dict(regime="trend"), dict(regime="thin", perturb="stress", lat=(("X", "slow_cancel"),))])
def test_a_forced_mode_is_exactly_the_parent_over_whole_episodes(mode, kw):
    t = Task("t", seed=SEED, bots=("X", "improver"), **kw)
    a = run_task(CFG, {**SETUP.bots, "X": dataclasses.replace(SETUP.bots[mode], name="X")}, t)
    b = run_task(CFG, {**SETUP.bots, "X": BotSpec("X", SETUP.bots["M"].cfg, factory=ForcedFactory(mode))}, t)
    assert a == b and a[0]["fills"] > 20


@pytest.mark.parametrize("mode", (H, C))
def test_a_forced_mode_is_the_parent_across_a_feed_gap(mode):
    """The same deliveries, with public updates lost for a while, to the parent and to the wrapper."""
    parent = SETUP.bots[mode]
    s = EpisodeSession(CFG, "balanced", SEED, [dataclasses.replace(parent, name="X")])
    e, log = s.live[0][0].engine, []
    on_event, decide = e.on_event, e.decide
    e.on_event = lambda x, now: (log.append((now, x)), on_event(x, now))[1]
    e.decide = lambda now: (log.append((now, None)), decide(now))[1]
    s.k.run(40_000_000)

    def rerun(policy):
        g, out = AgentEngine(parent.cfg, CFG.instrument, policy, t_end_us=s.T), []
        for now, x in log:
            if x is None:
                out.append(g.decide(now))
            elif not (isinstance(x, BookUpdate) and 20_000_000 < now < 21_000_000):
                g.on_event(x, now)
        return out, g.feat.epoch
    a, b = rerun(_native(parent)), rerun(ForcedFactory(mode)())
    assert a == b and a[1] > 0 and sum(map(len, a[0])) > 50


def _native(spec):
    from aegismm.agent.policies import make_policy
    return make_policy(spec.cfg.policy, spec.fill_model, False, spec.rl)


def test_both_children_see_every_view_once_and_share_nothing():
    p = make("M")
    seen = {H: 0, C: 0}
    for n, k in p.children.items():
        def counted(v, n=n, f=k.observe):
            seen[n] += 1
            return f(v)
        k.observe = counted
    for i in range(12):
        p.quote(view(now=5_000_000 + i * 250_000, q=5 if i > 5 else 0))
    assert seen == {H: 12, C: 12} and p.stats()["mode_H"] == 6 and p.stats()["to_H"] == 1
    a, b = p.children[H], p.children[C]
    assert a.obs is not b.obs and a.obs.hist is not b.obs.hist and a.catalog is not b.catalog and a.selector is not b.selector
    assert a.selector.s.mean != b.selector.s.mean and a.catalog.children["s4_joint"] != b.catalog.children["s4_joint"]
    assert len(a.obs.hist) == len(b.obs.hist) == 12


def test_only_the_selected_child_acts_and_its_own_menu_is_used():
    for q, mode in ((0, C), (6, H)):
        p = make("M")
        out = p.quote(view(q=q))
        d, k = p.last, p.children[mode]
        assert d.mode == mode and out is d.quote
        assert (out.bid_px, out.ask_px) == d.choices[mode].menu.quotes[d.action]
        assert k.stats()["decisions"] == 1 and p.children[C if mode == H else H].stats() == {}


@pytest.mark.parametrize("q", (0, 6))
@pytest.mark.parametrize("where", ("active_net", "active_obs", "inactive_obs"))
def test_any_numerical_fault_withdraws_and_is_counted_where_the_runner_looks(q, where):
    p = make("MP")
    mode = H if q else C
    other = C if mode == H else H

    def bad(*a, **k):
        raise FloatingPointError("injected")
    if where == "active_net":
        p.children[mode].selector.choose = bad
    else:
        p.children[mode if where == "active_obs" else other].obs.build = bad
    out = p.quote(view(q=q))
    assert (out.bid_px, out.ask_px, out.bid_sz, out.ask_sz) == (None, None, 0, 0)
    assert p.stats()["nonfinite_withdraw"] == 1 and p.last is None


@pytest.mark.parametrize("bad", (math.nan, math.inf, 1e308))
def test_nonfinite_inputs_reach_the_child_checks(bad):
    p = make("M")
    out = p.quote(view(V=bad, alpha=bad) if bad != 1e308 else view(loss=math.inf))
    assert p.stats().get("nonfinite_withdraw") == 1 and out.bid_px is None and out.ask_px is None


def test_the_fault_is_visible_in_a_stored_row():
    class Broken:
        def __call__(self):
            p = make("M")
            f, n = p.children[H].obs.build, [0]

            def build(v, menu):
                n[0] += 1
                if n[0] == 50:
                    raise OverflowError("injected")
                return f(v, menu)
            p.children[H].obs.build = build
            return p
    from aegismm.evaluation.check4_rows import problem_of
    rows = tr.play(CFG, {"M": BotSpec("M", SETUP.bots["M"].cfg, factory=Broken())}, Task("t", "balanced", SEED, ("M",)))
    assert rows[0]["nonfinite"] == 1 and problem_of(rows[0]) == "unsafe: nonfinite=1"


# ---------------------------------------------------------------------- causality and passive tracing
@pytest.mark.parametrize("name", ("M", "MP"))
def test_tracing_changes_no_action_and_no_event(name):
    t = Task("t", "thin", SEED, (name, "opp_h"), perturb="stress", lat=((name, "slow_cancel"),))
    plain, traced = run_task(CFG, SETUP.bots, t), tr.play(CFG, SETUP.bots, t)
    assert [{k: r[k] for k in plain[0]} for r in traced] == plain
    r = traced[0]
    assert r["h_clocks"] > 0 and r["to_h"] >= r["to_c"] >= 1 and 0 < r["vs_c"] <= r["h_clocks"]
    assert r["vs_m"] == 0 if name == "M" else r["vs_m"] <= r["m_mode_differs"]


@pytest.mark.parametrize("name", ("M", "MP", "C"))
def test_the_policy_is_a_function_of_what_was_delivered(name):
    d = inference_replay(CFG, SETUP.bots[name], "trend", SEED)
    assert d["ok"] and d["decisions"] == 600 and d["different"] == 0


def test_hidden_truth_does_not_reach_the_policy():
    """Two episodes with equal deliveries and different hidden futures are equal until the market itself differs."""
    def actions(change):
        def alter(plan):
            cut = 60_000_000 // plan.step_us
            return dataclasses.replace(plan, F=plan.F[:cut] + [x + change for x in plan.F[cut:]])
        s = EpisodeSession(CFG, "trend", SEED, [SETUP.bots["MP"]], plan_transform=alter)
        e, out = s.live[0][0].engine, []
        decide = e.decide
        e.decide = lambda now: (out.append((now, decide(now))), out[-1][1])[1]
        s.k.run(s.T)
        return out
    a, b = actions(0.0), actions(25.0)
    early = [x for x in a if x[0] < 60_000_000]
    assert early == [x for x in b if x[0] < 60_000_000] and len(early) == 240 and a != b


def test_names_and_seats_do_not_change_a_deterministic_policy():
    t = lambda bots: tr.play(CFG, {**SETUP.bots, "renamed": dataclasses.replace(SETUP.bots["MP"], name="renamed")}, Task("t", "balanced", SEED, bots))
    a, b = t(("MP", "tight")), t(("renamed", "tight"))
    same = lambda r: {k: v for k, v in r.items() if k not in ("policy", "bot", "lineup", "task")}
    assert [same(r) for r in a] == [same(r) for r in b]


@pytest.mark.parametrize("focal,rival,even", [("H", "opp_h", True)])
def test_self_play_of_the_incumbent_is_symmetric_at_equal_latency_only(focal, rival, even):
    play = lambda bots, **kw: {r["bot"]: r["pnl_sub"] for r in tr.play(CFG, SETUP.bots, Task("t", "thin", SEED, bots, **kw))}
    a, b = play((focal, rival)), play((rival, focal))
    assert (a[focal], a[rival]) == (b[rival], b[focal])
    lat = dict(lat=((focal, "slow_feed"),), perturb="stress")
    a, b = play((focal, rival), **lat), play((rival, focal), **lat)
    assert (a[focal], a[rival]) != (b[rival], b[focal])


# ---------------------------------------------------------------------- observers
def test_raced_fills_are_split_by_venue_time_and_counted_once():
    class O:
        def __init__(self, c):
            self.cancel_ts = c
    f = lambda cid, t: {"cid": cid, "t": t}
    assert tr.raced({1: O(100), 2: O(None), 3: O(100), 4: O(0)}, [f(1, 99), f(3, 100), f(4, 1), f(2, 500), f(9, 5)]) == (1, 1, 1)


def test_time_at_large_positions_uses_execution_times():
    f = lambda t, side: {"t": t * 10**6, "side": side, "qty": 1}
    path = [f(10, BUY), f(20, BUY), f(50, SELL), f(60, SELL), f(70, SELL), f(80, SELL)]
    assert tr.time_at(path, 100 * 10**6, 2) == 30 + 20 and tr.time_at(path, 100 * 10**6, 1) == 50 + 30 and tr.time_at([], 10**6, 1) == 0


def test_plan_digest_sees_every_draw():
    from aegismm.sim.scenarios import build_plan
    p = build_plan("trend", SEED, CFG.sim)
    assert tr.plan_digest(p) == tr.plan_digest(build_plan("trend", SEED, CFG.sim)) != tr.plan_digest(build_plan("trend", SEED + 1, CFG.sim))
    assert tr.plan_digest(p) != tr.plan_digest(dataclasses.replace(p, noise=p.noise[:-1]))


# ---------------------------------------------------------------------- manifests
PATHS = {"H": "results/phase3/selected_bundle.json", "C": "results/phase4/main/bundles/c4_quantile.json"}


@pytest.mark.parametrize("name", ("handoff_m", "handoff_mp"))
def test_the_stored_manifest_is_the_one_this_code_builds(name):
    x = load_composite(ROOT / f"results/check4/{name}.json", ROOT, CFG.instrument)
    assert x.raw == build_composite(name, ROOT, PATHS) and x.factory()().name == name
    assert pickle.loads(pickle.dumps(x.factory()))().rule == x.rule


def _write(tmp_path, d, rehash=True):
    if rehash and isinstance(d, dict) and "sha256" in d:
        d = {**d, "sha256": sha({k: v for k, v in d.items() if k != "sha256"})}
    f = tmp_path / "x.json"
    f.write_text(json.dumps(d))
    return f


BASE = json.loads((ROOT / "results/check4/handoff_m.json").read_text())


@pytest.mark.parametrize("edit,rehash", [
    (lambda d: d["rule"].update(enter=6), False), (lambda d: d["rule"].update(enter=6), True), (lambda d: d["rule"].update(overlap=True), True),
    (lambda d: d.update(policy_id="handoff_x"), True), (lambda d: d.update(schema="aegismm.composite/2"), True), (lambda d: d.update(extra=1), True), (lambda d: d.pop("agent"), True),
    (lambda d: d["children"].pop("C"), True), (lambda d: d["children"].update(H=d["children"]["C"]), True), (lambda d: d["children"]["C"].update(bundle_sha256="0" * 64), True),
    (lambda d: d["children"]["C"].update(file_sha256="0" * 64), True), (lambda d: d["children"]["C"].update(path="results/nothing.json"), True),
    (lambda d: d["children"]["C"].update(path="../x.json"), True), (lambda d: d["children"]["C"].update(path="/etc/hosts"), True), (lambda d: d["agent"].update(Q=20), True),
    (lambda d: d["instrument"].update(maker_fee_sub=0), True), (lambda d: d.update(eligibility="confirmed"), True)])
def test_a_changed_manifest_aborts(tmp_path, edit, rehash):
    d = copy.deepcopy(BASE)
    edit(d)
    with pytest.raises(BundleError):
        load_composite(_write(tmp_path, d, rehash), ROOT, CFG.instrument)


@pytest.mark.parametrize("text", ("", "[]", "{", "null", '{"schema": 1, "schema": 2}'))
def test_malformed_files_abort(tmp_path, text):
    f = tmp_path / "x.json"
    f.write_text(text)
    with pytest.raises(BundleError):
        load_composite(f, ROOT)
    with pytest.raises(BundleError):
        load_composite(tmp_path / "missing.json", ROOT)


def test_manifests_and_bundles_are_not_interchangeable():
    with pytest.raises(BundleError):
        load_bundle(ROOT / "results/check4/handoff_m.json")
    with pytest.raises(BundleError):
        load_composite(ROOT / PATHS["H"], ROOT)
    with pytest.raises(BundleError):
        load_composite(ROOT / "results/check4/handoff_m.json", ROOT, expect="0" * 64)
    with pytest.raises(BundleError):
        load_composite(ROOT / "results/check4/handoff_m.json", ROOT, dataclasses.replace(CFG.instrument, maker_fee_sub=0))


@pytest.mark.parametrize("name", ("C", "MP"))
def test_the_sample_checks_the_same_policy_path(name):
    d = sample(SETUP, name, SEED)
    assert d["pass"] and all(d["checks"].values()) and d["artifact"] == SETUP.pins[name]["artifact"]


def test_a_quote_info_is_complete_for_a_decision_log():
    p = make("M")
    v = view(cfg=dataclasses.replace(SETUP.bots["M"].cfg, log_decisions=True))
    q = p.quote(v)
    assert isinstance(q, Quote) and {"id", "mode", "mask", "scores", "incumbent"} <= set(q.info)
