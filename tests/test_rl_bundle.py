"""Selectors, the gate, and the fail-closed schema v2 artifact."""
import copy
import dataclasses
import json
import random

import pytest

from aegismm.adapters.contract import Capabilities
from aegismm.agent.bundle import BundleError, build_rl_bundle, load_bundle, save_bundle, sha
from aegismm.agent.catalog import Menu
from aegismm.agent.observation import DIM, FIELDS
from aegismm.agent.policies import make_policy
from aegismm.agent.selector import Selector, forward
from aegismm.evaluation.runner import BotSpec, run_episode
from rl_helpers import CFG, NORM, ROOT, SEED, bot, child_bot, net, spec


def const_net(q):
    return ((tuple((0.0,) * DIM for _ in q), tuple(float(v) for v in q)),)


def menu12(mask=None, incumbent=6):
    mask = mask or [True] * 12
    return Menu([(1, 2)] * 12, [i if ok else 0 for i, ok in enumerate(mask)], mask, {}, incumbent)


X = (0.0,) * DIM


def pick(nets, gate=None, menu=None, **kw):
    return Selector(spec("network", nets=tuple(nets), gate=gate, **NORM, **kw)).choose(X, menu or menu12(), None)


def test_argmax_respects_the_mask_and_breaks_ties_low():
    q = [0, 1, 5, 2, 5, 0, 0, 0, 0, 0, 0, 0]
    assert pick([const_net(q)]) == 2
    m = [True] * 12
    m[2] = False
    assert pick([const_net(q)], menu=menu12(m)) == 4


def test_gate_moves_away_from_the_incumbent_only_with_margin_and_agreement():
    base = [0.0] * 12
    a, b = list(base), list(base)
    a[1], b[1], a[2], b[2] = 1.0, -0.6, 0.15, 0.15          # action 1: better on average, replicas disagree
    nets = [const_net(a), const_net(b)]
    assert pick(nets, {"margin": 0.0, "c": 0.0}) == 1
    assert pick(nets, {"margin": 0.0, "c": 1.0}) == 2
    assert pick(nets, {"margin": 0.3, "c": 1.0}) == 6
    assert pick(nets, {"margin": 1e9, "c": 0.0}) == 6
    assert pick([const_net(a)], {"margin": 0.0, "c": 0.0}, menu12(incumbent=-1)) == 1


def test_infinite_gate_is_exactly_the_incumbent_in_the_market():
    s = bot(spec("network", nets=(net(seed=5),), gate={"margin": 1e9, "c": 0.0}, **NORM))
    for reg in ("balanced", "shift"):
        assert run_episode(CFG, reg, SEED, [s]).digest == run_episode(CFG, reg, SEED, [child_bot("s4_joint")]).digest


def test_ablation_removes_actions_and_inputs():
    from aegismm.rl.pipeline import ablation_spec
    ab = ablation_spec()
    s = bot(spec("random", **ab))
    st = run_episode(CFG, "balanced", SEED, [s]).bots[0].policy_stats
    assert not any(k.startswith(("a_s3", "a_s4")) for k in st)
    sel = Selector(spec("network", nets=(net(),), **NORM, **ab))
    assert sel.normalize((1.0,) * DIM)[FIELDS.index("ofi")] == 0.0


@pytest.mark.parametrize("bad", [
    dict(nets=()), dict(nets=(net(k=11),)), dict(mean=(0.0,) * 3), dict(scale=(0.0,) * DIM), dict(gate={"margin": -1.0, "c": 0.0}),
    dict(gate={"margin": 1.0}), dict(banned=(0,)), dict(zeroed=("nope",)),
    dict(nets=(((tuple((float("nan"),) * DIM for _ in range(12)), (0.0,) * 12),),))])
def test_malformed_selectors_are_rejected(bad):
    kw = {"nets": (net(),), **NORM, **bad}
    with pytest.raises(ValueError):
        spec("network", **kw)


def test_nonfinite_scores_withdraw_instead_of_trading():
    s = bot(spec("network", nets=(((tuple((1e308,) * DIM for _ in range(12)), (1e308,) * 12),),), **NORM))
    r = run_episode(CFG, "balanced", SEED, [s]).bots[0]
    assert r.policy_stats.get("nonfinite_withdraw", 0) > 0 and r.hard_violations == 0


def test_policy_needs_an_explicit_matching_resource():
    for a in (("s5_hybrid", None), ("s5_direct", spec("random")), ("s2", spec("random"))):
        with pytest.raises(ValueError):
            make_policy(a[0], rl=a[1])


# ------------------------------------------------------------------ artifact
def raw_bundle(**kw):
    b = bot(spec("network", nets=(net(seed=1), net(seed=2)), gate={"margin": 0.05, "c": 1.0}, **NORM))
    return b, build_rl_bundle(b.rl, b.cfg, CFG.instrument, {"train": [1, 2]}, {"algorithm": "test"}, {}, {})


def test_round_trip_trades_identically(tmp_path):
    b, raw = raw_bundle()
    save_bundle(raw, tmp_path / "b.json")
    got = load_bundle(tmp_path / "b.json", CFG.instrument, Capabilities())
    r = BotSpec("x", got.agent, got.fill_model, rl=got.rl)
    assert run_episode(CFG, "trend", SEED, [r]).digest == run_episode(CFG, "trend", SEED, [b]).digest


def rehash(raw):
    raw = copy.deepcopy(raw)
    raw.pop("bundle_sha256", None)
    raw["bundle_sha256"] = sha(raw)
    return raw


@pytest.mark.parametrize("mutate", [
    lambda r: r["selector"]["nets"][0][0][1].__setitem__(0, 9.0),                   # no rehash: tampering
    lambda r: r.update(rehash({**r, "extra": 1})), lambda r: r.update(rehash({**r, "policy_id": "s9"})),
    lambda r: (r["observation_schema"].update(version=2), r.update(rehash(r))),
    lambda r: (r["action_schema"]["ids"].reverse(), r.update(rehash(r))),
    lambda r: (r["fallback"].update(mode="s2_fee"), r.update(rehash(r))),
    lambda r: (r["selector"]["nets"][0][0][1].pop(), r.update(rehash(r))),
    lambda r: (r["fill_model"].update(a=9.0), r.update(rehash(r))),
    lambda r: (r["children"].pop("s3"), r.update(rehash(r))),
    lambda r: (r["children"]["s3"].update(decision_ms=500), r.update(rehash(r))),
    lambda r: (r["selector"].pop("gate"), r.update(rehash(r))), lambda r: r.pop("bundle_sha256"),
    lambda r: r.update(schema_version=3)])
def test_bad_artifacts_fail_closed(tmp_path, mutate):
    _, raw = raw_bundle()
    raw = json.loads(json.dumps(raw))
    mutate(raw)
    (tmp_path / "b.json").write_text(json.dumps(raw))
    with pytest.raises(BundleError):
        load_bundle(tmp_path / "b.json", CFG.instrument)


def test_venue_mismatch_is_rejected(tmp_path):
    _, raw = raw_bundle()
    save_bundle(raw, tmp_path / "b.json")
    with pytest.raises(BundleError):
        load_bundle(tmp_path / "b.json", dataclasses.replace(CFG.instrument, maker_fee_sub=11))
    for cap in (Capabilities(depth_levels=1), Capabilities(public_trades=False), Capabilities(snapshots=False)):
        with pytest.raises(BundleError):
            load_bundle(tmp_path / "b.json", CFG.instrument, cap)


def test_runtime_package_does_not_import_torch():
    import subprocess
    import sys
    code = ("import sys; import aegismm.cli, aegismm.agent.rl_policy, aegismm.agent.bundle, aegismm.rl.pipeline, "
            "aegismm.rl.environment; assert 'torch' not in sys.modules")
    subprocess.run([sys.executable, "-c", code], check=True, env={"PYTHONPATH": str(ROOT / "src")})


def test_forward_by_hand():
    n = ((((1.0, -1.0), (2.0, 0.0)), (0.0, -1.0)), (((1.0, 1.0),), (0.5,)))
    assert forward(n, (1.0, 3.0)) == [pytest.approx(0 + 1 + 0.5)]
