"""Phase 3 frontend data: copied from the locked evidence, finite, and consistent with the exported episodes."""
import csv
import gzip
import json
from pathlib import Path

import pytest

from aegismm.config import load_config
from aegismm.evaluation.exporter import rl_choice
from aegismm.frontend_phase3 import build, contrast, form_label

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "results" / "phase3"


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    out = tmp_path_factory.mktemp("fd3")
    build(out, load_config(ROOT / "configs" / "research-phase3.toml"), EV, ROOT / "results" / "phase2" / "bundles")
    return lambda name: json.loads((out / name).read_text(), parse_constant=lambda c: pytest.fail(f"{c} in {name}"))


@pytest.fixture(scope="module")
def ev():
    return json.loads((EV / "evaluate" / "summary.json").read_text())


def test_verdict_and_tables_match_the_evidence(data, ev):
    v = data("verdict.json")
    assert v["headline"]["severity"] == "ok" and v["deployment_candidate"] == ev["promotion"]["deploy"] == "s5h"
    assert v["primary"]["mean"] == ev["primary"]["mean"] and v["primary"]["ci"] == ev["primary"]["ci"]
    assert {c["id"]: c["pass"] for c in v["promotion"]["clauses"]} == ev["promotion"]["clauses"]
    src = {(c["a"], c["b"]): c for c in ev["secondary"]}
    for c in v["secondary"]:
        assert (c["mean"], c["p_holm"]) == (src[c["a"], c["b"]]["mean"], src[c["a"], c["b"]]["p_holm"])
    assert len(v["limits"]) == 4 and "inconclusive" in v["limits"][1]["text"]
    for r in data("policies.json")["rows"]:
        assert all(r[k] == x for k, x in ev["summary"][r["name"]].items() if k != "actions")
    for a in data("robustness.json")["arms"]:
        assert all(r["pnl_mean"] == ev["arms"][a["arm"]]["summary"][r["name"]]["pnl_mean"] for r in a["rows"])
    assert data("safety.json")["all_clear"] is True


def test_every_listed_file_exists_and_histograms_count_every_episode(data):
    idx = data("index.json")
    assert idx["schema_version"] == 1 and idx["phase"] == 3 and idx["synthetic"] is True
    for f in idx["files"]:
        data(f)
    d = data("distribution.json")
    assert all(sum(c) == 1000 for c in d["pnl"]["counts"].values())
    assert sum(d["paired_difference"]["counts"]["difference"]) == 1000


def test_episodes_reproduce_the_locked_test_and_explain_the_learned_choice(data):
    with gzip.open(EV / "evaluate" / "episodes.csv.gz", "rt") as f:
        pnl = {(r["policy"], r["regime"], int(r["seed"])): float(r["pnl"]) for r in csv.DictReader(f)}
    for ep in data("index.json")["episodes"]:
        assert ep["terminalPnl"] == pytest.approx(pnl[ep["policy"], ep["regime"], ep["seed"]])
        d, b = data(f"episodes/{ep['id']}/decisions.json"), data(f"episodes/{ep['id']}/behaviour.json")
        chosen = [r["rlChoice"] for r in d if r["rlChoice"]]
        assert bool(chosen) == (ep["policy"] == "s5h")
        for c in chosen:
            assert [o["action"] for o in c["options"] if o["chosen"]] == [c["action"]]
            assert c["overridesIncumbent"] == (c["action"] != c["incumbent"])
            if c["overridesIncumbent"] and c["scoreKind"] == "advantage_over_incumbent":     # the gate's rule, margin 0
                assert max(o["score"] for o in c["options"]) == next(o["score"] for o in c["options"] if o["chosen"]) > 0
        s = b["segments"]
        assert s[-1]["t1"] == 150.0 and all(x["t1"] == y["t0"] for x, y in zip(s, s[1:]))


def test_small_helpers():
    assert form_label("gate-m0.15-c1.0").endswith("(margin 0.15, disagreement penalty 1)")
    assert form_label("single2@0.8") == "Network 3 alone (80% of training)"
    base = dict(a="x", b="y", mean=0.0, ci_seed_cluster=[0, 0], ci_regime_stratified=[0, 0], win_frac=0, n=1, clusters=1, p=1.0)
    assert [contrast({**base, "ci": c})["reading"] for c in ([1, 2], [-2, -1], [-1, 1])] == ["higher", "lower", "inconclusive"]
    assert rl_choice({"policy": "s5_hybrid"}, True, ("a",)) is None
    r = rl_choice({"id": 1, "mask": [0, 1], "scores": [2.0, 3.0], "incumbent": -1}, True, ("a", "b"))
    assert r["scoreKind"] == "value" and r["incumbent"] is None and r["overridesIncumbent"] is False
