"""Tests for the static Inspector episode exporter CLI command."""
import json

from aegismm.cli import main


def test_export_cli_writes_verified_episode_bundle(tmp_path):
    out_dir = tmp_path / "ep-trend-1001"
    rc = main(["export", "trend", "1001", "--policy", "s3", "--episode-s", "60", "--out", str(out_dir)])
    assert rc == 0

    expected = {"manifest.json", "events.jsonl", "decisions.jsonl", "series.json", "fills.json", "quotes.json", "episode.json"}
    assert expected.issubset({p.name for p in out_dir.iterdir()})

    ep = json.loads((out_dir / "episode.json").read_text())
    series = json.loads((out_dir / "series.json").read_text())
    fills = json.loads((out_dir / "fills.json").read_text())
    quotes = json.loads((out_dir / "quotes.json").read_text())
    decisions = [json.loads(line) for line in (out_dir / "decisions.jsonl").read_text().splitlines() if line.strip()]

    assert ep["regime"] == "trend"
    assert ep["seed"] == 1001
    assert ep["policy"] == "s3"
    assert ep["durationSec"] == 60.0
    assert ep["replayOk"] is True
    assert ep["hardViolations"] == 0
    assert "hiddenFundamental" in ep and len(ep["hiddenFundamental"]["F"]) == len(ep["hiddenFundamental"]["t"])

    assert len(series["t"]) == 59
    assert all(len(series[k]) == len(series["t"]) for k in ("mid", "equity", "inventory", "bothLive", "eligible", "regime"))
    assert series["eligible"][-1] is False  # final_cancel_s = 3.0s -> t=59s is ineligible

    attr = fills["attribution"]
    reconstructed = attr["execution"] + attr["fees"] + attr["revaluation"] + attr.get("firstMark", 0.0)
    assert abs(attr["wealth"] - reconstructed) < 1e-9
    assert abs(attr["residual"]) < 1e-9

    assert len(fills["fills"]) > 0
    for fl in fills["fills"]:
        idx = fl["decisionIndex"]
        assert 0 <= idx < len(decisions)
        assert "SubmitOrder" in decisions[idx]["acts"]
        assert set(fl["markout"].keys()) == {"1", "5", "10"}

    assert len(quotes["quotes"]) > 0
    for q in quotes["quotes"]:
        assert 0.0 <= q["t0"] <= q["t1"] <= 60.0
        assert q["outcome"] in ("filled", "cancelled", "open")


def test_export_links_every_fill_to_the_decision_that_sent_its_order(tmp_path):
    out_dir = tmp_path / "ep"
    assert main(["export", "burst", "7", "--episode-s", "60", "--out", str(out_dir)]) == 0
    fills = json.loads((out_dir / "fills.json").read_text())["fills"]
    decisions = [json.loads(l) for l in (out_dir / "decisions.jsonl").read_text().splitlines() if l.strip()]
    for fl in fills:
        d = decisions[fl["decisionIndex"]]
        assert d["t"] / 1_000_000 <= fl["t"]                    # the order was sent before it filled


def test_export_refuses_silent_s4_fallback_overwrite_and_policy_mismatch(tmp_path):
    assert main(["export", "trend", "1", "--policy", "s4", "--episode-s", "20", "--out", str(tmp_path / "a")]) == 2
    out_dir = tmp_path / "b"
    assert main(["export", "trend", "1", "--episode-s", "20", "--out", str(out_dir)]) == 0
    assert main(["export", "trend", "1", "--episode-s", "20", "--out", str(out_dir)]) == 2          # non-empty
    assert main(["export", "trend", "1", "--episode-s", "20", "--out", str(out_dir), "--force"]) == 0


def test_export_with_bundle_uses_the_bundle_policy(tmp_path):
    import dataclasses
    from aegismm.agent.bundle import build_bundle, save_bundle
    from aegismm.config import Config
    cfg = Config()
    raw = build_bundle("s3_alpha", dataclasses.replace(cfg.agent, policy="s3_alpha", w=0.0, beta=(0.4, 0.0, 0.0)),
                       cfg.instrument, None, {"beta": [0.4, 0, 0]}, {"train": [1]}, {}, {})
    b = tmp_path / "b.json"
    save_bundle(raw, b)
    out_dir = tmp_path / "c"
    assert main(["export", "trend", "1", "--episode-s", "20", "--bundle", str(b), "--out", str(out_dir)]) == 0
    assert json.loads((out_dir / "episode.json").read_text())["policy"] == "s3_alpha"
    assert main(["export", "trend", "1", "--episode-s", "20", "--bundle", str(b), "--policy", "s2",
                 "--out", str(tmp_path / "d")]) == 2
