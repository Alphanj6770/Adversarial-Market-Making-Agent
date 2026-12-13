"""Seed claims, stored shards and policy manifests of CHECK 3."""
import gzip
import json
import multiprocessing as mp
import subprocess
import sys

import pytest

from aegismm.agent.fillmodel import FillModel
from aegismm.evaluation import check3_evidence as ev, check3_trace
from aegismm.evaluation.check3_policies import load_setup, parse_manifest
from aegismm.evaluation.check3_rows import EvidenceError, canonical, digest, pack, read_rows, unpack
from aegismm.evaluation.check3_stages import panel
from aegismm.evaluation.p4_config import StageError
from c3_helpers import as_cells, economy, rows_for
from rl_helpers import ROOT

BLOCKS = {"debug": [810001, 810020], "develop": [811001, 811040]}


# ---------------------------------------------------------------------- claims
def test_the_first_free_shift_is_reserved_once(tmp_path):
    c = ev.Claims(tmp_path / "claims.jsonl")
    at = c.reserve("a", BLOCKS, [(811040, 811050), (910020, 910020)], {})                     # inclusive end points collide
    assert at == {"debug": [1010001, 1010020], "develop": [1011001, 1011040]}
    assert c.reserve("a", BLOCKS, [], {}) == at and len(c.entries()) == 2                     # idempotent
    assert c.reserve("b", BLOCKS, [], {}) == BLOCKS
    with pytest.raises(StageError, match="another allocation"):
        c.reserve("a", {"debug": [1, 2]}, [], {})
    with pytest.raises(StageError, match="overlap"):
        c.reserve("x", {"p": [1, 5], "q": [5, 9]}, [], {})
    with pytest.raises(StageError, match="no free"):
        c.reserve("y", {"p": [5, 5]}, [(0, 10**9)], {})


def test_history_is_taken_whatever_it_was_called(tmp_path):
    c = ev.Claims(tmp_path / "claims.jsonl")
    for lo, hi in ((410001, 410001), (490020, 490020), (495001, 495001), (470100, 470101), (5000, 5000)):
        assert c.reserve(f"renamed-{lo}", {"fresh_judge": [lo, hi]}, ev.HISTORY, {})["fresh_judge"][0] != lo


def test_an_opening_is_spent_before_any_result_and_only_the_same_run_resumes(tmp_path):
    c = ev.Claims(tmp_path / "claims.jsonl")
    c.reserve("a", BLOCKS, [], {})
    c.open("a", "develop", [811001, 811010], "stamp", "tasks")
    c.open("a", "develop", [811001, 811010], "stamp", "tasks")                                # after a crash
    assert len([e for e in c.entries() if e["kind"] == "open"]) == 1
    for rng, stamp, tasks in (([811001, 811010], "other", "tasks"), ([811001, 811010], "stamp", "other"), ([811010, 811012], "stamp", "tasks")):
        with pytest.raises(StageError, match="spent"):
            c.open("a", "develop", rng, stamp, tasks)
    for study, name, rng in (("a", "debug", [811011, 811012]), ("b", "develop", [811011, 811012]), ("a", "develop", [811040, 811041]), ("a", "final", [811011, 811011])):
        with pytest.raises(StageError, match="outside"):
            c.open(study, name, rng, "stamp", "tasks")
    d = ev.Claims(tmp_path / "claims.jsonl")                                                  # another process, another name
    assert d.reserve("b", {"judge": [811005, 811005]}, [], {})["judge"] == [911005, 911005]


@pytest.mark.parametrize("line", ("garbage", '{"kind": "reserve"}', '{"kind": "open", "study": "a", "name": "x", "range": [5, 4]}', '{"kind": "open", "study": "a", "name": "x", "range": [1.0, 4]}'))
def test_a_damaged_registry_closes_everything(tmp_path, line):
    f = tmp_path / "claims.jsonl"
    f.write_text(line + "\n")
    with pytest.raises(StageError, match="damaged"):
        ev.Claims(f).reserve("a", BLOCKS, [], {})


def _race(a):
    path, name = a
    from pathlib import Path
    return ev.Claims(Path(path)).reserve(name, BLOCKS, [], {})["debug"]


def test_parallel_claimers_get_disjoint_blocks(tmp_path):
    with mp.get_context("spawn").Pool(4) as pool:
        got = pool.map(_race, [(str(tmp_path / "c.jsonl"), f"s{i}") for i in range(8)])
    assert len({tuple(r) for r in got}) == 8
    assert not any(ev.overlap(a, b) for i, a in enumerate(got) for b in got[:i])


def test_the_real_registry_is_not_used_by_the_tests():
    import os
    assert "AEGISMM_STATE" in os.environ


# ---------------------------------------------------------------------- shards
@pytest.fixture
def toy(tmp_path, monkeypatch):
    tasks, calls = panel(("retain_v1", "s5h"), [1]), []

    def play(cfg, specs, t):
        calls.append(t)
        return rows_for(as_cells([t]), economy)
    monkeypatch.setattr(check3_trace, "play", play)
    specs = dict.fromkeys(("retain_v1", "s5h", "tight", "improver", "val_s1"))
    go = lambda stamp="s", **kw: ev.run_tasks(None, specs, tasks, 1, tmp_path / "sh", stamp, chunk=10, **kw)
    return tasks, calls, go, tmp_path / "sh"


def test_an_interrupted_run_resumes_only_the_missing_chunks(toy):
    tasks, calls, go, d = toy
    left = [3]

    def guard():
        left[0] -= 1
        if not left[0]:
            raise StageError("changed")
    with pytest.raises(StageError, match="changed"):
        go(guard=guard)
    assert len(list(d.iterdir())) == 1                                                        # the running chunk was discarded
    calls.clear()
    rows = go()
    assert len(calls) == len(tasks) - 10 and rows == rows_for(as_cells(tasks), economy)
    calls.clear()
    assert go() == rows == read_rows(d, "s", as_cells(tasks), 10) and not calls
    with pytest.raises(EvidenceError, match="other code"):
        go("t")


def test_damaged_duplicate_and_missing_shards_are_refused(toy):
    tasks, calls, go, d = toy
    go()
    cells, f = as_cells(tasks), d / "00002.json.gz"
    good = f.read_bytes()
    for bad in (good[:-9], b"", gzip.compress(gzip.decompress(good).replace(b"retain", b"reta1n")), pack({"stamp": "s", "part": 2, "tasks": "x", "rows": []})):
        f.write_bytes(bad)
        with pytest.raises(EvidenceError):
            read_rows(d, "s", cells, 10)
        with pytest.raises(EvidenceError):
            go()
    f.unlink()
    with pytest.raises(EvidenceError, match="missing"):
        read_rows(d, "s", cells, 10)
    f.write_bytes((d / "00001.json.gz").read_bytes())                                         # a duplicated shard
    with pytest.raises(EvidenceError):
        read_rows(d, "s", cells, 10)
    f.write_bytes(good)
    (d / "00099.json.gz").write_bytes(good)
    with pytest.raises(EvidenceError, match="unexpected"):
        read_rows(d, "s", cells, 10)


def test_a_used_up_budget_stops_without_losing_chunks(toy):
    with pytest.raises(StageError, match="budget"):
        toy[2](deadline=0.0)


def test_unknown_players_and_duplicates_are_refused(tmp_path):
    t = panel(("s5h",), [1])
    with pytest.raises(StageError, match="no bot"):
        ev.run_tasks(None, {"s5h": None}, t, 1, tmp_path, "s")
    with pytest.raises(StageError, match="duplicate"):
        ev.run_tasks(None, {"s5h": None}, t + t[:1], 1, tmp_path, "s")


def test_packing_is_deterministic_and_rejects_nan():
    assert pack({"b": 1, "a": [1.5]}) == pack({"a": [1.5], "b": 1})
    with pytest.raises(ValueError):
        pack({"a": float("nan")})


# ---------------------------------------------------------------------- policies
@pytest.fixture(scope="module")
def setup():
    return load_setup(ROOT / "configs/research-check3.toml")


def test_manifests_rebuild_every_policy(setup):
    for n, m in setup.manifests.items():
        b = parse_manifest(canonical(m), setup.cfg)
        assert b.name == n and m["deployable"] is False
    assert {n for n, m in setup.manifests.items() if m["eligibility"].startswith("unconfirmed")} == {"s4_tuned", "s5h", "c4_quantile", "retain_v1", "step_v1"}


@pytest.mark.parametrize("change", (lambda m: m["rule"].update(bonus=.03), lambda m: m["parent"].update(bundle_sha256="0" * 64), lambda m: m.update(extra=1), lambda m: m.pop("eligibility"),
                                    lambda m: m.update(schema="aegismm.check3.policy/2"), lambda m: m.update(deployable=True), lambda m: m.update(kind="model"),
                                    lambda m: m["rule"].update(bonus=float("inf")), lambda m: m["rule"].update(other=1)))
def test_changed_manifests_are_refused_even_with_a_fresh_hash(setup, change):
    m = json.loads(canonical(setup.manifests["retain_v1"]))
    change(m)
    with pytest.raises(StageError):
        parse_manifest(json.dumps(m).encode(), setup.cfg)                                     # hash of the original content
    body = {k: v for k, v in m.items() if k != "sha256"}
    try:
        m["sha256"] = digest(body)
    except ValueError:
        return                                                                                # infinity has no canonical form
    with pytest.raises(StageError):
        parse_manifest(json.dumps(m).encode(), setup.cfg)


def test_damaged_bytes_are_refused(setup):
    for data in (b"", b"[]", b"null", canonical(setup.manifests["s5h"])[:-5]):
        with pytest.raises(StageError):
            parse_manifest(data, setup.cfg)


def test_the_digest_sees_the_parent_model_and_every_constant(setup):
    from aegismm.evaluation.p4_config import spec_digest
    b = setup.bots["retain_v1"]
    cfg, model, rule = b.factory.args
    other = FillModel.from_json(model.to_json())
    key = next(iter(other.cells)) if hasattr(other, "cells") else None
    import dataclasses
    from functools import partial
    seen = {spec_digest(b)}
    for args in ((dataclasses.replace(cfg, gamma=cfg.gamma * 2), model, rule), (cfg, FillModel(), rule), *((cfg, model, dataclasses.replace(rule, **kw)) for kw in
                 (dict(bonus=.01), dict(min_age_s=.3), dict(odds=2.0), dict(q_stop=5), dict(rule="step")))):
        seen.add(spec_digest(dataclasses.replace(b, factory=partial(b.factory.func, *args))))
    assert len(seen) == 8 and (key is None or key)


@pytest.mark.parametrize("edit", (("weak_points = 0.05", "weak_points = 0.04"), ("draws = 10000", "draws = 100"), ("workers = 9", "workers = 10"), ('rule = "retain"', 'rule = "retained"'),
                                  ("bonus = 0.02 ", "bonnus = 0.02 "), ('schema = "check3.v1"', 'schema = "check3.v2"'), ('sha256 = "2f9ee', 'sha256 = "3f9ee'), ("final = [", "finale = [")))
def test_the_study_configuration_is_strict(tmp_path, edit):
    s = (ROOT / "configs/research-check3.toml").read_text()
    assert edit[0] in s
    f = tmp_path / "c.toml"
    f.write_text(s.replace(*edit, 1))
    with pytest.raises((StageError, ValueError, TypeError)):
        load_setup(f)


def test_source_hash_ignores_the_report_writer_only(tmp_path):
    pkg = tmp_path / "src/aegismm/evaluation"
    pkg.mkdir(parents=True)
    for p in (pkg / "check3_report.py", pkg / "check3_stats.py", tmp_path / "uv.lock", tmp_path / "pyproject.toml"):
        p.write_text("1")
    a = ev.snapshot([], tmp_path)["sha256"]
    (pkg / "check3_report.py").write_text("2")
    assert ev.snapshot([], tmp_path)["sha256"] == a
    for f in (pkg / "check3_stats.py", tmp_path / "uv.lock", pkg / "untracked.py"):
        f.write_text("2")
        b = ev.snapshot([], tmp_path)["sha256"]
        assert b != a
        a = b


def test_reading_and_deciding_need_no_simulator():
    code = ("import sys, aegismm.evaluation.check3, aegismm.evaluation.check3_report\n"
            "bad = [m for m in sys.modules if m.startswith(('aegismm.sim', 'aegismm.agent', 'aegismm.adapters')) or m.endswith(('.runner', '.p4_run'))]\n"
            "assert not bad, bad")
    subprocess.run([sys.executable, "-c", code], check=True, env={"PYTHONPATH": str(ROOT / "src")})


def test_inventory_finds_numbers_in_the_new_window(tmp_path):
    for d in ("configs", "results/x", "runs/old", "src", "scripts"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "configs/a.toml").write_text("[s]\nr = [811001, 811002]\nlimit = 1000000")
    (tmp_path / "results/x/spent_seeds.jsonl").write_text('{"range": [812001, 812040]}\n')
    (tmp_path / "runs/old/rows.csv").write_text("seed,x\n813007,1\n5,2\n")
    (tmp_path / "scripts/one.py").write_text("SEED = 814009\n")
    inv = ev.inventory(tmp_path)
    assert {x for _, x in inv["conflicts"]} == {811001, 811002, 812040, 813007, 814009} and inv["tables_scanned"] == 1
    assert unpack.__module__.endswith("check3_rows")
