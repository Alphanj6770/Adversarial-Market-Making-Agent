"""Regression tests of the CHECK 1 audit (docs/design-history/CHECK1_RESULTS.md), grouped by its item numbers."""
import copy
import dataclasses
import json
import math
import random
import threading
from types import SimpleNamespace

import pytest

from aegismm import cli
from aegismm.adapters.contract import Capabilities
from aegismm.agent.bundle import BundleError, build_bundle, build_rl_bundle, load_bundle, sha
from aegismm.agent.catalog import HYBRID_IDS, Catalog, FrozenFillModel, Menu
from aegismm.agent.fillmodel import FillModel
from aegismm.agent.observation import DIM, FIELDS, ObservationBuilder
from aegismm.agent.policies import make_policy
from aegismm.agent.rl_policy import CatalogPolicy
from aegismm.agent.selector import Selector, forward
from aegismm.config import load_config
from aegismm.domain import BUY, SELL
from aegismm.evaluation import match, p4_stats, safety, submission
from aegismm.evaluation.p4_config import PUBLISHED_LOCK, StageError, exclusive, load, write
from aegismm.evaluation.p4_run import Task
from aegismm.evaluation.phase4 import _register, _unspent, run_stage
from aegismm.evaluation.runner import BotResult, BotSpec, run_episode
from rl_helpers import CFG, CHILDREN, FM, NORM, ROOT, SEED, bot, child_bot, net, spec
from test_rl_observations import view

CHAMPION = ROOT / "results/phase3/selected_bundle.json"
DEMO = load_config(ROOT / "configs/submission-demo.toml")


def rehashed(raw):
    body = {k: v for k, v in raw.items() if k != "bundle_sha256"}
    return {**body, "bundle_sha256": sha(body)}


# ------------------------------------------------------------------ C01 / C02: the documented command runs the submitted agent
def short_demo(**kw):
    d = {**DEMO.extra["demo"], "regimes": ["balanced"], "seeds": [410018, 410019], "match_regimes": ["thin"], **kw}
    return dataclasses.replace(DEMO, sim=dataclasses.replace(DEMO.sim, episode_s=30.0), extra={"demo": d})


def test_the_demo_runs_the_champion_and_really_infers(tmp_path):
    s = submission.run(short_demo(), ROOT, tmp_path, say=lambda *_: None)
    b = load_bundle(CHAMPION)
    assert s["pass"] and s["agent"] == "S5H" and s["bundles"]["S5H"] == {"policy_id": "s5_hybrid", "path": "results/phase3/selected_bundle.json", "sha256": b.sha256}
    assert s["recorded"]["inferences"] == s["recorded"]["decisions"] > 50 and s["recorded"]["changed_s4_quote"] > 0
    # the same path as everywhere else: an independent episode of the loaded bundle has the same events
    assert run_episode(short_demo(), "thin", 410018, [BotSpec("other_name", b.agent, rl=b.rl)]).digest == s["recorded"]["digest"]
    for f in ("summary.json", "episodes.csv", "matches.csv", "events.jsonl", "decisions.jsonl"):
        assert (tmp_path / f).stat().st_size > 100
    json.loads((tmp_path / "summary.json").read_text(), parse_constant=lambda c: pytest.fail(f"{c} in JSON"))


def test_the_demo_pins_the_deployed_bundle_and_only_debug_seeds():
    from aegismm.evaluation.p4_config import HISTORICAL
    p4 = load_config(ROOT / "configs/research-phase4.toml")
    d, cfg4 = DEMO.extra["demo"], p4.extra["phase4"]
    assert d["sha256"]["S5H"] == cfg4["sha256"]["s5h"] == json.loads((ROOT / "results/phase3/selected_bundle.json").read_text())["bundle_sha256"]
    lo, hi = cfg4["seeds"]["debug"]
    assert all(lo <= s <= hi and not any(a <= s <= b for a, b in HISTORICAL) for s in (*d["seeds"], d["record"][1]))
    assert (DEMO.instrument, DEMO.latency) == (p4.instrument, p4.latency)


@pytest.mark.parametrize("bad, why", [
    (lambda d: d["bundles"].update(S5H="results/none.json"), "not found"), (lambda d: d["sha256"].update(S5H="0" * 64), "pinned"),
    (lambda d: d["bundles"].update(S5H=d["bundles"]["S4"]), "pinned"), (lambda d: d.update(seeds=[1, 1]), "duplicates"),
    (lambda d: d.update(regimes=["nope"]), "unknown regimes")])
def test_a_wrong_demo_input_stops_before_trading(tmp_path, monkeypatch, capsys, bad, why):
    d = copy.deepcopy(DEMO.extra["demo"])
    bad(d)
    monkeypatch.setattr(cli, "_cfg", lambda *a: dataclasses.replace(DEMO, extra={"demo": d}))
    monkeypatch.setattr(submission, "run", lambda *a: pytest.fail("traded"))
    assert cli.main(["--out", str(tmp_path), "demo"]) == 2 and why in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_a_bundle_for_another_market_is_refused():
    with pytest.raises(BundleError, match="instrument"):
        submission.load_bots(dataclasses.replace(DEMO, instrument=dataclasses.replace(DEMO.instrument, maker_fee_sub=0)), ROOT)


def test_a_failed_check_is_a_failed_demo_and_repeated_runs_keep_both_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "_cfg", lambda *a: short_demo())
    assert cli.main(["--out", str(tmp_path), "demo"]) == 0
    real = submission.run_match

    def unsafe(*a, **k):
        r = real(*a, **k)
        return {**r, "invalid": 2}
    monkeypatch.setattr(submission, "run_match", unsafe)
    assert cli.main(["--out", str(tmp_path), "demo"]) == 1
    runs = sorted(tmp_path.iterdir())
    assert len(runs) == 2 and [json.loads((r / "manifest.json").read_text())["pass"] for r in runs] == [True, False]
    monkeypatch.undo()
    assert cli.main(["replay", str(runs[0])]) == 0                              # with the configuration stored in the run
    assert cli.main(["replay", str(tmp_path)]) == 2


def test_the_image_contains_every_bundle_of_the_default_command():
    text = (ROOT / "Dockerfile").read_text()
    assert all(p in text for p in DEMO.extra["demo"]["bundles"].values()) and 'CMD ["demo"]' in text


def test_the_baseline_demo_keeps_its_digest():
    from aegismm.evaluation.runner import single
    c = load_config(ROOT / "configs/demo.toml")
    assert run_episode(c, "trend", 101, [single(c, "S3", policy="s3")]).digest.startswith("341edfeff374")


# ------------------------------------------------------------------ C06 / C07: no invalid result becomes a score
def fake(mine: dict, theirs: dict, conserved=True, only_seat=None):
    """Replaces run_episode: fixed results, with the fault only in one seating if asked."""
    def run(cfg, reg, sd, bots):
        out = []
        for i, b in enumerate(bots):
            kw = mine if b.name == "me" else theirs
            if only_seat is not None and bots[0].name != ("me" if only_seat == 0 else "opp_x"):
                kw = {}
            x = BotResult(b.name, "s0", **{"pnl_sub": -1000 if b.name != "me" else 500, "invariant_checks": 9, "clean_shutdown": True, **kw})
            x.pnl = x.pnl_sub / 100 if x.scorable else math.nan
            out.append(x)
        return SimpleNamespace(bots=out, book_conserved=conserved)
    return run


def duel(monkeypatch, *a, seeds=(1, 2), **k):
    monkeypatch.setattr(match, "run_episode", fake(*a, **k))
    return match.run_match(CFG, BotSpec("me", CFG.agent), BotSpec("opp_x", CFG.agent), ["balanced"], list(seeds), "t")


LOST = dict(scorable=False, pnl_sub=0)


@pytest.mark.parametrize("mine, theirs", [(LOST, {}), ({}, LOST), (LOST, LOST)])
def test_an_unscorable_match_is_neither_a_win_nor_a_tie(monkeypatch, mine, theirs):
    r = duel(monkeypatch, mine, theirs)
    assert (r["win"], r["tie"], r["loss"], r["matches"], r["attempted"], r["invalid"]) == (0, 0, 0, 0, 4, 4)
    assert r["mean_diff"] is r["lo"] is r["hi"] is None and all(x["diff"] is None and not x["valid"] for x in r["rows"])
    assert "unscorable" in r["rows"][0]["reason"]


def test_one_invalid_seat_drops_both_seats_and_nothing_else(monkeypatch):
    r = duel(monkeypatch, LOST, {}, only_seat=0)
    assert r["invalid"] == 4 and {x["reason"] for x in r["rows"]} == {"ours:unscorable=1", "seat-swapped twin is invalid"}
    ok = duel(monkeypatch, {}, {})
    assert ok["win"] == 4 and ok["invalid"] == 0 and ok["mean_diff"] == 15.0
    tie = duel(monkeypatch, {"pnl_sub": -1000}, {})
    assert tie["tie"] == 4 and tie["mean_diff"] == 0.0
    assert duel(monkeypatch, {}, {}, seeds=(1,))["lo"] is None                    # one cluster has a mean but no interval


FAULTS_1 = {"hard": dict(hard_violations=1), "gate": dict(gate_violations=1), "viol": dict(violation_events=1), "integrity": dict(integrity_incidents=1),
            "halted": dict(counters={"halted": 1}), "nonfinite": dict(policy_stats={"nonfinite_withdraw": 1}), "unscorable": LOST,
            "unclean": dict(clean_shutdown=False), "unchecked": dict(invariant_checks=0)}


@pytest.mark.parametrize("flag", FAULTS_1)
@pytest.mark.parametrize("who", ["ours", "theirs"])
def test_every_safety_failure_of_either_side_invalidates_the_match(monkeypatch, flag, who):
    r = duel(monkeypatch, *((FAULTS_1[flag], {}) if who == "ours" else ({}, FAULTS_1[flag])))
    total, other = (r["ours_safety"], r["opp_safety"]) if who == "ours" else (r["opp_safety"], r["ours_safety"])
    assert r["matches"] == r["win"] == 0 and total[flag] == 4 and not safety.failed(other) and f"{who}:{flag}" in r["rows"][0]["reason"]


def test_an_unbalanced_ledger_invalidates_and_residual_lots_do_not(monkeypatch):
    assert duel(monkeypatch, {}, {}, conserved=False)["invalid"] == 4
    r = duel(monkeypatch, {"unliquidated": 3}, {})                               # valued with the declared penalty, reported
    assert r["invalid"] == 0 and r["rows"][0]["ours_unliquidated"] == 3


def test_the_two_safety_definitions_name_the_same_failures():
    row = dict.fromkeys(p4_stats.SAFETY, 0) | {"scorable": True, "pnl": 0.0, "clean": True, "conserved": True, "checks": 1}
    assert set(p4_stats.unsafe([row])) == set(safety.MEANING) == set(safety.problems(BotResult("a", "s0"), True))


def test_a_real_one_sided_book_has_no_score():
    """The last valid price is missing from the start: a position cannot be valued, so the match has no result."""
    from aegismm.evaluation.runner import EpisodeSession
    s = EpisodeSession(CFG, "balanced", SEED, [child_bot("s2_fee", "a")])
    s.k.run(s.T)
    assert s.ex.ledger.inv[100] != 0 or s.ex.fills_by_owner[100]
    s.ex.ledger.inv[100] += 1
    s.ex.mid_val[:] = [None] * len(s.ex.mid_val)
    b = s.finalize().bots[0]
    assert not b.scorable and math.isnan(b.pnl) and not b.conserved and {"unscorable", "unclean"} <= set(safety.failed(safety.problems(b, b.conserved)))


# ------------------------------------------------------------------ C08: what a bundle may contain
def rl_raw(**agent):
    b = bot(spec("network", nets=(net(seed=1),), **NORM))
    raw = json.loads(json.dumps(build_rl_bundle(b.rl, b.cfg, CFG.instrument, {"t": [1]}, {}, {}, {})))
    raw["agent"].update(agent)
    return raw


def s4_raw(**agent):
    a = CHILDREN["s4_joint"]
    raw = json.loads(json.dumps(build_bundle("s4_joint", a, CFG.instrument, FM, {}, {"t": [1]}, {}, {})))
    raw["agent"].update(agent)
    return raw


def refused(tmp_path, raw, *a):
    (tmp_path / "b.json").write_text(json.dumps(rehashed(raw)))
    with pytest.raises(BundleError) as e:
        load_bundle(tmp_path / "b.json", *a)
    return str(e.value)


def test_unsupported_sizes_are_refused_when_building_loading_and_constructing(tmp_path):
    assert "one-lot" in refused(tmp_path, rl_raw(size=2)) and "one-lot" in refused(tmp_path, s4_raw(size=2))
    assert "hysteresis" in refused(tmp_path, rl_raw(hysteresis=1))
    b = bot(spec())
    two = dataclasses.replace(b.cfg, size=2)
    with pytest.raises(BundleError, match="one-lot"):
        build_rl_bundle(b.rl, two, CFG.instrument, {}, {}, {}, {})
    with pytest.raises(BundleError, match="one-lot"):
        build_bundle("s4_joint", dataclasses.replace(CHILDREN["s4_joint"], size=2), CFG.instrument, FM, {}, {}, {}, {})
    for s in (dataclasses.replace(b, cfg=two), dataclasses.replace(child_bot("s4_joint"), cfg=dataclasses.replace(CHILDREN["s4_joint"], size=2))):
        with pytest.raises(ValueError, match="one-lot"):
            run_episode(CFG, "balanced", SEED, [s])                              # at construction, before the first event


@pytest.mark.parametrize("mutate", [
    lambda r: r["children"].update(extra=r["children"]["s3"]), lambda r: r["children"].update(s3=r["children"]["s3_alpha"]),
    lambda r: r["children"]["s2_fee"].update(w=0.5), lambda r: r["children"]["s3"].update(size=2), lambda r: r["children"]["s3"].update(Q=9),
    lambda r: r["children"]["s3"].update(hysteresis=1), lambda r: r.update(children=[1]), lambda r: r.update(selector=None),
    lambda r: r["selector"].update(nets=3), lambda r: r.update(agent=7), lambda r: r.update(capabilities_required={"snapshots": True}),
    lambda r: r["capabilities_required"].update(depth_levels=1), lambda r: r["capabilities_required"].update(snapshots=False),
    lambda r: r["capabilities_required"].update(public_trades="yes")])
def test_malformed_learned_bundles_are_bundle_errors(tmp_path, mutate):
    raw = rl_raw()
    mutate(raw)
    refused(tmp_path, raw)


def test_snapshots_are_required_for_both_schema_versions(tmp_path):
    for raw in (rl_raw(), s4_raw()):
        (tmp_path / "b.json").write_text(json.dumps(rehashed(raw)))
        assert load_bundle(tmp_path / "b.json", CFG.instrument, Capabilities())
        with pytest.raises(BundleError, match="snapshots"):
            load_bundle(tmp_path / "b.json", CFG.instrument, Capabilities(snapshots=False))


def test_unreadable_files_are_bundle_errors(tmp_path):
    for data in (b"\xff\xfe\x00", b"[1, 2]", b"{", b"null", b"[" * 100_000):
        (tmp_path / "b.json").write_bytes(data)
        with pytest.raises(BundleError):
            load_bundle(tmp_path / "b.json")
    with pytest.raises(BundleError):
        load_bundle(tmp_path)
    raw = s4_raw()
    raw["policy_id"] = ["s4"]
    refused(tmp_path, raw)


def test_every_published_bundle_still_loads():
    n = 0
    for f in (ROOT / "results").rglob("*.json"):
        raw = json.loads(f.read_text())
        if isinstance(raw, dict) and "bundle_sha256" in raw:
            assert load_bundle(f, None, Capabilities()).sha256 == raw["bundle_sha256"]
            n += 1
    assert n >= 12


# ------------------------------------------------------------------ C09: counts that mean something
def counts(**kw):
    return {"a": 5.0, "censored": 1, "total": 5, "outcomes": {"filled": 1, "no_fill": 3, "censored": 1}, "meta": {"window_ms": 250},
            "cells": [[[1, 0, 0, 0], 4, 1]], **kw}


@pytest.mark.parametrize("bad", [
    dict(a=0), dict(a=-1.0), dict(a=float("nan")), dict(a=True), dict(a="5"), dict(total=-1), dict(total=6), dict(censored=True), dict(censored=0),
    dict(cells=[[[1, 0, 0, 0], 1, 4]]), dict(cells=[[[1, 0, 0, 0], 4.0, 1]]), dict(cells=[[[1, 0, 0, 0], 4, -1]]), dict(cells=[[[1, 0, 0, 0], 4]]),
    dict(cells=[[[1, 0, 0, 0], 2, 0], [[1, 0, 0, 0], 2, 1]]), dict(cells=[[[0, 0, 0, 0], 4, 1]]), dict(cells=[[[1, 3, 0, 0], 4, 1]]),
    dict(cells=[[[1, 0, 3, 0], 4, 1]]), dict(cells=[[[1, 0, 0, 2], 4, 1]]), dict(cells=[[[1, 0, 0, False], 4, 1]]), dict(cells=[[1, 4, 1]]),
    dict(cells=5), dict(outcomes={"filled": 1}), dict(outcomes=[1]), dict(meta={"window_ms": 0}), dict(meta={"window_ms": 250.0}), dict(meta=3)])
def test_inconsistent_fill_counts_are_refused(tmp_path, bad):
    with pytest.raises(ValueError):
        FillModel.from_json(json.dumps(counts(**bad)))
    if bad.get("a") == bad.get("a"):                                             # JSON bundles refuse NaN already
        raw = s4_raw()
        raw["fill_model"] = counts(**bad)
        raw["fill_model_sha256"] = sha(raw["fill_model"])
        refused(tmp_path, raw)


def test_valid_and_older_count_files_load_and_every_probability_is_one():
    m = FillModel.from_json(json.dumps(counts()))
    old = {k: v for k, v in counts().items() if k not in ("outcomes", "meta")}
    assert FillModel.from_json(json.dumps(old)).p((1, 0, 0, 0)) == m.p((1, 0, 0, 0)) and json.loads(m.to_json()) == counts()
    keys = [(s, d, b, k) for s in (BUY, SELL) for d in (-1, 0, 1, 2) for b in (0, 1, 2) for k in (0, 1)]
    for model in (m, FM, FillModel()):
        assert all(0 < model.p(k)[0] < 1 for k in keys)
    assert FillModel().p((1, 0, 0, 0)) == (0.5, 0, 0)                            # nothing observed: the prior of the empty side


def test_a_deployed_model_needs_its_horizon_and_bad_keys_or_merges_are_refused(tmp_path):
    raw = s4_raw()
    raw["fill_model"]["meta"] = {}
    raw["fill_model_sha256"] = sha(raw["fill_model"])
    assert "horizon" in refused(tmp_path, raw)
    m = FillModel()
    for key in ((1, 5, 0, 0), (2, 0, 0, 0), (1, 0, 0), (1, 0, 0, True)):
        with pytest.raises(ValueError):
            m.add(key, True)
    assert m.total == 0
    a, b = FillModel.from_json(json.dumps(counts())), FillModel.from_json(json.dumps(counts(meta={"window_ms": 500})))
    for other in (b, FillModel(1.0)):
        with pytest.raises(ValueError):
            a.merge(other)
    a.merge(FillModel.from_json(json.dumps(counts())))
    assert (a.total, a.n[1, 0, 0, 0], a.k[1, 0, 0, 0]) == (10, 8, 2)


def test_a_frozen_model_ignores_later_changes_of_its_source():
    src = FillModel.from_json(json.dumps(counts()))
    f, key = FrozenFillModel(src), (1, 0, 0, 0)
    other = (1, 0, 1, 0)
    before = (src.p(key), src.p(other))
    for _ in range(50):
        src.add(key, True)
    assert (f.p(key), f.p(other)) == before != (src.p(key), src.p(other))


# ------------------------------------------------------------------ C10 / C17: command line
def run_cli(tmp_path, *a, config="[sim]\nepisode_s = 12.0\n"):
    (tmp_path / "c.toml").write_text(config)
    return cli.main(["--config", str(tmp_path / "c.toml"), "--out", str(tmp_path / "out"), *map(str, a)])


S6R = ROOT / "results/phase4/inputs/s6r.json"


def test_two_bundles_with_one_policy_id_stay_apart(tmp_path, monkeypatch):
    ran = []
    monkeypatch.setattr(cli, "run_match", lambda cfg, b, opp, *a, **k: (ran.append((b.name, opp.name)), match.run_match(cfg, b, opp, *a, **k))[1])
    args = ("match", "--bundle", CHAMPION, "--versus", S6R, "--seeds", 1, "--regimes", "balanced")
    assert run_cli(tmp_path, *args) == 0
    assert ran == [("bundle_s5_hybrid_9375a084", "opp_bundle_s5_hybrid_0fd6156a")]
    first, = (tmp_path / "out").iterdir()
    m = json.loads((first / "manifest.json").read_text())
    assert {v["bundle_sha256"][:8] for v in m["setup"]["bots"].values()} == {"9375a084", "0fd6156a"} and first.name.endswith(m["run_id"][:12])
    assert len((first / "head_to_head.csv").read_text().splitlines()) == 3 and "bundle_s5_hybrid_9375a084" in (first / "head_to_head.csv").read_text()
    assert run_cli(tmp_path, *args) == 2 and len(ran) == 1                        # refused before any simulation
    monkeypatch.setattr(cli, "code_hash", lambda: "other")
    monkeypatch.setattr(cli, "_manifest", lambda *a, **k: {})
    assert run_cli(tmp_path, *args) == 0                                         # other code
    assert run_cli(tmp_path, "match", "--bundle", S6R, "--versus", CHAMPION, "--seeds", 1, "--regimes", "balanced") == 0      # other weights
    assert run_cli(tmp_path, *args[:-1], "thin") == 0
    assert run_cli(tmp_path, *args, config="[sim]\nepisode_s = 13.0\n") == 0
    assert run_cli(tmp_path, *args, config="[sim]\nepisode_s = 12.0\n[latency]\nbook_ms = 7.0\n") == 0
    assert len(list((tmp_path / "out").iterdir())) == 6


@pytest.mark.parametrize("a, why", [
    (("--bundle", CHAMPION, "--seeds", 0), "between"), (("--bundle", CHAMPION, "--seeds", -1), "between"), (("--bundle", CHAMPION, "--seeds", 99), "between"),
    (("--bundle", CHAMPION, "--regimes", ""), "unknown"), (("--bundle", CHAMPION, "--regimes", "balanced, balanced"), "duplicates"),
    (("--bundle", CHAMPION, "--regimes", "balanced,nope"), "nope"), (("--bundle", CHAMPION, "--bundle", CHAMPION), "twice"),
    (("--bundle", CHAMPION, "--versus", CHAMPION), "itself"), (("--untuned", "s4"), "--bundle"), (("--untuned", "s5_hybrid"), "--bundle"),
    (("--untuned", "s99"), "unknown policy"), ((), "no bot"), (("--bundle", "none.json"), "not found")])
def test_bad_match_requests_fail_fast_with_one_line(tmp_path, capsys, monkeypatch, a, why):
    monkeypatch.setattr(match, "run_episode", lambda *a, **k: pytest.fail("simulated"))
    assert run_cli(tmp_path, "match", *a) == 2
    err = capsys.readouterr().err
    assert why in err and len(err.splitlines()) == 1 and not (tmp_path / "out").exists()


def test_an_invalid_match_is_a_failing_exit_code(tmp_path, monkeypatch, capsys):
    real = match.run_episode

    def lose(*a, **k):
        r = real(*a, **k)
        r.bots[0].scorable, r.bots[0].pnl, r.bots[0].pnl_sub = False, math.nan, 0
        return r
    monkeypatch.setattr(match, "run_episode", lose)
    assert run_cli(tmp_path, "match", "--untuned", "s2", "--seeds", 1, "--regimes", "balanced") == 1
    assert "INVALID" in capsys.readouterr().err
    out, = (tmp_path / "out").iterdir()
    s = json.loads((out / "summary.json").read_text(), parse_constant=lambda c: pytest.fail(c))
    assert all(x["matches"] == 0 and x["mean_diff"] is None for x in s)


def test_other_commands_report_bad_input_without_a_traceback(tmp_path, capsys):
    assert run_cli(tmp_path, "bench", "--policy", "s4") == 2                      # used to measure S3 under the name S4
    assert run_cli(tmp_path, "demo") == 2 and "[demo]" in capsys.readouterr().err
    assert run_cli(tmp_path, "demo", config="[agent]\nsize = 0\n") == 2 and run_cli(tmp_path, "demo", config="not toml") == 2
    assert cli.main(["--config", str(tmp_path / "none.toml"), "demo"]) == 2


@pytest.mark.parametrize("section, key, v", [
    (None, "workers", 0), ("train", "episodes", 0), ("train", "replicas", 1.5), ("train", "gamma", 1.1), ("train", "lam_message", -1.0),
    ("train", "opponent", 2.0), ("select", "margins", []), ("select", "c", [-1.0]), ("gate", "activity", 1.5), ("gate", "p99_us", 0.0),
    ("inference", "level_a", 1.0), ("inference", "effect", 0.0), ("inference", "max_seeds", 50)])
def test_meaningless_study_values_are_refused(section, key, v):
    cfg = load_config(ROOT / "configs/research-phase4.toml")
    raw = copy.deepcopy(cfg.extra["phase4"])
    (raw[section] if section else raw)[key] = v
    with pytest.raises(ValueError, match=key):
        load(dataclasses.replace(cfg, extra={**cfg.extra, "phase4": raw}))


# ------------------------------------------------------------------ C11 / C12: spent seeds are numbers, and one writer at a time
def study(tmp_path, **seeds):
    p = load(load_config(ROOT / "configs/research-phase4.toml"))
    return dataclasses.replace(p, raw={**p.raw, "seeds": {**{k: [900_000 + 10 * i, 900_005 + 10 * i] for i, k in enumerate(p.raw["seeds"])}, **seeds}},
                               results=tmp_path)


def opened(p, split, kind="validation", stamp="A", n=1):
    _register(p, split, kind, stamp, [Task("t", "balanced", s, ("a",)) for s in range(n)], "sha")


def lines(p):
    return [json.loads(x) for x in p.registry.read_text().splitlines()]


def test_seeds_are_spent_by_number_not_by_name(tmp_path):
    p = study(tmp_path)
    opened(p, "validate")
    opened(p, "validate")                                                        # an interrupted run of the same study resumes
    assert len(lines(p)) == 1
    lo, hi = p.raw["seeds"]["validate"]
    for split, r in (("validate", [lo, hi]), ("validate", [hi, hi + 900]), ("validate_b", [lo, hi]), ("select", [lo - 3, lo]), ("match", [lo + 1, lo + 1])):
        q = study(tmp_path, **{split: r})
        with pytest.raises(StageError, match="spent"):
            opened(q, split, "locked" if split == "match" else "validation", stamp="B")
    opened(study(tmp_path, validate=[950_000, 950_009]), "validate", stamp="B")  # a new study, the same purpose, fresh seeds
    assert [e["range"][0] for e in lines(p)] == [lo, 950_000]


def test_one_stamp_cannot_change_its_range_or_its_tasks(tmp_path):
    p = study(tmp_path)
    opened(p, "validate")
    for q, n in ((p, 2), (study(tmp_path, validate=[950_000, 950_009]), 1)):
        with pytest.raises(StageError, match="spent"):
            opened(q, "validate", n=n)


def test_a_lock_reserves_the_locked_ranges_it_did_not_open(tmp_path):
    p = study(tmp_path)
    opened(p, "flow", "locked")
    lo = p.raw["seeds"]["locked"][0]
    for q, split in ((p, "match"), (study(tmp_path, train=[lo, lo]), "train")):
        with pytest.raises(StageError, match="spent"):
            _unspent(q, (split,), "B")
    _unspent(p, ("locked", "match"), "A")                                        # the lock itself may go on


def test_the_published_registry_protects_the_seeds_that_were_never_opened(tmp_path):
    (tmp_path / "spent_seeds.jsonl").write_bytes((ROOT / "results/phase4/spent_seeds.jsonl").read_bytes())
    assert any(e["stamp"] == PUBLISHED_LOCK for e in lines(study(tmp_path)))
    for r in ([460_100, 460_100], [465_200, 465_300], [440_080, 440_090], [480_001, 480_001]):
        with pytest.raises(StageError, match="spent"):
            _unspent(study(tmp_path, train=r), ("train",))
    _unspent(study(tmp_path), study(tmp_path).raw["seeds"])                      # a study on fresh ranges may start


def test_a_damaged_registry_keeps_everything_closed(tmp_path):
    p = study(tmp_path)
    opened(p, "validate")
    with open(p.registry, "a") as f:
        f.write('{"split": "fl')
    with pytest.raises(StageError, match="damaged"):
        opened(p, "flow", "locked")


def race(n, f):
    got, gate = [], threading.Barrier(n)

    def go(i):
        gate.wait()
        try:
            f(i)
            got.append(i)
        except StageError:
            pass
    ts = [threading.Thread(target=go, args=(i,)) for i in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return got


def test_of_concurrent_openings_and_publications_exactly_one_succeeds(tmp_path):
    for k in range(10):
        p = study(tmp_path / str(k))
        assert len(race(8, lambda i: opened(p, "validate", stamp=str(i)))) == 1 and len(lines(p)) == 1
        f = tmp_path / str(k) / "r.json"
        win, = race(8, lambda i: write(f, {"i": i, "pad": "x" * 20_000}))
        assert json.loads(f.read_text())["i"] == win
        assert sorted(x.name for x in f.parent.iterdir()) == ["r.json", "spent_seeds.jsonl"]      # no temporary files left


def test_a_run_directory_has_one_writer(tmp_path, capsys):
    cfg = load_config(ROOT / "configs/research-phase4.toml")
    with exclusive(tmp_path / ".writer", wait=False):
        assert run_stage(cfg, "pilot", tmp_path, lambda: "c", {"git_sha": "x", "git_dirty": False}, {}) == 2
    assert "another process" in capsys.readouterr().err


# ------------------------------------------------------------------ C13: a banned action is not played
def unique_menu(incumbent=6, banned=(), aliases=None):
    rep = list(range(12))
    for i, r in (aliases or {}).items():
        rep[i] = r
    return Menu([(i, 100 + i) for i in range(12)], rep, [r == i for i, r in enumerate(rep)], {}, incumbent)


X = (0.0,) * DIM


def flat(q):
    return ((tuple((0.0,) * DIM for _ in q), tuple(float(v) for v in q)),)


def choose(mode, menu, x=X, **kw):
    s = Selector(spec(mode, **({**NORM} if mode == "network" else {}), **kw))
    a = s.choose(x, menu, random.Random(1))
    assert s.mask(menu)[a]
    return a


def test_a_banned_incumbent_is_replaced_by_the_best_legal_action():
    q = [0.0, 0.2, 0.1] + [0.0] * 9
    wide = {"margin": 1e9, "c": 0.0}
    assert choose("network", unique_menu(), nets=(flat(q),), gate=wide) == 6
    assert choose("network", unique_menu(), nets=(flat(q),), gate=wide, banned=(6,)) == 1                  # was 6
    assert choose("network", unique_menu(1, aliases={6: 1}), nets=(flat(q),), gate=wide, banned=(1,)) == 6    # same quote, another id
    assert choose("network", unique_menu(), nets=(flat(q),), gate=wide, banned=tuple(range(1, 12))) == 0


def test_static_and_heuristic_modes_obey_bans():
    assert choose("static", unique_menu(), action=1) == 1 and choose("static", unique_menu(), action=1, banned=(1,)) == 0
    assert choose("static", unique_menu(aliases={6: 1}), action=1, banned=(1,)) == 6
    p = {"q_hi": 0.5, "vol_ratio_hi": 9.0, "base": 1, "wide": 2, "only_bid": 9, "only_ask": 10}
    assert choose("heuristic", unique_menu(), params=p) == 1 and choose("heuristic", unique_menu(), params=p, banned=(1,)) == 0


@pytest.mark.parametrize("kind", ["hybrid", "direct"])
def test_every_mode_plays_only_offered_actions(kind):
    r, k = random.Random(7), {"hybrid": 12, "direct": 25}[kind]
    cat = Catalog(kind, CHILDREN, FM)
    for n in range(200):
        bid = 1000 + r.randrange(3)
        v = view(bid=bid, ask=bid + r.randint(1, 4), live=(r.choice([None, bid, bid - 1]), None), n_b=r.randint(0, 2), n_a=r.randint(0, 2), q=r.randint(-9, 9))
        m, ban = cat.menu(v), tuple(r.sample(range(1, k), r.randrange(k)))
        for kw in (dict(mode="network", nets=(net(k, n), net(k, n + 1)), gate={"margin": 0.1, "c": 1.0}, **NORM), dict(mode="network", nets=(net(k, n),), **NORM),
                   dict(mode="static", action=r.randrange(k)), dict(mode="random")):
            s = Selector(spec(kind=kind, banned=ban, **kw))
            assert s.mask(m)[s.choose(X, m, r)]


# ------------------------------------------------------------------ C14: numerical failures withdraw
@pytest.mark.parametrize("i", [0, 20, DIM - 1])
@pytest.mark.parametrize("v", [math.nan, math.inf, -math.inf])
def test_a_non_finite_feature_is_never_clipped_into_a_number(i, v):
    s = Selector(spec("network", nets=(net(),), **NORM))
    with pytest.raises(FloatingPointError):
        s.q_values((*X[:i], v, *X[i + 1:]))
    for x in (X[:-1], (*X, 0.0)):
        with pytest.raises(ValueError):                                          # a wrong length is a bug, not a market state
            s.q_values(x)


def test_overflow_inside_the_network_is_an_error_even_if_the_output_is_finite():
    big = (((1e308,) * 2,) * 1, (0.0,))
    with pytest.raises((FloatingPointError, OverflowError)):
        forward((big, (((0.0,),), (1.0,))), (5.0, 5.0))
    nan = (((1e308, -1e308),), (0.0,))                                           # inf - inf in a hidden unit: the ReLU would return 0
    with pytest.raises((FloatingPointError, OverflowError)):
        forward((nan, (((1.0,),), (1.0,))), (1e10, 1e10))


def test_ensemble_arithmetic_that_overflows_withdraws():
    a, b = [0.0] * 12, [0.0] * 12
    a[1], b[1] = 1e200, -1e200                                                   # finite values whose squared spread is not
    s = bot(spec("network", nets=(flat(a), flat(b)), gate={"margin": 0.0, "c": 1.0}, **NORM))
    r = run_episode(CFG, "balanced", SEED, [s]).bots[0]
    assert r.policy_stats["nonfinite_withdraw"] > 0 and r.fills == 0 and not safety.failed({**safety.problems(r, r.conserved), "nonfinite": 0})


def test_a_failing_observation_withdraws_live_quotes_and_the_session_stays_clean(monkeypatch):
    """Healthy for 10 s, then every observation is broken: quotes are cancelled, nothing new is sent, the books still agree."""
    real = ObservationBuilder.build
    monkeypatch.setattr(ObservationBuilder, "build", lambda self, v, m: real(self, dataclasses.replace(v, alpha=math.nan) if v.now > 10_000_000 else v, m))
    s = bot(spec("network", nets=(net(seed=5),), gate={"margin": 1e9, "c": 0.0}, **NORM))
    tap = {}
    r = run_episode(CFG, "balanced", SEED, [s], tap=tap).bots[0]
    sent = [t for t, acts in tap["x"]["decisions"] for a in acts if type(a).__name__ == "SubmitOrder"]
    assert sent and max(sent) <= 10_000_000 and r.cancels_sent > 0 and r.live_at_cutoff == 0
    assert r.policy_stats["nonfinite_withdraw"] > 100 and r.clean_shutdown and not r.hard_violations
    assert safety.failed(safety.problems(r, r.conserved)).keys() == {"nonfinite"}         # visible, and fails the demo


def test_programming_errors_are_not_swallowed(monkeypatch):
    p = CatalogPolicy(spec("network", nets=(net(),), **NORM))
    monkeypatch.setattr(p.obs, "build", lambda *a: X[:-1])
    with pytest.raises(ValueError):
        p.quote(view())


# ------------------------------------------------------------------ C15 / C16: conventions that are documented, pinned here
def test_the_grouped_reward_is_a_plain_sum_with_a_discounted_bootstrap():
    """Rewards 1, 2, 3 on three clocks of which the first two were not eligible: the transition carries 6, not the
    fixed-clock value 1 + 1.8 + 2.43 = 5.23. The convention is stated in docs/PHASE_3_MATH.md and shared by every learner."""
    from aegismm.rl.rewards import RewardAccumulator, RewardCfg

    def rewards(times):
        ex = SimpleNamespace(inst=CFG.instrument, fills_by_owner={1: []}, ledger=SimpleNamespace(cash={1: 0}, inv={1: 1}),
                             mid_at=lambda t: [0.0, 1.0, 3.0, 6.0][t])
        acc = RewardAccumulator(RewardCfg(0.0, 0.0), ex, 1, 10, {})
        return [acc.advance(t)[1] for t in times]
    assert rewards([1, 2, 3]) == [1.0, 2.0, 3.0] and rewards([3]) == [6.0]
    assert sum(0.9 ** j * r for j, r in enumerate(rewards([1, 2, 3]))) == pytest.approx(5.23)
    assert "5.23" in (ROOT / "docs/PHASE_3_MATH.md").read_text()


def test_slow_averages_survive_a_feed_gap_and_differences_do_not():
    b, cat = ObservationBuilder(CHILDREN["s2_fee"]), Catalog("hybrid", CHILDREN, FM)
    at = lambda t, **kw: (lambda v: b.build(v, cat.menu(v)))(view(now=t, **kw))
    i = {n: FIELDS.index(n) for n in ("fill_rate", "signed_fills", "move_1s_ok", "bid_touch_moved")}
    for k in range(6):
        x = at(1_000_000 + 250_000 * k, q=k, fills=k)
    assert x[i["fill_rate"]] > 0 and x[i["move_1s_ok"]] == 1.0
    y = at(60_000_000, q=-3, fills=40, epoch=1, bid=1010, ask=1013)              # long gap, corrected inventory
    assert y[i["fill_rate"]] == x[i["fill_rate"]] and y[i["signed_fills"]] == x[i["signed_fills"]]      # no jump from the correction
    assert y[i["move_1s_ok"]] == y[i["bid_touch_moved"]] == 0.0 and y[0] == -0.3
    z = at(60_250_000, q=-3, fills=40, epoch=1, bid=1010, ask=1013)
    assert 0 < z[i["fill_rate"]] < y[i["fill_rate"]]


def test_actions_with_one_representative_have_one_consequence(monkeypatch):
    """Alias pairs of reached states, each finished by its own copy of the engine: equal cancels and submissions,
    including the reduce-only rule and an exhausted message budget."""
    from aegismm.agent.engine import AgentEngine
    finish, checked = AgentEngine.finish, 0

    def both(eng, p, quote):
        nonlocal checked
        c = getattr(eng.policy, "seen", None)
        if p.view is not None and c is not None and (checked < 400 or p.remaining_s < 10):
            for a, r in enumerate(c.menu.rep):
                if r >= 0 and a != r:
                    got = []
                    for i in (a, r):
                        e, q = copy.deepcopy((eng, p), {id(eng.policy): eng.policy, id(p.view): p.view})
                        finish(e, q, eng.policy.catalog.quote(c.view, c.menu, i))
                        got.append([repr(x) for x in q.acts])
                    assert got[0] == got[1], (HYBRID_IDS[a], HYBRID_IDS[r])
                    checked += 1
        return finish(eng, p, quote)

    class Seen(CatalogPolicy):
        def observe(self, v):
            self.seen = super().observe(v)
            return self.seen
    monkeypatch.setattr(AgentEngine, "finish", both)
    b = bot(spec("random"))
    for cfg in (b.cfg, dataclasses.replace(b.cfg, Q=2, msgs_per_s=3.0, msg_burst=4.0)):
        checked = 0
        run_episode(CFG, "thin", SEED, [dataclasses.replace(b, cfg=cfg, factory=lambda: Seen(b.rl))])
        assert checked > 200


def test_make_policy_checks_are_reached_for_every_policy():
    for n in ("idle", "s0", "s1", "s2", "s3", "s3_guarded", "probe"):
        make_policy(n).check(CFG.agent)                                          # no objection by default
