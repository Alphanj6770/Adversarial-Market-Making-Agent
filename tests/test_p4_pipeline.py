"""Phase 4 workflow: strict configuration, seed ledger, lock, registry, resumable shards, exact publication."""
import copy
import dataclasses
import json

import pytest

from aegismm.config import load_config
from aegismm.evaluation import p4_report, phase4
from aegismm.evaluation.p4_config import HISTORICAL, LOCKED, StageError, check_seeds, load, origin, spec_digest, write
from aegismm.evaluation.p4_run import Task, play, run_tasks, task_hash
from aegismm.evaluation.phase4 import CAND, load_rows, plan_tasks, save_rows, solo, stage_evaluate, stage_lock, verify_lock
from rl_helpers import CFG, ROOT, child_bot

P = load(load_config(ROOT / "configs/research-phase4.toml"))
CTX = {"code": "c0de", "rehash": lambda: "c0de", "git": {"git_sha": "HEAD", "git_dirty": False}, "manifest": {}, "arms": None}


# ---------------------------------------------------------------- configuration
def test_common_settings_equal_phase3_exactly():
    a, b = load_config(ROOT / "configs/research-phase3.toml"), P.cfg
    assert all(getattr(a, k) == getattr(b, k) for k in ("instrument", "latency", "agent", "sim")) and a.extra["research"] == b.extra["research"]


def test_seed_ledger_covers_every_earlier_phase():
    for f in ("research-phase2.toml", "research-phase3.toml", "demo.toml", "tournament-mock.toml"):
        c = load_config(ROOT / "configs" / f)
        used = [s for k in ("train", "val", "test") for s in getattr(c.seeds, k)] if f != "research-phase3.toml" else []
        used += [s for r in c.extra.get("phase3", {}).get("seeds", {}).values() for s in r]
        assert all(any(lo <= s <= hi for lo, hi in HISTORICAL) for s in used), f


@pytest.mark.parametrize("change", [
    lambda s: s.update(match=[13050, 13060]), lambda s: s.update(flow=s["match"]), lambda s: s.update(flow=[5, 4]),
    lambda s: s.update(flow=[470001.0, 470040]), lambda s: s.pop("flow"), lambda s: s.update(extra=[1, 2])])
def test_bad_seed_ledgers_are_refused(change):
    s = copy.deepcopy(P.raw["seeds"])
    check_seeds(s)
    change(s)
    with pytest.raises(ValueError):
        check_seeds(s)


@pytest.mark.parametrize("change", [
    lambda r: r.update(schema="p4.v2"), lambda r: r["gate"].update(min_gain=float("nan")), lambda r: r["gate"].pop("activity"),
    lambda r: r["inference"].update(bootstrap_seed=1), lambda r: r["sha256"].update(s5h="0" * 64), lambda r: r.update(surprise=1),
    lambda r: r["train"].update(gama=1)])
def test_schema_is_strict(change):
    raw = copy.deepcopy(P.raw)
    change(raw)
    with pytest.raises(ValueError):
        load(dataclasses.replace(P.cfg, extra={**P.cfg.extra, "phase4": raw}))


# ---------------------------------------------------------------- episode runner
def small_tasks():
    return [Task("t", g, s, (n,)) for g in ("balanced", "thin") for s in (410001, 410002) for n in ("a", "b")]


SPECS = {"a": child_bot("s2_fee", "a"), "b": child_bot("s4_joint", "b")}


def test_rows_do_not_depend_on_workers_and_resume_is_exact(tmp_path):
    ts = small_tasks()
    one, _ = run_tasks(CFG, SPECS, ts, 1)
    two, pr = run_tasks(CFG, SPECS, ts, 2, tmp_path / "s", "lock", chunk=3)
    assert one == two and pr.resumed == 0
    (tmp_path / "s" / "00001.json.gz").unlink()                                # an interrupted run
    (tmp_path / "s" / "00002.tmp").write_bytes(b"partial")                      # and a half-written chunk
    three, pr = run_tasks(CFG, SPECS, ts, 2, tmp_path / "s", "lock", chunk=3)
    assert three == one and (pr.resumed, pr.chunks) == (2, 3)
    with pytest.raises(StageError):
        run_tasks(CFG, SPECS, ts, 1, tmp_path / "s", "another lock", chunk=3)
    with pytest.raises(StageError):
        run_tasks(CFG, SPECS, ts[::-1], 1, tmp_path / "s", "lock", chunk=3)


# ---------------------------------------------------------------- what a result was made from
def test_digest_follows_every_part_of_a_policy_but_not_its_name():
    from functools import partial
    from aegismm.agent.research import S4Variant, Variant
    from aegismm.quant.queueing import HazardModel
    a, s5 = SPECS["b"], P.bots["s5h"]
    same = spec_digest(a)
    assert spec_digest(dataclasses.replace(a, name="other")) == same == spec_digest(copy.deepcopy(a))
    cell = next(iter(a.fill_model.n))
    unseen = (*cell[:-1], 987_654)
    a.fill_model.p(unseen)                                                     # reading a model does not change it
    a.fill_model.n[unseen] += 0
    assert spec_digest(a) == same
    del a.fill_model.n[unseen]
    nets = s5.rl.nets
    layer = nets[0][0]
    bumped = ((((*layer[0][:-1], tuple(v + 1e-9 for v in layer[0][-1])), layer[1]), *nets[0][1:]), *nets[1:])
    hz = lambda b: Variant(prob="hazard", hazard=HazardModel(("x",), (0.0,), (1.0,), (0.0, b)))
    seen = {same, spec_digest(dataclasses.replace(a, cfg=dataclasses.replace(a.cfg, gamma=a.cfg.gamma + 1e-9))), spec_digest(s5),
            spec_digest(dataclasses.replace(s5, rl=dataclasses.replace(s5.rl, nets=bumped))),
            spec_digest(dataclasses.replace(s5, rl=dataclasses.replace(s5.rl, banned=(1,)))),
            *(spec_digest(dataclasses.replace(a, factory=partial(S4Variant, a.cfg, a.fill_model, v))) for v in (Variant(), hz(0.1), hz(0.2)))}
    assert len(seen) == 8
    with pytest.raises(TypeError):
        spec_digest(dataclasses.replace(a, fill_model=object()))               # unknown content is an error, not a silent match


def test_stage_results_are_not_reused_after_a_change_of_code_policy_or_configuration(tmp_path):
    p, ts, ctx = dataclasses.replace(P, cfg=CFG, raw={**P.raw, "workers": 1}), small_tasks()[:2], dict(CTX)
    rows, o = play(p, ctx, SPECS, ts, tmp_path / "s")
    assert play(p, ctx, SPECS, ts, tmp_path / "s") == (rows, o) and set(o["bots"]) == {"a", "b"}
    other = {**SPECS, "a": dataclasses.replace(SPECS["a"], cfg=dataclasses.replace(SPECS["a"].cfg, h0=2.0))}
    for q, c, bots in ((p, {**ctx, "code": "new", "rehash": lambda: "new"}, SPECS), (p, ctx, other),
                       (dataclasses.replace(p, cfg=dataclasses.replace(CFG, agent=dataclasses.replace(CFG.agent, h0=2.0))), ctx, SPECS)):
        with pytest.raises(StageError, match="other code"):
            play(q, c, bots, ts, tmp_path / "s")


def test_an_edit_during_a_run_discards_the_running_chunk(tmp_path):
    p, ts = dataclasses.replace(P, cfg=CFG, raw={**P.raw, "workers": 1}), small_tasks()[:3]
    seen = iter(["c0de", "c0de", "edited"])
    with pytest.raises(StageError, match="changed during the run"):
        play(p, {**CTX, "rehash": lambda: next(seen)}, SPECS, ts, tmp_path / "s", chunk=1)
    assert [f.name for f in sorted((tmp_path / "s").iterdir())] == ["00000.json.gz"]
    assert len(play(p, CTX, SPECS, ts, tmp_path / "s", chunk=1)[0]) == 3


def test_an_interrupted_write_leaves_no_result(tmp_path, monkeypatch):
    f = tmp_path / "r.json"

    def crash(*a):
        raise OSError("power cut")
    with monkeypatch.context() as m:
        m.setattr("os.link", crash)
        with pytest.raises(OSError):
            write(f, {"a": 1})
    assert not f.exists()
    write(f, {"a": 2})                                                         # the half-written file does not block the retry
    assert json.loads(f.read_text()) == {"a": 2}


def test_duplicate_or_unknown_cells_are_refused():
    ts = small_tasks()
    with pytest.raises(ValueError):
        run_tasks(CFG, SPECS, [ts[0], ts[0]], 1)
    with pytest.raises(ValueError):
        run_tasks(CFG, SPECS, [dataclasses.replace(ts[0], bots=("zzz",))], 1)


def test_csv_round_trip_is_exact_and_never_overwrites(tmp_path):
    rows, _ = run_tasks(CFG, SPECS, small_tasks()[:2], 1)
    rows[0]["pub_edge"], rows[0]["digest"] = 0.1 + 0.2, "0012345678901234"
    save_rows(tmp_path / "r.csv.gz", rows)
    assert load_rows(tmp_path / "r.csv.gz") == rows
    with pytest.raises(StageError):
        save_rows(tmp_path / "r.csv.gz", rows)


# ---------------------------------------------------------------- lock
@pytest.fixture
def study(tmp_path):
    """A study whose validations are declared by hand, on debug seeds only."""
    lo = P.raw["seeds"]["debug"][0]
    raw = {**P.raw, "seeds": {k: [lo + i, lo + i] for i, k in enumerate(P.raw["seeds"])}}      # one seed each, all different
    p = dataclasses.replace(P, cfg=CFG, raw=raw, results=tmp_path / "results", match_regimes=("balanced",))
    out = tmp_path / "run"
    (out / "bundles").mkdir(parents=True)
    (out / "bundles" / "stand_in.json").write_text((ROOT / P.raw["bundles"]["s7"]).read_text())
    write(out / "select.json", {"champion": "stand_in", "made_by": origin(CFG, "c0de", p.bots)})
    made = {"made_by": origin(CFG, "c0de", phase4.all_bots(p, out))}
    for n in ("estimators", "economic"):
        write(out / f"{n}.json", made)
    write(out / "pilot.json", {"N": 1, "N_allowed": True, **made})

    def validations(a, b):
        for k, v in (("a", a), ("b", b)):
            write(out / f"validate_{k}.json", {"gate": {"pass": v}, **made})
    return p, out, validations


def test_failed_validation_keeps_the_primary_closed(study):
    p, out, val = study
    val(False, False)
    stage_lock(p, out, CTX)
    lk = json.loads((out / "lock.json").read_text())
    assert lk["opens"] == ["flow", "match"] and lk["stays_closed"] == ["locked", "locked_b"]
    assert "locked" not in plan_tasks(p, out, lk["N"], "locked" in lk["opens"], False)


def test_lock_needs_a_clean_commit_and_happens_once(study):
    p, out, val = study
    val(True, False)
    with pytest.raises(StageError):
        stage_lock(p, out, {**CTX, "git": {"git_sha": "HEAD", "git_dirty": True}})
    assert not (out / "lock.json").exists()
    stage_lock(p, out, CTX)
    src = (out / "locked_source.tar.gz").read_bytes()
    with pytest.raises(StageError, match="already locked"):
        stage_lock(p, out, CTX)
    assert (out / "locked_source.tar.gz").read_bytes() == src


@pytest.mark.parametrize("stage", phase4.BEFORE_LOCK)
@pytest.mark.parametrize("change", ["code_hash", "config_hash", "s5h"])
def test_the_lock_refuses_results_of_other_code_configuration_or_policies(study, stage, change):
    p, out, val = study
    val(True, True)
    d = json.loads((out / f"{stage}.json").read_text())
    (d["made_by"]["bots"] if change == "s5h" else d["made_by"])[change] = "0" * 64
    (out / f"{stage}.json").write_text(json.dumps(d))
    with pytest.raises(StageError, match=stage):
        stage_lock(p, out, CTX)
    assert not (out / "lock.json").exists()


def test_the_lock_refuses_a_challenger_that_was_swapped_after_validation(study):
    p, out, val = study
    val(True, True)
    (out / "bundles" / "stand_in.json").write_text((ROOT / P.raw["bundles"]["s6r"]).read_text())
    with pytest.raises(StageError, match="p4"):
        stage_lock(p, out, CTX)


def test_any_change_after_the_lock_closes_the_splits(study):
    p, out, val = study
    val(True, True)
    stage_lock(p, out, CTX)
    assert verify_lock(p, out, CTX)["opens"] == sorted(LOCKED)
    for bad in ({**CTX, "code": "other"}, {**CTX, "git": {"git_sha": "HEAD", "git_dirty": True}}):
        with pytest.raises(StageError):
            verify_lock(p, out, bad)
    with pytest.raises(StageError):
        verify_lock(dataclasses.replace(p, raw={**p.raw, "sha256": {**p.raw["sha256"], "s6r": "0" * 64}}), out, CTX)
    with pytest.raises(StageError):
        verify_lock(dataclasses.replace(p, match_regimes=("thin",)), out, CTX)
    (out / "bundles" / "stand_in.json").write_text((ROOT / P.raw["bundles"]["s6r"]).read_text())
    with pytest.raises(StageError):
        verify_lock(p, out, CTX)


@pytest.mark.parametrize("edit", [lambda k: k["opens"].append("locked"), lambda k: k["tasks"].pop("flow"), lambda k: k["tasks"].update(locked=k["tasks"]["flow"])])
def test_a_lock_that_names_other_splits_is_refused(study, edit):
    p, out, val = study
    val(False, False)
    stage_lock(p, out, CTX)
    lk = json.loads((out / "lock.json").read_text())
    edit(lk)
    (out / "lock.json").write_text(json.dumps(lk))
    with pytest.raises(StageError, match="other splits"):
        verify_lock(p, out, CTX)


def test_selection_refuses_networks_trained_with_another_normalizer(study):
    from aegismm.evaluation.p4_select import stage_select
    from aegismm.rl import p4_train as tr
    p, out, _ = study
    (out / "select.json").unlink()
    p = dataclasses.replace(p, raw={**p.raw, "train": {**p.raw["train"], "replicas": 1, "pilot_replicas": 1}})
    write(out / "normalizer.json", {"mean": [0.0], "scale": [1.0]})
    fake_training(p, out, tr.ARMS)
    f = out / "train" / "c0_s6r" / "0.json"
    f.write_text(json.dumps({**json.loads(f.read_text()), "normalizer_sha256": "0" * 64}))
    with pytest.raises(StageError, match="another normalizer"):
        stage_select(p, out, CTX)


def test_opening_is_registered_and_a_second_lock_is_refused(study, monkeypatch):
    p, out, val = study
    val(True, False)
    stage_lock(p, out, CTX)
    ran = []
    monkeypatch.setattr(phase4, "run_tasks", lambda cfg, bots, tasks, *a, **k: (ran.append(tasks[0].panel), ([{"panel": "x"}], phase4_progress()))[1])
    stage_evaluate(p, out, CTX)
    reg = [json.loads(x) for x in p.registry.read_text().splitlines()]
    assert ran == ["locked_rand", "flow"] and [e["split"] for e in reg] == ["locked", "flow"]
    stage_evaluate(p, out, CTX)                                                 # finished panels are not run again
    assert ran == ["locked_rand", "flow"] and len(p.registry.read_text().splitlines()) == 2
    old = (out / "lock.json").read_text()
    (out / "lock.json").write_text(old.replace('"N": 1', '"N":  1'))            # another lock over the same study
    with pytest.raises(StageError, match="spent"):
        phase4.stage_match(p, out, CTX)                                        # even a panel that nobody opened stays closed to it
    assert ran == ["locked_rand", "flow"]
    (out / "lock.json").unlink()
    with pytest.raises(StageError, match="spent"):
        stage_lock(p, out, CTX)                                                # deleting the lock does not reopen the seeds


def test_locked_panels_stop_when_the_source_changes_while_they_run(study):
    p, out, val = study
    val(False, False)
    stage_lock(p, out, CTX)
    with pytest.raises(StageError, match="changed during the run"):
        stage_evaluate(p, out, {**CTX, "rehash": lambda: "edited"})
    assert not p.registry.exists()                                             # refused before the split was opened


def test_a_validation_split_belongs_to_one_code_and_policy(study, monkeypatch):
    p, out, _ = study
    seen = []
    monkeypatch.setattr(phase4, "play", lambda p, ctx, bots, tasks, d, **k: (seen.append(d.name), (_ for _ in ()).throw(KeyboardInterrupt()))[1])
    go = lambda ctx: phase4._validate(p, out, ctx, "validate_a", "validate", "s6r", ("s5h", "s6r"), 0.95)
    with pytest.raises(StageError, match="clean commit"):
        phase4.stage_validate(p, out, {**CTX, "git": {"git_sha": "HEAD", "git_dirty": True}})
    for _ in range(2):                                                         # an interrupted run may continue
        with pytest.raises(KeyboardInterrupt):
            go(CTX)
    reg = [json.loads(x) for x in p.registry.read_text().splitlines()]
    assert len(reg) == 1 and (reg[0]["split"], reg[0]["kind"]) == ("validate", "validation") and len(seen) == 2
    with pytest.raises(StageError, match="spent"):
        go({**CTX, "code": "patched"})
    with pytest.raises(StageError, match="spent"):
        go2 = dataclasses.replace(p, bots={**p.bots, "s6r": p.bots["s5h"]})
        phase4._validate(go2, out, CTX, "validate_a", "validate", "s6r", ("s5h", "s6r"), 0.95)
    assert len(seen) == 2


# ---------------------------------------------------------------- selection and the follow-up arm
def fake_training(p, out, arms, code="t1"):
    from aegismm.config import config_hash, to_jsonable
    from aegismm.rl import p4_train as tr
    from aegismm.agent.catalog import ACTION_IDS
    from aegismm.agent.observation import fields
    k = len(ACTION_IDS["hybrid"])
    for name, a in arms.items():
        n = len(fields(a.obs_version)) * a.history
        net = [[[[0.0] * n] * k, [0.0] * k]]
        for r in range(tr.replicas(p, name)):
            write(out / "train" / name / f"{r}.json", {"arm": name, "replica": r, "seed": r, "episodes": 1, "code_hash": code, "config_hash": config_hash(p.cfg),
                                                       "setting": to_jsonable(dataclasses.asdict(a)), "nets": {x: net for x in ("0.8", "1.0", "1.0:cvar")}})


@pytest.mark.parametrize("gain, combined", [({"c3_compete": 5.0}, False), ({"c3_compete": 5.0, "c5_history": 2.0, "c6_potential": 1.9}, True)])
def test_follow_up_arm_combines_exactly_the_components_that_helped(study, monkeypatch, gain, combined):
    from aegismm.evaluation import p4_select as se
    from aegismm.rl import p4_train as tr
    p, out, _ = study
    (out / "select.json").unlink()
    raw = {**p.raw, "train": {**p.raw["train"], "replicas": 2, "pilot_replicas": 1}}
    p = dataclasses.replace(p, raw=raw)
    d = len(__import__("aegismm.agent.observation", fromlist=["fields"]).fields(2))
    write(out / "normalizer.json", {"mean": [0.0] * d, "scale": [1.0] * d})
    fake_training(p, out, tr.ARMS)
    asked = []
    monkeypatch.setattr(se, "play", lambda p, ctx, specs, tasks, d, chunk: (asked.append(list(specs)), ([], origin(p.cfg, ctx["code"], specs)))[1])
    val = {"f1_combined": 9.0, "c2_child": 0.0, "c0_s6r": -5.0, "c1_rivals": -5.0, "p1_ppo": -1.0, "p2_dsac": -1.0}
    monkeypatch.setattr(se, "rows_of", lambda rows, policy=None, **k: policy)
    monkeypatch.setattr(se, "scores", lambda p, rows, n: {"name": n, "infeasible": [], "J": {**val, **gain}.get(n.split(":")[0], 0.0) - ("mean@1.0" not in n[-8:]) * 0.1})
    res = se.stage_select(p, out, CTX)
    assert res["follow_up"] == [a for a, g in gain.items() if g >= 2.0] and res["trained_with"]["c0_s6r"]["code_hash"] == "t1"
    assert (out / "select.json").exists() == (not combined)
    if not combined:
        assert res["champion"] == "c3_compete" and "f1_combined" not in tr.arms_of(out)
        with pytest.raises(StageError, match="unknown arms"):
            tr.stage_train(p, out, "x", ("f1_combined",))
        return
    arm = tr.arms_of(out)["f1_combined"]
    assert (arm.obs_version, arm.history, arm.learner, arm.potential, arm.reference) == (2, 4, "ddqn", False, "c2_child")
    with pytest.raises(StageError, match="missing"):
        se.stage_select(p, out, CTX)                                           # the combined arm must be trained first
    fake_training(p, out, {"f1_combined": arm})
    with pytest.raises(StageError, match="changed since the first selection"):
        se.stage_select(p, out, {**CTX, "code": "other"})
    res = se.stage_select(p, out, CTX)
    assert all(n.startswith("f1_combined:") for n in asked[-1]) and res["champion"] == "f1_combined"
    names = [t["name"] for t in res["table"]]
    assert len(names) == len(set(names)) and "s5h" in names and set(res["settings"]) == {*tr.ARMS, "f1_combined"}


def test_replicas_of_one_arm_must_share_their_code(study):
    from aegismm.evaluation import p4_select as se
    from aegismm.rl import p4_train as tr
    p, out, _ = study
    write(out / "normalizer.json", {"mean": [0.0] * 99, "scale": [1.0] * 99})
    with pytest.raises(StageError, match="not trained"):
        se.stage_select(p, out, CTX)
    fake_training(p, out, tr.ARMS)
    f = out / "train" / "c0_s6r" / "1.json"
    f.write_text(f.read_text().replace('"t1"', '"t2"'))
    with pytest.raises(StageError, match="c0_s6r were trained with different"):
        se.stage_select(p, out, CTX)


def test_configuration_may_be_named_before_or_after_the_subcommand(monkeypatch):
    from aegismm import cli
    seen = []
    monkeypatch.setattr(cli, "cmd_p4", lambda a: seen.append(a.config) or 0)
    for argv in (["--config", "x.toml", "p4", "smoke"], ["p4", "smoke", "--config", "x.toml"], ["p4", "smoke"]):
        cli.main(argv)
    assert seen == ["x.toml", "x.toml", None]


def phase4_progress():
    from aegismm.evaluation.p4_run import Progress
    return Progress(1)


def test_test_only_rivals_appear_only_in_the_locked_match_panel(study):
    p, out, val = study
    t = plan_tasks(p, out, 1, True, True)
    for k, v in t.items():
        used = {n.split("#")[0] for x in v for n in x.bots}
        assert ({"improver", "refill"} <= used) == (k == "match"), k
    from pathlib import Path
    for f in (Path(ROOT) / "src/aegismm/rl").glob("*.py"):
        assert "Improver(" not in f.read_text() and "import Improver" not in f.read_text()


def test_match_panel_balances_seats(study):
    p, out, _ = study
    m = [t for t in plan_tasks(p, out, 1, False, False)["match"] if t.panel != "match_three" and t.bots[0] != t.bots[1].split("#")[0]]
    seen = {(t.panel, t.regime, t.seed, t.bots, t.lat) for t in m}
    assert all((t.panel, t.regime, t.seed, t.bots[::-1], t.lat) in seen for t in m)
    assert len({task_hash([t]) for t in m}) == len(m)


def test_primary_tasks_are_paired():
    t = solo("x", ("a", "b"), [1, 2])
    cells = lambda n: [(x.panel, x.regime, x.seed, x.perturb) for x in t if x.bots == (n,)]
    assert cells("a") == cells("b") and len(cells("a")) == 2 * 7 * 2


def test_published_evidence_detects_edits(tmp_path):
    (tmp_path / "a.json").write_text("{}")
    p4_report.seal(tmp_path)
    assert p4_report.check_seal(tmp_path) == 1
    (tmp_path / "b.json").write_text("{}")
    with pytest.raises(StageError):
        p4_report.check_seal(tmp_path)
    (tmp_path / "b.json").unlink()
    (tmp_path / "a.json").write_text("{ }")
    with pytest.raises(StageError):
        p4_report.check_seal(tmp_path)


assert CAND == "p4"
