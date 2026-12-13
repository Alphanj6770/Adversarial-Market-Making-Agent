"""The whole study on invented markets: isolated registry, no simulator, no real seed. Then every way to misuse it."""
import json

import pytest

from aegismm.evaluation import check3, check3_evidence as ev, check3_report as rep, check3_stats as st, check3_trace
from aegismm.evaluation.check3_policies import load_setup
from aegismm.evaluation.check3_rows import EvidenceError, canonical, pack, unpack
from aegismm.evaluation.check3_stages import Study
from aegismm.evaluation.p4_config import StageError
from c3_helpers import as_cells, economy, rows_for
from rl_helpers import ROOT

CONFIG = ROOT / "configs/research-check3.toml"
FAST = {"p99_us": 300.0, "sample_s": 5.0, "replay": True}


@pytest.fixture(scope="module")
def setup():
    return load_setup(CONFIG)


class World:
    """Rows of `economy`, with realized changes on both sides for the rules."""
    def __init__(self, tmp_path, setup, monkeypatch):
        self.out, self.setup, self.claims = tmp_path / "run", setup, ev.Claims(tmp_path / "state" / "seed_claims.jsonl")
        self.market, self.changes, self.speed, self.edit = economy, {"retain_v1": 2, "step_v1": 1}, dict(FAST), lambda rows: rows
        monkeypatch.setattr(st, "DRAWS", 200)
        monkeypatch.setattr(check3_trace, "play", self.episode)
        monkeypatch.setattr(ev, "inventory", lambda: {"conflicts": []})

    def episode(self, cfg, specs, t):
        rows = rows_for(as_cells([t]), self.market)
        for r in rows:
            n = self.changes.get(r["policy"], 0)
            r.update(c3_real_buy=n, c3_real_sell=n)
        return self.edit(rows)

    def study(self):
        play = lambda cfg, specs, tasks, workers, *a, **kw: ev.run_tasks(cfg, specs, tasks, 1, *a, **kw)
        return Study(CONFIG, self.out, play=play, runtime=lambda *a: dict(self.speed), claims=self.claims, setup=self.setup, say=lambda *_: None)

    def ready(self):
        s = self.study()
        s.preflight()
        s.put(f"smoke/{s.code['sha256'][:16]}.json", {"pass": True, "batch": {"seconds_per_episode": 1e-4}, "runtime": {a: FAST for a in st.ARMS}})
        return s

    def upto(self, last):
        self.ready()
        for name in ("develop", "pilot", "freeze", "validate", "final"):
            d = getattr(self.study(), name)()                    # a new process for every stage
            if name == last:
                return d


@pytest.fixture
def world(tmp_path, setup, monkeypatch):
    return World(tmp_path, setup, monkeypatch)


def test_a_passing_candidate_goes_through_every_stage_and_is_reproduced(world, capsys):
    d = world.upto("final")
    assert d["pass"], d["gate"]["failed"]
    assert d["candidate"] == "retain_v1" and d["measure"]["transfer"]["d_own"] == pytest.approx(3)
    seal = json.loads((world.out / "judge.json").read_bytes())["body"]
    dev = json.loads((world.out / "develop/decision.json").read_bytes())
    assert 120 <= seal["n"] <= 240 and d["measure"]["seeds"] == seal["n"] and dev["ranking"] == ["retain_v1"]
    assert dev["arms"]["step_v1"]["failed"]                                                   # the losing arm is recorded
    assert [e["name"] for e in world.claims.entries() if e["kind"] == "open"] == ["develop", "pilot", "validate", "final"]
    before = {p: p.read_bytes() for p in world.out.rglob("*") if p.is_file()}
    assert rep.report(world.out) == 0 and rep.reproduce(world.out) == 0
    assert all(p.read_bytes() == b for p, b in before.items())                                # read-only with respect to evidence
    assert "local research challenger passed" in capsys.readouterr().out
    for stage in ("develop", "pilot", "freeze", "validate", "final"):
        with pytest.raises(StageError):
            getattr(world.study(), stage)()


def test_reproduction_notices_a_changed_number_anywhere(world):
    world.upto("pilot")
    assert rep.reproduce(world.out) == 0
    f = world.out / "pilot/decision.json"
    good = f.read_bytes()
    d = json.loads(good)
    f.write_bytes(canonical({**d, "n": d["n"] + 1}))
    with pytest.raises(EvidenceError):
        rep.reproduce(world.out)
    f.write_bytes(good)
    shard = world.out / "pilot/shards/00003.json.gz"
    x = unpack(shard)
    x["rows"][0]["pnl_sub"] += 1000
    shard.write_bytes(pack(x))                                                                # a valid file with another number
    with pytest.raises(EvidenceError):
        rep.reproduce(world.out)


def test_no_eligible_arm_closes_the_study(world):
    world.changes = {"retain_v1": 0, "step_v1": 0}
    d = world.upto("develop")
    assert not d["pass"] and d["selected"] is None and "realized_changes" in d["arms"]["retain_v1"]["failed"]
    assert not (world.out / "selection.json").exists()
    for stage in ("pilot", "freeze", "validate", "final"):
        with pytest.raises(StageError):
            getattr(world.study(), stage)()
    assert [e["name"] for e in world.claims.entries() if e["kind"] == "open"] == ["develop"]
    assert rep.report(world.out) == 0 and rep.reproduce(world.out) == 0


def test_a_safety_failure_of_any_player_blocks_the_arm(world):
    def edit(rows):
        if len(rows) == 2 and {r["policy"] for r in rows} == {"retain_v1", "tight"} and rows[0]["seed"] % 100 == 7:
            rows[[r["policy"] for r in rows].index("tight")]["hard"] = 1
        return rows
    world.edit = edit
    d = world.upto("develop")
    assert {"no_safety_failure", "floor:safety"} <= set(d["arms"]["retain_v1"]["failed"])


def test_a_failed_validation_leaves_the_final_split_sealed(world):
    world.upto("freeze")
    world.market = lambda t, seat: economy(t, seat) - 600 * (t.bots[seat] == "retain_v1")
    d = world.study().validate()
    assert not d["pass"] and "primary_weak_points" in d["gate"]["failed"]
    with pytest.raises(StageError, match="closed"):
        world.study().final()
    assert "final" not in [e["name"] for e in world.claims.entries() if e["kind"] == "open"]


def test_a_slow_candidate_fails_whatever_it_earns(world):
    world.upto("freeze")
    world.speed["p99_us"] = 1000.1
    assert world.study().validate()["gate"]["failed"] == ["decision_p99_us"]


def test_too_much_noise_stops_at_the_pilot(world):
    world.ready()
    world.study().develop()
    import random
    world.market = lambda t, seat: economy(t, seat) + random.Random(f"{t.seed}{t.bots}").randrange(-9000, 9000)
    d = world.study().pilot()
    assert not d["pass"] and d["reason"].startswith("insufficient precision") and "measure" not in d
    with pytest.raises(StageError):
        world.study().freeze()


def test_incomplete_rows_give_no_result(world):
    world.upto("freeze")
    world.edit = lambda rows: rows[:1] if rows[0]["seed"] % 1000 == 5 else rows
    d = world.study().validate()
    assert "evidence_complete" in d["gate"]["failed"] and d["measure"] == {} and not d["pass"]


def test_changes_after_the_freeze_are_refused(world, monkeypatch):
    world.upto("freeze")
    s = world.study()
    s.code = {**s.code, "sha256": "0" * 64}
    with pytest.raises(StageError, match="differs from the selection seal"):
        s.validate()
    s = world.study()
    with monkeypatch.context() as m:
        m.setitem(st.LIMITS, "weak_points", 0.04)
        with pytest.raises(StageError, match="differs"):
            s.validate()
        m.undo()
    with monkeypatch.context() as m:
        m.setitem(world.setup.manifests["retain_v1"], "sha256", "0" * 64)
        with pytest.raises(StageError, match="differs"):
            world.study().validate()
    f = world.out / "judge.json"
    d = json.loads(f.read_bytes())
    d["body"]["n"] = 121
    f.write_bytes(canonical(d))
    with pytest.raises(StageError, match="broken"):
        world.study().validate()
    assert [e["name"] for e in world.claims.entries() if e["kind"] == "open"] == ["develop", "pilot"]


def test_a_crash_resumes_the_same_run_and_another_run_cannot_take_its_seeds(world, tmp_path, setup):
    world.ready()
    left = [40]

    def edit(rows):
        left[0] -= 1
        if not left[0]:
            raise KeyboardInterrupt
        return rows
    world.edit = edit
    with pytest.raises(KeyboardInterrupt):
        world.study().develop()
    world.edit = lambda rows: rows
    other = World.__new__(World)
    other.__dict__.update(world.__dict__, out=tmp_path / "second")
    other.ready()
    with pytest.raises(StageError, match="spent"):                                            # same seeds, other inputs
        s = other.study()
        s.evidence("develop", ("s5h",), s.seeds("develop"), {}, "x")
    assert world.study().develop()["pass"]


def test_stages_need_their_predecessors_and_a_budget(world, monkeypatch):
    s = world.study()
    for stage in ("smoke", "develop", "pilot", "freeze", "validate", "final"):
        with pytest.raises(StageError):
            getattr(s, stage)()
    world.ready()
    s.log(stage="develop", event="finished", wall_s=3 * 3600.0)
    with pytest.raises(StageError, match="budget"):
        world.study().develop()
    assert not [e for e in world.claims.entries() if e["kind"] == "open"]


def test_command_line_reports_refusals(tmp_path, capsys):
    assert check3.main(["reproduce", "--out", str(tmp_path / "nothing")]) == 2
    assert check3.main(["report", "--out", str(tmp_path / "nothing")]) == 2
    assert "refused" in capsys.readouterr().err
