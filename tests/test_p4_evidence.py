"""The published Phase 4 evidence: sealed, consistent with its own rules, and quoted correctly in the documents."""
import csv
import gzip
import hashlib
import io
import json
import re
from pathlib import Path

import pytest

from aegismm.config import load_config
from aegismm.evaluation.p4_config import load
from aegismm.frontend_phase4 import build

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "results" / "phase4" / "main"
REGISTRY = ROOT / "results" / "phase4" / "spent_seeds.jsonl"
P = load(load_config(ROOT / "configs" / "research-phase4.toml"))


def read(name):
    return json.loads((EV / name).read_text())


def rows(path):
    return list(csv.DictReader(io.StringIO(gzip.decompress(path.read_bytes()).decode())))


def test_every_sealed_file_matches_its_hash():
    lines = (EV / "SHA256SUMS").read_text().splitlines()
    assert len(lines) > 15
    for x in lines:
        digest, name = x.split(maxsplit=1)
        assert hashlib.sha256((EV / name).read_bytes()).hexdigest() == digest, name


def test_failed_validation_left_the_locked_seeds_closed_and_the_incumbent_in_place():
    rep, lock = read("report.json"), read("lock.json")
    for tag in ("validate_a", "validate_b"):
        g = read(f"{tag}.json")["gate"]
        assert not g["pass"] and g["failed"] == [k for k, v in g["clauses"].items() if not v]
    assert rep["decision"] == {"deploy": "s5h", "retained_incumbent": True, "passed": []}
    assert lock["opens"] == ["flow", "match"] and lock["stays_closed"] == ["locked", "locked_b"]
    opened = [json.loads(x) for x in REGISTRY.read_text().splitlines()]
    assert sorted(e["split"] for e in opened) == ["flow", "match", "validate", "validate_b"]
    closed = [range(a, b + 1) for a, b in (P.raw["seeds"]["locked"], P.raw["seeds"]["locked_b"])]
    for f in EV.rglob("*.csv.gz"):
        assert not {s for r in rows(f) for s in [int(r["seed"])] if any(s in c for c in closed)}, f


def test_study_b_is_recomputed_by_hand_from_the_stored_episodes():
    """Plain arithmetic, independent of p4_stats."""
    R = [r for r in rows(EV / "validate_b" / "episodes.csv.gz") if r["panel"] == "validate_b_rand"]
    pnl = {n: {(r["seed"], r["regime"]): float(r["pnl"]) for r in R if r["policy"] == n} for n in ("p4", "s5h")}
    assert pnl["p4"].keys() == pnl["s5h"].keys() and len(pnl["p4"]) == 420
    g = read("validate_b.json")["gate"]
    assert g["randomized"]["mean"] == pytest.approx(sum(pnl["p4"][k] - pnl["s5h"][k] for k in pnl["p4"]) / 420)
    for n in ("p4", "s5h"):
        assert g["values"]["randomized"][n]["es5"] == pytest.approx(sum(sorted(pnl[n].values())[:21]) / 21)
    assert g["failed"] == ["tail_randomized"]


def test_frontend_files_repeat_the_sealed_numbers(tmp_path):
    build(tmp_path, P, EV, REGISTRY)
    st = json.loads((tmp_path / "studies.json").read_text())["studies"]
    for s, tag in zip(st, ("validate_a", "validate_b")):
        g = read(f"{tag}.json")["gate"]
        assert s["validation"]["randomized"]["mean"] == g["randomized"]["mean"]
        assert [c["pass"] for c in s["validation"]["clauses"]] == [bool(v) for v in g["clauses"].values()]
        assert s["locked"] is None and s["reason_closed"]


def test_documents_quote_the_sealed_headline():
    for tag in ("validate_a", "validate_b"):
        d = read(f"{tag}.json")["gate"]["randomized"]
        quoted = f"{d['mean']:+.1f} [{d['lo']:.1f}, {d['hi']:.1f}]".replace("-", "−")
        assert quoted in (ROOT / "docs" / "PHASE_4_REPORT.md").read_text()
        assert quoted in (ROOT / "README.md").read_text()
        assert quoted in (ROOT / "SUBMISSION.md").read_text()


def test_submission_has_eight_sections_and_at_most_800_words():
    text = (ROOT / "SUBMISSION.md").read_text()
    assert [int(n) for n in re.findall(r"^## (\d)\. ", text, re.M)] == list(range(1, 9))
    assert len(text.split()) <= 800
