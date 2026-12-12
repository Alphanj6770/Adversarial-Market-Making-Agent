"""The Inspector is built only from evidence files and must reproduce their numbers exactly, offline."""
import json
import re
from pathlib import Path

import pytest

from aegismm.config import load_config
from aegismm.site import build_site

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "results" / "phase2"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    build_site(out, load_config(ROOT / "configs" / "research-phase2.toml"), EV / "run2-design-v2",
               EV / "match-design-v2", EV / "phase1_regression.json", EV / "performance.json")
    text = (out / "data.js").read_text()
    assert text.startswith("window.AEGIS = ") and text.rstrip().endswith(";")
    return out, json.loads(text[len("window.AEGIS = "):].rstrip().rstrip(";"))


def test_numbers_are_copied_not_recomputed(site):
    _, data = site
    summary = json.loads((EV / "run2-design-v2" / "summary.json").read_text())
    assert data["verdict"]["primary"] == summary["primary_contrast"]
    assert data["verdict"]["secondary"] == summary["secondary_contrasts"]
    assert data["policies"] == summary["summary"]
    assert data["h2h"] == json.loads((EV / "match-design-v2" / "summary.json").read_text())


def test_episodes_are_verified_and_internally_consistent(site):
    _, data = site
    assert len(data["episodes"]) == 2
    for ep in data["episodes"]:
        e, fills = ep["episode"], ep["fills"]
        assert e["replayOk"] and e["hardViolations"] == 0
        assert abs(fills["attribution"]["residual"]) < 1e-9
        for fl in fills["fills"]:                       # every fill links to the decision that placed it, before it
            d = ep["decisions"][fl["decisionIndex"]]
            assert d["t"] / 1e6 <= fl["t"]
        for d in ep["decisions"]:                      # waterfall components rebuild the unrounded quote
            ed = d["edges"]
            if ed and "r_prime" in ed and d["desired_bid"] is not None:
                assert ed["r_prime"] == pytest.approx(ed["r"] - ed["soft"] + ed["alpha"])
                assert d["desired_bid"] <= ed["r_prime"] - ed["bid_edge"] + 1e-9


def test_page_is_self_contained_and_offline(site):
    out, _ = site
    for name in ("index.html", "app.js", "style.css"):
        body = (out / name).read_text()
        assert not re.search(r"https?://", body), f"{name} references the network"
    html = (out / "index.html").read_text()
    assert '<script src="data.js"></script>' in html and '<script src="app.js"></script>' in html
