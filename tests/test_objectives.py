"""evaluation/objectives.py: hand-calculated scores, the corner argument, refusals, and the published evidence."""
import gzip
import json
import math
import random
from pathlib import Path

import pytest

from aegismm.cli import main
from aegismm.evaluation import objectives as ob
from aegismm.quant.tail import fractional_es

ROOT = Path(__file__).resolve().parents[1]


def row(policy, seed, x, y=0.0, inv=1.0, dd=1.0, regime="a", rival="r", seat=0):
    return {"panel": "p", "policy": policy, "regime": regime, "rival": rival, "seat": seat, "seed": seed, "pnl_sub": round(x * 100),
            "rival_pnl_sub": None if y is None else round(y * 100), "int_q2": inv * inv * ob.SESSION_S, "max_dd": dd}


def panel(**xs):
    return ob.Panel("p", "h", [row(n, s, x, 5.0) for n, v in xs.items() for s, x in enumerate(v)])


def test_one_market_three_winners():
    """Profit prefers r, points prefer w, Sharpe and the tail prefer s: no policy is best under every score."""
    p = panel(h=[4, 4, 4, 4, 4, 4, 4, 4, 4, 5], r=[30, 30] + [1] * 8, w=[6] * 9 + [-14], s=[3, 4.9] * 5)
    v = p.point()
    assert [v[n]["profit"] for n in "rws"] == pytest.approx([6.8, 4.0, 3.95])
    assert [v[n]["points"] for n in "rws"] == pytest.approx([0.2, 0.9, 0.0])
    assert v["w"]["volatility"] == pytest.approx(math.sqrt(400 - 40) / 3) and v["s"]["volatility"] == pytest.approx(0.95 * math.sqrt(10 / 9))
    sharpe = {n: v[n]["profit"] / v[n]["volatility"] for n in "rws"}
    assert max(sharpe, key=sharpe.get) == "s" and v["w"]["tail"] == pytest.approx(14) and v["s"]["tail"] == pytest.approx(-3)


def test_gain_break_even_and_ratio_at_full_share():
    h, b = {"profit": 100.0, "volatility": 50.0}, {"profit": 110.0, "volatility": 60.0}
    assert ob.gain(h, b, "volatility", 0) == pytest.approx(10) and ob.gain(h, b, "volatility", 0.5) == pytest.approx(0)
    assert ob.break_even(h, b, "volatility") == ("below", pytest.approx(0.5)) and ob.break_even(b, h, "volatility")[0] == "above"
    assert ob.break_even(h, {"profit": 110.0, "volatility": 50.0}, "volatility") == ("always", None)
    assert ob.break_even(h, {"profit": 90.0, "volatility": 50.0}, "volatility") == ("never", None) and ob.break_even(h, h, "volatility")[0] == "tie"
    rng = random.Random(1)
    for _ in range(200):                                                # theta = 1 ranks by profit per unit of risk
        h, b = ({"profit": rng.uniform(1, 9), "volatility": rng.uniform(1, 9)} for _ in "hb")
        assert (ob.gain(h, b, "volatility", 1) > 0) == (b["profit"] / b["volatility"] > h["profit"] / h["volatility"])


def test_corners_bound_every_mix_of_penalties():
    rng = random.Random(2)
    for _ in range(50):
        s = {n: {"profit": rng.uniform(50, 100), **{k: rng.uniform(1, 9) for k in ob.RISKS}} for n in "habc"}
        worst = ob.regrets(s, "h", 0.8, ob.RISKS)
        for _ in range(40):
            w = [rng.expovariate(1) for _ in range(5)]
            th = [0.8 * x / sum(w) for x in w[:4]]                      # shares that add up to less than 0.8
            j = {n: b["profit"] - sum(t * s["h"]["profit"] * b[k] / s["h"][k] for t, k in zip(th, ob.RISKS)) for n, b in s.items()}
            assert all(max(j.values()) - j[n] <= worst[n] + 1e-9 for n in s)


def test_points_in_ticks_is_the_gift_that_matches_them():
    v = panel(h=[1, 2, 3, 9], b=[6, 6, 1, 9]).point()                    # rival always 5: margins of h -4 -3 -2 +4, points .25 and .75
    assert (v["h"]["points"], v["b"]["points"], v["h"]["points_ticks"]) == (0.25, 0.75, 0)
    assert v["b"]["points_ticks"] == pytest.approx(3 + 4)                 # three wins need a gift of 3; one win survives a gift of -4


def test_resampled_tail_and_sd_equal_the_plain_formulas():
    rng = random.Random(3)
    p = ob.Panel("p", "h", [row("h", s, rng.gauss(5, 20), regime=g) for s in range(7) for g in "abc"])
    for _ in range(20):
        c = [0] * 7
        for i in rng.choices(range(7), k=7):
            c[i] += 1
        xs = [r["pnl_sub"] / 100 for r in p.rows for _ in range(c[r["seed"]])]
        got, mu = p.at(c)["h"], math.fsum(xs) / len(xs)
        assert got["tail"] == pytest.approx(-fractional_es(xs, 0.05)) and got["volatility"] == pytest.approx(math.sqrt(sum((x - mu) ** 2 for x in xs) / (len(xs) - 1)))


def test_tolerance_moves_the_best_cells_to_the_worst():
    assert ob.tolerance({1: 3.0, 2: 1.0}) is None and ob.tolerance({1: -3.0, 2: 1.0}) == 0.0
    assert ob.tolerance({1: 3.0, 2: -1.0}) == pytest.approx(0.25)         # mean 1; moving a quarter costs 0.25 * 4


def test_refuses_unpaired_or_impossible_evidence(tmp_path):
    good = [row(n, s, 1.0) for n in "hb" for s in (1, 2)]
    for bad in (good[:-1], good + good[:1], [r for r in good if r["seed"] == 1], [r for r in good if r["policy"] == "b"], good + [row("b", 2, 1.0, seat=1)]):
        with pytest.raises(ob.ObjectiveError):
            ob.Panel("p", "h", bad)
    f = tmp_path / "r.gz"
    f.write_bytes(gzip.compress((",".join(ob.COLUMNS) + "\np,h,a,r,0,1,5,5,nan,1\n").encode()))
    with pytest.raises(ob.ObjectiveError):
        ob.read_rows(f)
    with pytest.raises(ob.ObjectiveError, match="pinned"):
        ob.read_rows(f, "0" * 64)


def test_no_price_where_the_incumbent_has_no_risk():
    p = panel(h=[1, 2, 3, 4], b=[2, 3, 4, 5])                            # nobody loses money, so a tail price means nothing
    r = ob.analyse(p, p.resamples(50))["b"]["risks"]["tail"]
    assert r["status"].startswith("no price") and r["change"] == pytest.approx(-1) and "share" not in r
    with pytest.raises(ob.ObjectiveError):
        ob.gain(p.point()["h"], p.point()["b"], "tail", 0.5)


@pytest.mark.parametrize("price", ["foo=1", "inventory=-1", "inventory=nan", "inventory", "inventory=inf", "inventory=__import__('os')"])
def test_command_refuses_bad_prices(price, monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    assert main(["objectives", "--draws", "5", "--price", price]) == 2 and "objectives:" in capsys.readouterr().err


# ------------------------------------------------------------------ published evidence
def test_published_report_follows_from_the_pinned_rows():
    rows, rep = ob.evidence(ROOT), json.loads((ROOT / "results/objectives/report.json").read_text())
    assert len(rows) == 21_792 and json.loads(json.dumps(ob.report(rows))) == rep


def test_rows_agree_with_the_sealed_studies():
    rows, rep = ob.evidence(ROOT), json.loads((ROOT / "results/objectives/report.json").read_text())["panels"]
    old = json.loads((ROOT / "results/check4/v1/develop_decision.json").read_text())["arms"]
    for short, name in (("C", "c4_quantile"), ("M", "handoff_m"), ("MP", "handoff_mp"), ("A", "s4_tuned"), ("B", "s2_fee")):
        for part in ("core", "nominal", "stress"):
            m, v = old[short]["measure"][part], rep[f"check4_{part}"]["values"]
            assert v[name]["profit"] == pytest.approx(m["own"]) and v["s5h"]["profit"] == pytest.approx(m["own_inc"]) and -v[name]["tail"] == pytest.approx(m["es_fractional"])
    ranking = json.loads((ROOT / "results/phase4/main/report.json").read_text())["competition"]["ranking"]
    for sealed, name in (("p4", "c4_quantile"), ("s5h", "s5h"), ("s6r", "s6r"), ("s4_tuned", "s4_tuned"), ("s7", "s7"), ("s2_fee", "s2_fee")):
        mine = [r for r in rows if r["panel"] == "phase4_match" and r["policy"] == name and r["rival"] != sealed]      # that table leaves out self-play
        r = next(x for x in ranking if x["policy"] == sealed)
        assert sum(x["pnl_sub"] for x in mine) / len(mine) / 100 == pytest.approx(r["mean_wealth"])
