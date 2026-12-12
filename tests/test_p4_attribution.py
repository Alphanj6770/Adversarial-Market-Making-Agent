"""M2.1: counterparty attribution reconciles to terminal wealth, and no decision can see it."""
import ast
import dataclasses
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest

from aegismm.adapters.tournament_mock import run_stream
from aegismm.agent.engine import AgentEngine
from aegismm.agent.policies import make_policy
from aegismm.agent.research import RefillResponder, S4Variant, Variant
from aegismm.domain import BUY, SELL, Instrument
from aegismm.evaluation import attribution as att
from aegismm.evaluation.runner import BOT_OWNER0, EpisodeSession, run_episode, stable_seed
from aegismm.evaluation.scoring import liquidate
from aegismm.sim.book import Book
from aegismm.sim.participants import INFORMED_OWNER, NOISE_OWNER
from rl_helpers import CFG, SEED, child_bot, spec, bot

ROOT = Path(__file__).resolve().parents[1]
ME = BOT_OWNER0
S = 1_000_000


def fake(fills, path, T=100 * S, inst=Instrument(), mids=((0, 100.0),), owners=None):
    """fills: (t, side, price, qty, fee_sub, maker). path: [(t, F)] piecewise constant."""
    def f_at(t, lag=0):
        return [F for s, F in path if s <= t][-1]
    rows, trace, cash, inv = [], att.VenueTrace(), 0, 0
    for i, (t, d, p, v, fee, maker) in enumerate(fills, 1):
        rows.append((t, d, p, v, fee, maker, i, i, sum(1 for m, _ in mids if m <= t)))
        other = (owners or {}).get(i, NOISE_OWNER)
        trace.fills[i] = (ME, i, other, 1000 + i) if maker else (other, 1000 + i, ME, i)
        cash -= d * p * v * inst.subticks + fee
        inv += d * v
    ex = SimpleNamespace(inst=inst, fills_by_owner={ME: rows}, mid_ts=[m[0] for m in mids], mid_val=[m[1] for m in mids],
                         ledger=SimpleNamespace(cash={ME: cash}, inv={ME: inv}))
    cfg = SimpleNamespace(sim=SimpleNamespace(initial_cash_sub=0))
    return SimpleNamespace(plan=SimpleNamespace(f_at=f_at), ex=ex, T=T, cfg=cfg), trace, cash, inv


def book_with(side, price, qty, inst=Instrument()):
    b = Book(inst)
    if qty:
        b.limit(7, 1, side, price, qty)
    return b


def settle(fills, path, book_side, book_px, book_qty, inst=Instrument(), ref=100.0, stress=10.0, **kw):
    s, tr, cash, inv = fake(fills, path, inst=inst, **kw)
    liq = liquidate(book_with(book_side, book_px, book_qty, inst), ME, cash, inv, inst, ref, stress)
    rows = att.fill_rows(s, ME, tr)
    return rows, att.reconcile(s, ME, rows, liq.terminal_pnl_sub), cash, liq


# ---------------------------------------------------------------- the hand fixture and its variations
PATH = [(0, 100.0), (2 * S, 101.0)]


def test_hand_fixture_long():
    fills = [(1 * S, BUY, 99, 2, 20, True), (3 * S, SELL, 102, 1, 10, True)]
    rows, r, cash, _ = settle(fills, PATH, BUY, 100, 5)
    assert cash == -9630                                       # -96.3 ticks, after -198.2
    assert [x["edge"] for x in rows] == pytest.approx([1.8, 0.9])
    assert rows[0]["m1"] == pytest.approx(3.8)                 # F = 101 one second later
    assert r["revaluation"] == pytest.approx(2.0) and r["liquidation"] == pytest.approx(-1.2)
    assert r["pnl"] == 3.5 and abs(r["identity_error"]) < att.ABS_TOL


def test_short_inventory_is_the_mirror_image():
    fills = [(1 * S, SELL, 101, 2, 20, True), (3 * S, BUY, 98, 1, 10, True)]
    _, r, _, _ = settle(fills, [(0, 100.0), (2 * S, 99.0)], SELL, 100, 5)
    assert (r["edge"], r["revaluation"], r["liquidation"], r["pnl"]) == pytest.approx((2.7, 2.0, -1.2, 3.5))


def test_partial_fills_at_different_marks():
    fills = [(1 * S, BUY, 99, 1, 10, True), (3 * S, BUY, 99, 1, 10, True)]
    rows, r, _, _ = settle(fills, PATH, BUY, 100, 5)
    assert [x["edge"] for x in rows] == pytest.approx([0.9, 1.9])
    assert r["revaluation"] == pytest.approx(1.0) and r["pnl"] == pytest.approx(2 * 100 - 0.4 - 198.2)


@pytest.mark.parametrize("fee", [0, -5])
def test_zero_fee_and_rebate(fee):
    inst = Instrument(maker_fee_sub=fee)
    rows, r, _, _ = settle([(1 * S, BUY, 99, 2, 2 * fee, True)], [(0, 100.0)], BUY, 100, 5, inst)
    assert rows[0]["edge"] == pytest.approx(2 - 2 * fee / 100)
    assert abs(r["identity_error"]) < att.ABS_TOL


def test_inadequate_depth_charges_stress_to_the_liquidation_term():
    rows, r, _, liq = settle([(1 * S, BUY, 99, 3, 30, True)], [(0, 100.0)], BUY, 98, 1)
    assert liq.unliquidated == 2 and liq.stress_adj == 2 * (100 - 10)
    # one lot at 98 less 0.2 taker fee, two lots at 90, against a mark of 300
    assert r["liquidation"] == pytest.approx(98 - 0.2 + 180 - 300)
    assert abs(r["identity_error"]) < att.ABS_TOL


def test_missing_reference_is_unscorable_not_marked_to_F():
    s, tr, cash, inv = fake([(1 * S, BUY, 99, 1, 10, True)], [(0, 100.0)])
    with pytest.raises(ValueError):
        liquidate(book_with(BUY, 100, 5), ME, cash, inv, Instrument(), None, 10.0)


def test_marks_after_the_cutoff_are_absent_and_never_interpolated():
    fills = [(98 * S, BUY, 99, 1, 10, True)]
    s, tr, _, _ = fake(fills, [(0, 100.0)], mids=((0, 100.0), (98 * S + 1, None)))
    r = att.fill_rows(s, ME, tr)[0]
    assert r["m1"] is not None and r["m5"] is None             # the horizon passes T
    assert r["pm0.25"] is None and r["pub_edge"] is not None    # one-sided book at the horizon
    a = att.aggregate([r])
    assert a["m5_lots_noise"] == 0 and a["m1_lots_noise"] == 1 and a["pm0.25_lots"] == 0


def test_tampered_logs_are_rejected():
    s, tr, *_ = fake([(1 * S, BUY, 99, 1, 10, True)], [(0, 100.0)])
    rows = att.fill_rows(s, ME, tr)
    s.ex.ledger.cash[ME] += 1
    with pytest.raises(AssertionError):
        att.reconcile(s, ME, rows, 0)
    with pytest.raises(AssertionError):
        att.fill_rows(s, ME, att.VenueTrace())


def test_classes_and_volume_edge_split():
    fills = [(1 * S, BUY, 99, 1, 10, True), (2 * S, BUY, 101, 1, 10, True), (3 * S, SELL, 103, 1, 20, False)]
    s, tr, *_ = fake(fills, [(0, 100.0)], owners={1: NOISE_OWNER, 2: INFORMED_OWNER, 3: BOT_OWNER0 + 1})
    a = att.aggregate(att.fill_rows(s, ME, tr))
    assert (a["lots_noise"], a["lots_informed"], a["lots_rival"], a["taker_fills"]) == (1, 1, 1, 1)
    assert a["edge_informed"] == pytest.approx(-1.1) and a["edge_noise"] == pytest.approx(0.9)
    d = att.volume_edge_split(10, 5.0, 4, 4.0)
    assert d["volume"] + d["unit_edge"] == pytest.approx(d["total"]) == pytest.approx(-1.0)
    assert att.volume_edge_split(0, 0.0, 4, 4.0)["volume"] is None


def test_inventory_path_is_event_time_exact():
    rows = [{"t": 1 * S, "side": BUY, "qty": 2}, {"t": 3 * S, "side": SELL, "qty": 3}]
    assert att.inventory_path(rows, 10 * S) == {"int_q2": 4 * 2 + 1 * 7, "max_q_event": 2}


# ---------------------------------------------------------------- on the real exchange
def trace_episode(specs, regime="jump_reversal", seed=SEED, cfg=CFG):
    tr = att.VenueTrace()
    s = EpisodeSession(cfg, regime, seed, specs, sink=tr)
    s.k.run(s.T)
    return s, tr, s.finalize()


@pytest.mark.parametrize("regime", ["balanced", "jump_reversal", "queue_pressure"])
def test_wealth_identity_on_real_episodes(regime):
    s, tr, r = trace_episode([child_bot("s2_fee", "a"), child_bot("s4_joint", "b")], regime)
    for i, b in enumerate(r.bots):
        rows = att.fill_rows(s, ME + i, tr)
        rec = att.reconcile(s, ME + i, rows, b.pnl_sub)
        assert len(rows) == b.fills > 0 and abs(rec["identity_error"]) < att.ABS_TOL
        a = att.aggregate(rows)
        assert sum(a[f"lots_{c}"] for c in att.CLASSES) == b.volume
        assert sum(a[f"edge_{c}"] for c in att.CLASSES) == pytest.approx(rec["edge"])


def test_recorder_sink_changes_nothing():
    specs = [child_bot("s4_joint", "a")]
    plain = run_episode(CFG, "trend", SEED, specs)
    _, _, traced = trace_episode(specs, "trend")
    assert plain.digest == traced.digest and plain.bots[0].pnl_sub == traced.bots[0].pnl_sub


# ---------------------------------------------------------------- no path from hidden state to a decision
def imports(path):
    out = set()
    for n in ast.walk(ast.parse(path.read_text())):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            out |= {f"{n.module or ''}.{a.name}" for a in n.names} | {n.module or ""}
    return out


def test_agent_and_training_never_import_evaluation_attribution():
    for d in ("agent", "adapters", "rl", "sim"):
        for f in (ROOT / "src/aegismm" / d).glob("*.py"):
            bad = [m for m in imports(f) if "attribution" in m or "flow_sweep" in m or "p4_run" in m]
            assert not bad, f"{f}: {bad}"


def test_runtime_agent_does_not_depend_on_research_mathematics():
    for f in (ROOT / "src/aegismm/agent").glob("*.py"):
        if f.name != "research.py":
            assert not [m for m in imports(f) if "quant" in m or m.endswith("research")], f
    from aegismm.agent.policies import make_policy
    for name in ("improver", "refill_responder", "glft", "s4_variant", "sized_s2"):
        with pytest.raises(ValueError):
            make_policy(name)


def replay(sp, rec, cfg):
    policy = sp.factory() if sp.factory else make_policy(sp.cfg.policy, sp.fill_model, sp.allow_fallback, sp.rl)
    eng = AgentEngine(sp.cfg, cfg.instrument, policy, seed=stable_seed(SEED, sp.name), t_end_us=int(cfg.sim.episode_s * 1e6),
                      name=sp.name)
    return run_stream(eng, rec["events"], [t for t, _ in rec["decisions"]])


@pytest.mark.parametrize("which", ["s4_joint", "learned", "refill", "s4_variant"])
def test_decisions_are_a_function_of_delivered_messages_only(which):
    """The delivered stream holds no F and no owner, and replaying it through a fresh engine gives the same actions, so
    nothing the evaluation layer knows can reach a decision."""
    base = child_bot("s4_joint", "x")
    sp = {"s4_joint": base, "learned": bot(spec(), "x"),
          "refill": dataclasses.replace(base, factory=RefillResponder),
          "s4_variant": dataclasses.replace(base, factory=partial(S4Variant, base.cfg, base.fill_model,
                                                                  Variant(alpha="filter", rho=.1, u=.5, prob="refill", b=.5)))}[which]
    tap, tr = {}, att.VenueTrace()
    s = EpisodeSession(CFG, "jump_reversal", SEED, [sp], tap=tap, sink=tr)
    s.k.run(s.T)
    rec = tap["x"]
    s.finalize()
    names = {f for _, e in rec["events"] for f in type(e).__dataclass_fields__}
    assert not names & {"owner", "maker", "taker", "F", "informed", "counterparty"}
    got = replay(sp, rec, CFG)
    assert got == [a for _, a in rec["decisions"]] and any(got)
