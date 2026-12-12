"""The frontend data contract: copied from evidence, internally consistent, nothing left for a UI to compute."""
import json
from pathlib import Path

import pytest

from aegismm.config import load_config
from aegismm.frontend_data import SCHEMA_VERSION, build

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "results" / "phase2"


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    out = tmp_path_factory.mktemp("fd")
    build(out, load_config(ROOT / "configs" / "research-phase2.toml"), EV)
    return out


def load(out, name):
    return json.loads((out / name).read_text())


def test_index_lists_every_file_and_episode(data):
    idx = load(data, "index.json")
    assert idx["schema_version"] == SCHEMA_VERSION and idx["synthetic"] is True
    for f in idx["files"]:
        assert (data / f).is_file()
    for ep in idx["episodes"]:
        for f in ("episode", "series", "fills", "quotes", "decisions"):
            assert (data / "episodes" / ep["id"] / f"{f}.json").is_file()


def test_numbers_are_copied_from_the_evidence(data):
    s = json.loads((EV / "run2-design-v2" / "summary.json").read_text())
    v = load(data, "verdict.json")
    assert {k: v["primary"][k] for k in s["primary_contrast"]} == s["primary_contrast"]
    assert v["headline"]["title"] == "Central hypothesis not supported"       # primary interval includes zero
    rows = {r["name"]: r for r in load(data, "policies.json")["rows"]}
    for name, agg in s["summary"].items():
        assert {k: rows[name][k] for k in agg} == agg
    reg = load(data, "regimes.json")
    for g in reg["rows"]:
        for p, x in g["values"].items():
            assert g["vs_baseline"][p] == pytest.approx(x - g["values"]["s2_fee"])
    assert load(data, "safety.json")["all_clear"] is True


def test_episode_values_are_final_and_consistent(data):
    for ep in load(data, "index.json")["episodes"]:
        d = data / "episodes" / ep["id"]
        e, fills, decisions = load(d, "episode.json"), load(d, "fills.json"), load(d, "decisions.json")
        assert e["replayOk"] and e["hardViolations"] == 0
        a, liq = fills["attribution"], fills["liquidation"]
        assert a["execution"] + a["fees"] + a["revaluation"] + a["firstMark"] == pytest.approx(a["wealth"])
        assert liq["terminalPnl"] == pytest.approx(a["wealth"] - liq["unwindCost"])
        for fl in fills["fills"]:
            assert fl["executionEdge"] == pytest.approx(fl["side"] * fl["qty"] * (fl["preMid"] - fl["price"]))
            for m in fl["markout"].values():
                if m:
                    assert m["netMarkoutPerLot"] == pytest.approx(m["markout"] - fl["feeTicks"] / fl["qty"])
            assert decisions[fl["decisionIndex"]]["t_s"] <= fl["t"]
        for rec in decisions:
            steps = rec["quoteSteps"]
            if not steps:
                continue
            for side in ("bid", "ask"):          # every running total equals the previous plus its delta
                chain = [s for s in steps if s["side"] in (None, side)]
                prev = chain[0]["value"]
                for s in chain[1:]:
                    if s["label"] == "unrounded" or s["value"] is None:
                        prev = s["value"] if s["value"] is not None else prev
                        continue
                    assert s["value"] == pytest.approx(prev + s["delta"])
                    prev = s["value"]
            posted = [s for s in steps if s["label"] == "posted"]
            assert {s["side"] for s in posted} <= {"bid", "ask"}
        if ep["policy"].startswith("s4"):
            assert any(r["s4Choice"] for r in decisions)


def test_every_match_names_its_bot_and_adds_up_to_its_summary_row(data):
    h = load(data, "h2h.json")
    for r in h["rows"]:
        m = [x["diff"] for x in h["matches"] if (x["bot"], x["opponent"], x["scenario"]) == (r["bot"], r["opponent"], r["scenario"])]
        assert len(m) == r["matches"] and sum(m) / len(m) == pytest.approx(r["mean_diff"])
        assert (sum(x > 0 for x in m), sum(x < 0 for x in m)) == (r["win"], r["loss"])
