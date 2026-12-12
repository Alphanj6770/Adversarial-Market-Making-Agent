"""Phase 4 workflow: strict configuration, seed ledger, lock, registry, resumable shards, exact publication."""
import copy
import dataclasses
import json

import pytest

from aegismm.config import load_config
from aegismm.evaluation import p4_report, phase4
from aegismm.evaluation.p4_config import HISTORICAL, LOCKED, StageError, check_seeds, load, write
from aegismm.evaluation.p4_run import Task, run_tasks, task_hash
from aegismm.evaluation.phase4 import CAND, load_rows, plan_tasks, save_rows, solo, stage_evaluate, stage_lock, verify_lock
from rl_helpers import CFG, ROOT, child_bot

P = load(load_config(ROOT / "configs/research-phase4.toml"))
CTX = {"code": "c0de", "git": {"git_sha": "HEAD", "git_dirty": False}, "manifest": {}, "arms": None}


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
    with pytest.raises(ValueError):
        run_tasks(CFG, SPECS, ts, 1, tmp_path / "s", "another lock", chunk=3)
    with pytest.raises(ValueError):
        run_tasks(CFG, SPECS, ts[::-1], 1, tmp_path / "s", "lock", chunk=3)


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
    raw = {**P.raw, "seeds": {k: [lo, lo] for k in P.raw["seeds"]}}
    p = dataclasses.replace(P, cfg=CFG, raw=raw, results=tmp_path / "results", match_regimes=("balanced",))
    out = tmp_path / "run"
    (out / "bundles").mkdir(parents=True)
    (out / "bundles" / "stand_in.json").write_text((ROOT / P.raw["bundles"]["s7"]).read_text())
    write(out / "select.json", {"champion": "stand_in"})
    write(out / "pilot.json", {"N": 1, "N_allowed": True})

    def validations(a, b):
        for k, v in (("a", a), ("b", b)):
            write(out / f"validate_{k}.json", {"gate": {"pass": v}})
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
    with pytest.raises(FileExistsError):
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
    (out / "lock.json").unlink()
    with pytest.raises(StageError, match="spent"):
        stage_lock(p, out, CTX)                                                # deleting the lock does not reopen the seeds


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
