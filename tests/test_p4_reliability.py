"""Phase 4 reliability suite: normalized command traces against an independent matcher, crowded books, and full episodes
at ten times the load with injected faults. Uses the `load` seeds (490xxx) and nothing else."""
import dataclasses
import random

import pytest

from aegismm.config import load_config, with_sim
from aegismm.domain import BUY, SELL, Instrument
from aegismm.evaluation.p4_config import load
from aegismm.evaluation.replay import replay_log
from aegismm.evaluation.runner import run_episode
from aegismm.sim.book import Book, VenueLedger
from rl_helpers import ROOT
from test_reference_matcher import RefBook

P = load(load_config(ROOT / "configs/research-phase4.toml"))
SEEDS = P.seeds("load")
INST = Instrument()


# ---------------------------------------------------------------- differential harness
def step(b, led, ref, c):
    """One normalized command (kind, owner, cid, side, price, qty, post_only) on both books -> (production, reference)."""
    kind, owner, cid, side, px, qty, po = c
    if kind == "cancel":
        return b.cancel(owner, cid)[0], ref.cancel(owner, cid)
    if kind == "limit":
        ok, why, fills = b.limit(owner, cid, side, px, qty, po)
        want = ref.limit(owner, cid, side, px, qty, po)
    else:
        ok, why, fills = b.ioc(owner, cid, side, qty, px)
        want = ref.ioc(owner, cid, side, qty, px)
    for f in fills:
        led.apply(f)
    return (ok, why, [(f.price, f.qty, f.maker.owner, f.maker.cid) for f in fills]), want


def state(b, led):
    live = sorted((o.price, o.owner, o.cid, o.side, o.rem) for q in b.levels.values() for o in q if o.live)
    return live, {k: v for k, v in led.cash.items() if v}, {k: v for k, v in led.inv.items() if v}, led.fee_account


def ref_state(r):
    live = sorted((o["price"], o["owner"], o["cid"], o["side"], o["rem"]) for o in r.live)
    return live, {k: v for k, v in r.cash.items() if v}, {k: v for k, v in r.inv.items() if v}, r.fees


def divergence(cmds, book=Book):
    """Index of the first command after which replies, book, cash, inventory or fees differ; None when all agree."""
    b, led, ref = book(INST), VenueLedger(INST), RefBook(INST)
    for i, c in enumerate(cmds):
        got, want = step(b, led, ref, c)
        if got != want or state(b, led) != ref_state(ref) or not led.conserved():
            return i
    return None


def shrink(cmds, fails):
    """Shortest failing prefix, then repeated deletion of chunks while the failure stays (delta debugging)."""
    cmds = cmds[:fails(cmds) + 1]
    n = max(1, len(cmds) // 2)
    while n:
        i, cut = 0, False
        while i < len(cmds):
            t = cmds[:i] + cmds[i + n:]
            if t and fails(t) is not None:
                cmds, cut = t, True
            else:
                i += n
        n = n if cut else n // 2
    return cmds


def trace(seed, n, owners=12, lo=99, hi=102, qmax=6):
    """Crowded by construction: many owners, few prices, frequent cancels, some reused ids."""
    rng, cid, out = random.Random(seed), {}, []
    for _ in range(n):
        o = rng.randint(1, owners)
        kind = rng.choices(("limit", "ioc", "cancel"), (6, 2, 3))[0]
        if kind == "cancel" and o in cid:
            out.append(("cancel", o, rng.randint(1, cid[o]), 0, 0, 0, False))
            continue
        reuse = o in cid and rng.random() < 0.05
        cid[o] = cid.get(o, 0) + (not reuse)
        out.append(("ioc" if kind == "ioc" else "limit", o, cid[o], rng.choice((BUY, SELL)), rng.randint(lo, hi), rng.randint(1, qmax), rng.random() < 0.4))
    return out


@pytest.mark.parametrize("seed", SEEDS[:10])
def test_crowded_books_match_the_reference(seed):
    cmds = trace(seed, 2000)
    i = divergence(cmds)
    assert i is None, f"minimal failing trace: {shrink(cmds, divergence)}"


CASES = {
    "partial fill of the queue head, then its cancel in the same instant": [
        ("limit", 1, 1, SELL, 101, 5, True), ("limit", 2, 1, SELL, 101, 5, True), ("ioc", 3, 1, BUY, 101, 2, False), ("cancel", 1, 1, 0, 0, 0, False),
        ("ioc", 3, 2, BUY, 101, 1, False), ("cancel", 1, 1, 0, 0, 0, False)],
    "an id is spent by an immediate order that did not fill": [
        ("ioc", 1, 1, BUY, 101, 1, False), ("limit", 1, 1, BUY, 100, 1, True), ("cancel", 1, 1, 0, 0, 0, False), ("limit", 1, 2, BUY, 100, 1, True)],
    "self-trade stops a sweep after an external partial": [
        ("limit", 2, 1, SELL, 101, 1, True), ("limit", 1, 1, SELL, 101, 2, True), ("limit", 2, 2, SELL, 102, 1, True), ("limit", 1, 2, BUY, 102, 4, False)],
    "an id is spent by a refused order (found by the crowded traces, minimized by `shrink`)": [
        ("limit", 7, 9, BUY, 100, 2, False), ("limit", 11, 7, SELL, 99, 1, True), ("ioc", 11, 7, BUY, 101, 4, True), ("limit", 11, 7, BUY, 98, 1, True)],
    "empty and one-sided books": [
        ("ioc", 1, 1, BUY, 101, 1, False), ("cancel", 1, 1, 0, 0, 0, False), ("limit", 1, 2, SELL, 101, 1, True), ("ioc", 2, 1, SELL, 99, 1, False),
        ("ioc", 2, 2, BUY, 101, 5, False), ("ioc", 2, 3, BUY, 101, 5, False)],
    "post-only at the touch": [
        ("limit", 1, 1, SELL, 101, 1, True), ("limit", 2, 1, BUY, 101, 1, True), ("limit", 2, 2, BUY, 100, 1, True), ("limit", 1, 2, SELL, 100, 1, True)],
    "a sweep walks three levels and rests the remainder": [
        ("limit", 1, 1, SELL, 101, 1, True), ("limit", 2, 1, SELL, 102, 2, True), ("limit", 1, 2, SELL, 103, 1, True), ("limit", 3, 1, BUY, 103, 6, False),
        ("ioc", 1, 3, SELL, 103, 2, False), ("cancel", 3, 1, 0, 0, 0, False)],
}


@pytest.mark.parametrize("name", CASES)
def test_targeted_traces(name):
    assert divergence(CASES[name]) is None


def test_prices_at_the_edge_of_the_band_and_outside():
    b = Book(INST)
    lo, hi = INST.price_min, INST.price_max
    assert b.limit(1, 1, BUY, lo, 1)[0] and b.limit(2, 1, SELL, hi, 1)[0]
    for k, (side, px) in enumerate(((BUY, lo - 1), (SELL, hi + 1), (BUY, 2**80), (SELL, -(2**80))), 2):
        assert not b.limit(3, k, side, px, 1)[0]
    for k, q in enumerate((0, -1, True, 1.0), 10):
        assert not b.limit(3, k, BUY, lo, q)[0]
    ok, _, fills = b.limit(3, 99, BUY, hi, 2**80, post_only=False)              # sizes are exact integers, never floats
    assert ok and sum(f.qty for f in fills) == 1 and b.level_size(hi) == 2**80 - 1


def test_invalid_orders_spend_their_id_and_a_clone_remembers():
    b = Book(INST)
    assert b.limit(1, 1, BUY, INST.price_min - 1, 1)[1] == "bad_price" and b.ioc(1, 2, BUY, 0)[1] == "bad_qty"
    for book in (b, b.clone()):
        assert [book.limit(1, c, BUY, 100, 1)[1] for c in (1, 2)] == ["duplicate_id"] * 2
    assert b.limit(1, 3, BUY, 100, 1)[0] and b.limit(1, 3, BUY, 0, 1)[1] == "bad_price"      # a live id is not touched by a bad repeat
    assert b.cancel(1, 3) == (True, 0)


class LifoBook(Book):
    """A deliberately wrong matcher: new orders jump to the front of their queue."""

    def _rest(self, o):
        super()._rest(o)
        self.levels[o.price].rotate(1)


def test_the_harness_finds_and_minimizes_a_priority_bug():
    """If this failed, agreement in the tests above would prove nothing."""
    cmds, f = trace(SEEDS[0], 400), lambda c: divergence(c, LifoBook)
    assert f(cmds) is not None
    small = shrink(cmds, f)
    assert f(small) == len(small) - 1 and len(small) <= 3               # two resting orders and one that trades
    assert divergence(small) is None


# ---------------------------------------------------------------- full episodes under load and faults
def faults(cfg, **kw):
    return dataclasses.replace(cfg, latency=dataclasses.replace(cfg.latency, **kw))


LOAD = with_sim(P.cfg, load_factor=10.0, episode_s=60.0)
STORM = dict(jitter_ms=4.0, fill_dup_prob=0.3, drop_private_from_s=20.0, drop_private_to_s=23.0)


def healthy(r, b):
    assert b.hard_violations == 0 and b.gate_violations == 0 and b.violation_events == 0 and r.book_conserved
    assert b.invariant_checks > 0 and b.scorable and b.policy_stats.get("nonfinite_withdraw", 0) == 0


@pytest.mark.parametrize("policy,seed", [("s5h", SEEDS[10]), ("s4_tuned", SEEDS[11]), ("s6r", SEEDS[12])])
def test_ten_times_the_load_is_safe_and_replays(policy, seed, tmp_path):
    f = tmp_path / "e.jsonl"
    r = run_episode(LOAD, "queue_pressure", seed, [P.bots[policy]], record_path=str(f))
    b = r.bots[0]
    healthy(r, b)
    assert b.integrity_incidents == 0 and not b.counters.get("halted", 0) and b.clean_shutdown
    assert replay_log(f, LOAD, r.digest, require_digest=True)["ok"]


@pytest.mark.parametrize("policy,seed", [("s5h", SEEDS[13]), ("s4_tuned", SEEDS[14])])
def test_load_with_lost_duplicated_and_jittered_messages(policy, seed, tmp_path):
    """Three seconds of lost private messages, 30 % duplicate fills and jitter at 10x load. The engine must notice the gap,
    ask for a snapshot, never count a fill twice, and end with its ledger equal to the venue's."""
    cfg, f = faults(LOAD, **STORM), tmp_path / "e.jsonl"
    r = run_episode(cfg, "queue_pressure", seed, [P.bots[policy]], record_path=str(f), keep_engines=True)
    b = r.bots[0]
    healthy(r, b)
    assert b.counters.get("snapshots_requested", 0) >= 1
    assert b.counters.get("duplicate_private", 0) + b.counters.get("duplicate_fill", 0) >= 1
    assert replay_log(f, cfg, r.digest, require_digest=True)["ok"]
    assert b.engine.ledger.inventory == b.final_inv


def test_faulty_episodes_are_deterministic():
    cfg = faults(LOAD, **STORM)
    a, b = (run_episode(cfg, "burst", SEEDS[15], [P.bots["s5h"]]) for _ in range(2))
    assert (a.digest, a.bots[0].pnl_sub) == (b.digest, b.bots[0].pnl_sub)


def test_two_bots_under_load_keep_separate_ledgers():
    r = run_episode(LOAD, "thin", SEEDS[16], [P.bots["s5h"], P.bots["s4_tuned"]])
    for b in r.bots:
        healthy(r, b)
        assert b.integrity_incidents == 0
