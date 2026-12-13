"""The CHECK 4 study from start to end on invented markets with an isolated registry, then every way to misuse it."""
import json
import time
from pathlib import Path

import pytest

from aegismm.evaluation import check3_evidence as ev, check4, check4_report as rep, check4_stages as s4, check4_stats as st, check4_trace
from aegismm.evaluation.check3_rows import EvidenceError, canonical, pack, unpack
from aegismm.evaluation.check4_rows import as_cell, read_rows
from aegismm.evaluation.p4_config import StageError
from c4_helpers import CONFIG, GAIN, SETUP, economy
from rl_helpers import ROOT

RUN = {"p99_us": 300.0, "sample_s": 5.0, "replay": True}
BLOCKS = SETUP.raw["seeds"]


class World:
    def __init__(self, tmp_path, monkeypatch, seeds=8):
        self.out, self.claims, self.gain, self.edit = tmp_path / "run", ev.Claims(tmp_path / "state" / "seed_claims.jsonl"), dict(GAIN), lambda r: r
        self.clock, self.played = [s4.datetime.fromisoformat(SETUP.raw["stop_at"]).timestamp() - 10_000], 0
        monkeypatch.setattr(st, "DRAWS", 100)
        self.raw = {**SETUP.raw, "draws": 100, "seeds": {**BLOCKS, "develop": [911001, 911000 + 12], "confirm": [912001, 912000 + seeds], "d1": [914001, 914002], "d2": [915001, 915002]}}
        self.setup = s4.Setup(self.raw, SETUP.cfg, SETUP.bots, SETUP.pins, SETUP.files)
        monkeypatch.setattr(check4_trace, "play", self.episode)
        monkeypatch.setattr(s4, "inventory", lambda blocks: {"conflicts": []})

    def episode(self, cfg, specs, t):
        self.played += 1
        return economy(t, self.gain, self.edit)

    def study(self):
        play = lambda cfg, specs, tasks, workers, *a, **kw: s4.run_tasks(cfg, specs, tasks, 1, *a, **kw)
        return s4.Study(CONFIG, self.out, play=play, runtime=lambda *a: dict(RUN), claims=self.claims, setup=self.setup, say=lambda *_: None, now=lambda: self.clock[0])

    def ready(self):
        s = self.study()
        s.preflight()
        s.put(f"smoke/{s.code['sha256'][:16]}.json", {"pass": True, "worst_seconds_per_episode": 1e-4, "statistics_s": 1.0, "runtime": {n: RUN for n in self.raw["slate"]}})
        self.study().freeze()

    def upto(self, last):
        self.ready()
        for name in ("develop", "confirm", "diagnose"):
            d = getattr(self.study(), name)()
            if name == last:
                return d


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


def opened(w):
    return [e["name"] for e in w.claims.entries() if e["kind"] == "open"]


def test_a_good_challenger_goes_through_once_and_is_reproduced(world, capsys):
    d = world.upto("diagnose")
    assert d["pass"] and opened(world) == ["develop", "confirm", "d1", "d2"]
    c = json.loads((world.out / "confirm/decision.json").read_bytes())
    assert c["pass"] and c["selected"] == "M" and c["seeds"] == [912001, 912008]
    assert json.loads((world.out / "selection.json").read_bytes())["body"]["artifact"] == {"artifact": SETUP.pins["M"]["artifact"], "spec": SETUP.pins["M"]["spec"]}
    before = {p: p.read_bytes() for p in world.out.rglob("*") if p.is_file()}
    assert rep.report(world.out) == 0 and rep.reproduce(world.out) == 0 and all(p.read_bytes() == b for p, b in before.items())
    for stage in ("develop", "confirm", "diagnose", "freeze"):
        with pytest.raises(StageError):
            getattr(world.study(), stage)()
    text = (world.out / "report/tables.md").read_text()
    assert "handoff of MP" in text and "d1: background" in text and "M against H" in text


def test_no_feasible_challenger_leaves_confirmation_sealed(world):
    world.gain = {"C": -500, "M": -500, "MP": -500}
    d = world.upto("develop")
    assert not d["pass"] and d["selected"] is None and not (world.out / "selection.json").exists()
    with pytest.raises(StageError, match="stays closed"):
        world.study().confirm()
    assert opened(world) == ["develop"] and world.study().diagnose()["pass"] and opened(world) == ["develop", "d1", "d2"]
    assert rep.report(world.out) == 0 and rep.reproduce(world.out) == 0


def test_a_failed_confirmation_selects_nobody_else(world):
    world.upto("develop")
    world.gain["M"] = 0
    d = world.study().confirm()
    assert not d["pass"] and d["selected"] is None
    with pytest.raises(StageError):
        world.study().confirm()


def test_diagnostics_wait_for_the_confirmation(world):
    world.upto("develop")
    with pytest.raises(StageError, match="first"):
        world.study().diagnose()


def test_the_seeds_are_spent_before_the_first_episode_and_only_the_same_run_continues(world):
    world.ready()
    real, n = world.episode, [0]

    def crash(cfg, specs, t):
        n[0] += 1
        if n[0] == 100:
            raise KeyboardInterrupt
        return real(cfg, specs, t)
    check4_trace.play = crash
    with pytest.raises(KeyboardInterrupt):
        world.study().develop()
    check4_trace.play = real
    assert opened(world) == ["develop"] and not (world.out / "develop/decision.json").exists()
    with pytest.raises(EvidenceError):
        rep.reproduce(world.out)
    kept, world.played = len(list((world.out / "develop/shards").glob("*.gz"))), 0
    assert kept == 99 // s4.CHUNK
    d = world.study().develop()
    assert d["pass"] and world.played == d["episodes"] - kept * s4.CHUNK and opened(world) == ["develop"]


def test_time_up_gives_no_result(world):
    world.ready()
    world.clock[0] += 10_000 - 0.0
    with pytest.raises(StageError, match="insufficient time"):
        world.study().develop()
    assert opened(world) == []


def test_the_monotonic_limit_is_checked_before_every_episode(tmp_path, monkeypatch):
    tasks, n = s4.panel(("C", "H"), [1]), [0]

    def slow(cfg, specs, t):
        n[0] += 1
        time.sleep(0.01)
        return economy(t)
    monkeypatch.setattr(check4_trace, "play", slow)
    with pytest.raises(s4.TimeUp):
        s4.run_tasks(SETUP.cfg, SETUP.bots, tasks, 1, tmp_path / "s", "x", stop=time.monotonic() + 0.2, chunk=4)
    assert 3 < n[0] < 30 and len(list((tmp_path / "s").glob("*.gz"))) == n[0] // 4
    with pytest.raises(EvidenceError):
        read_rows(tmp_path / "s", "x", [as_cell(t) for t in tasks], 4)


@pytest.mark.parametrize("what", ("source", "stop", "slate", "limits"))
def test_nothing_frozen_may_change(world, monkeypatch, what):
    world.ready()
    if what == "source":
        real = s4.Study.snapshot
        monkeypatch.setattr(s4.Study, "snapshot", lambda self: {**real(self), "sha256": "0" * 64})
    elif what == "limits":
        monkeypatch.setitem(st.LIMITS, "rms_rise", 0.5)
    else:
        world.setup = s4.Setup({**world.raw, **{"stop": {"stop_at": "2026-12-13T16:00:00+05:30"}, "slate": {"slate": ["H", "C"]}}[what]}, SETUP.cfg, SETUP.bots, SETUP.pins, SETUP.files)
    with pytest.raises(StageError):
        world.study().develop()
    assert opened(world) == []


def test_tampering_is_noticed(world):
    world.upto("develop")
    assert rep.report(world.out) == 0
    f = world.out / "develop/shards/00002.json.gz"
    good = f.read_bytes()
    x = unpack(f)
    r = x["rows"][0]
    r.update(pnl_sub=r["pnl_sub"] + 100, pnl=(r["pnl_sub"] + 100) / 100, f_edge=r["f_edge"] + 1)
    f.write_bytes(pack(x))                                                                            # a sound row with another number
    with pytest.raises(EvidenceError, match="does not follow|changed"):
        rep.reproduce(world.out)
    f.write_bytes(good[:-9])
    with pytest.raises(EvidenceError):
        rep.reproduce(world.out)
    f.write_bytes((world.out / "develop/shards/00003.json.gz").read_bytes())                          # a shard of another part
    with pytest.raises(EvidenceError, match="belongs"):
        rep.reproduce(world.out)
    f.write_bytes(good)
    assert rep.reproduce(world.out) == 0
    (world.out / "develop/shards/99999.json.gz").write_bytes(good)
    with pytest.raises(EvidenceError, match="unexpected"):
        rep.reproduce(world.out)


def test_a_changed_selection_is_refused(world):
    world.upto("develop")
    f = world.out / "selection.json"
    d = json.loads(f.read_bytes())
    for body in ({**d["body"], "candidate": "C"}, {**d["body"], "artifact": "0"}):
        for sealed in (False, True):
            f.write_bytes(canonical({"body": body, "sha256": s4.digest(body) if sealed else d["sha256"]}))
            with pytest.raises(StageError):
                world.study().confirm()
    assert opened(world) == ["develop"]


# ---------------------------------------------------------------------- seeds
def test_reservation_is_exact_or_nothing(tmp_path):
    c = ev.Claims(tmp_path / "c.jsonl")
    with pytest.raises(StageError, match="reissued"):
        s4.reserve(c, "check4-v1", BLOCKS, [["x", 910001, 910001]], {})
    assert not c.entries()
    assert s4.reserve(c, "check4-v1", BLOCKS, [], {}) == BLOCKS == s4.reserve(c, "check4-v1", BLOCKS, [["later", 910001, 910001]], {}) and len(c.entries()) == 6
    with pytest.raises(StageError, match="claimed"):
        s4.reserve(c, "another", BLOCKS, [], {})
    with pytest.raises(StageError):
        s4.reserve(c, "check4-v1", {**BLOCKS, "develop": [911001, 911031]}, [], {})
    for bad in ({**BLOCKS, "d1": [912160, 912170]}, {**BLOCKS, "d1": [5, 4]}, {**BLOCKS, "d1": [True, 4]}, {k: v for k, v in BLOCKS.items() if k != "d2"}):
        with pytest.raises(StageError):
            s4.reserve(ev.Claims(tmp_path / "e.jsonl"), "check4-v1", bad, [], {})


def test_the_scan_sees_ranges_tables_and_source_but_not_the_proposal(tmp_path):
    for d in ("configs", "results/x", "runs", "src", "tests"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "configs/research-check4.toml").write_text("[seeds]\ndevelop = [911001, 911032]\n")
    assert s4.inventory(BLOCKS, tmp_path)["conflicts"] == []
    (tmp_path / "configs/a.toml").write_text("[seeds]\nwide = [900000, 999999]\n")                    # no end point lies in a block
    (tmp_path / "results/x/t.csv").write_text("seed,pnl\n5,1\n912077,2\n999999,3\n")                   # not the largest seed of the table
    (tmp_path / "results/x/spent_seeds.jsonl").write_text('{"range": [914000, 914001]}\n')
    (tmp_path / "src/a.py").write_text("SEED = 915010\n")
    (tmp_path / "tests/test_a.py").write_text("x = 913001\n")
    got = s4.inventory(BLOCKS, tmp_path)
    assert sorted({u[0] for u in got["conflicts"]}) == ["configs/a.toml", "results/x/spent_seeds.jsonl", "results/x/t.csv", "src/a.py"] and got["mentions"] == [["tests/test_a.py", 913001, 913001]]


def test_the_proposal_is_free_of_everything_this_checkout_can_show():
    assert s4.inventory(BLOCKS)["conflicts"] == [] and not any(ev.overlap(b, h) for b in BLOCKS.values() for h in s4.HISTORY)


# ---------------------------------------------------------------------- real episodes, command line
def test_real_rows_of_every_panel_are_sound_and_independent_of_the_worker_count(tmp_path):
    seed = 410006                                                                                     # an old debug seed
    tasks = [t for t in s4.panel(("H", "MP"), [seed], True) if t.regime in ("thin", "balanced", "trend") and ("val_s1" not in t.bots and "tight" not in t.bots)]
    cells = [as_cell(t) for t in tasks]
    for w in (1, 4):
        s4.run_tasks(SETUP.cfg, SETUP.bots, tasks, w, tmp_path / str(w), "x", chunk=3)
    a, b = (read_rows(tmp_path / str(w), "x", cells, 3) for w in (1, 4))
    assert a == b and s4.check_rows(a, cells, ("H", "MP")) == []
    assert all((tmp_path / "1" / p.name).read_bytes() == p.read_bytes() for p in (tmp_path / "4").glob("*.gz"))


def test_duplicate_tasks_and_unknown_players_are_refused(tmp_path):
    t = s4.panel(("H",), [1])[:1]
    with pytest.raises(StageError, match="duplicate"):
        s4.run_tasks(SETUP.cfg, SETUP.bots, t * 2, 1, tmp_path, "x")
    with pytest.raises(StageError, match="no bot"):
        s4.run_tasks(SETUP.cfg, {}, t, 1, tmp_path, "x")


def test_command_line_codes(tmp_path, capsys):
    assert check4.main(["reproduce", "--out", str(tmp_path)]) == 2 and check4.main(["develop", "--out", str(tmp_path / "x")]) == 2
    bad = tmp_path / "c.toml"
    bad.write_text(Path(CONFIG).read_text().replace("rms_rise = 0.25", "rms_rise = 0.35"))
    assert check4.main(["preflight", "--config", str(bad), "--out", str(tmp_path / "y")]) == 2
    assert "limits" in capsys.readouterr().err and ev.Claims().entries() == []


def test_the_default_agent_is_untouched():
    import tomllib
    demo = tomllib.loads((ROOT / "configs/submission-demo.toml").read_text())["demo"]
    assert next(iter(demo["bundles"].values())) == "results/phase3/selected_bundle.json" and next(iter(demo["sha256"].values())) == SETUP.pins["H"]["artifact"]
    assert "check4" not in (ROOT / "Dockerfile").read_text() and "handoff" not in (ROOT / "configs/submission-demo.toml").read_text()
