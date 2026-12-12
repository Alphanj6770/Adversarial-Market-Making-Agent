"""Price-time matching, exact transfers including the fee account, and replay determinism."""
from aegismm.config import Config
from aegismm.domain import BUY, SELL, Instrument
from aegismm.evaluation.replay import replay_log
from aegismm.sim.book import Book, VenueLedger
from aegismm.sim.exchange import Exchange
from aegismm.sim.kernel import Kernel, Recorder, RngStreams
from aegismm.config import LatencyCfg

INST = Instrument(maker_fee_sub=10, taker_fee_sub=20)


def make():
    return Book(INST), VenueLedger(INST)


def test_fifo_partial_sweep_and_cancel():
    b, led = make()
    b.limit(1, 1, SELL, 101, 2)      # maker A first at 101
    b.limit(2, 1, SELL, 101, 3)      # maker B second, same price
    b.limit(3, 1, SELL, 102, 5)
    ok, _, fills = b.ioc(9, 1, BUY, 4, None)   # sweeps A(2) then B(2 of 3)
    assert ok
    assert [(f.maker.owner, f.qty, f.price) for f in fills] == [(1, 2, 101), (2, 2, 101)]
    for f in fills:
        led.apply(f)
    assert b.level_size(101) == 1 and b.best_ask() == 101
    # cancel the rest of B; its cumulative fill is reported
    assert b.cancel(2, 1) == (True, 2)
    assert b.best_ask() == 102
    # cancelling a fully filled order reports not-live with its fill count
    assert b.cancel(1, 1) == (False, 2)
    # exact money: taker bought 4 at 101 with 0.20 tick/lot taker fee; makers paid 0.10/lot
    assert led.cash[9] == -(4 * 101 * 100) - 4 * 20
    assert led.cash[1] == 2 * 101 * 100 - 2 * 10
    assert led.cash[2] == 2 * 101 * 100 - 2 * 10
    assert led.fee_account == 4 * 20 + 4 * 10
    assert led.conserved()


def test_marketable_walks_levels_and_partial_last_level():
    b, led = make()
    b.limit(1, 1, BUY, 99, 1)
    b.limit(1, 2, BUY, 98, 3)
    _, _, fills = b.ioc(9, 1, SELL, 3, None)
    assert [(f.price, f.qty) for f in fills] == [(99, 1), (98, 2)]
    assert b.level_size(98) == 1
    for f in fills:
        led.apply(f)
    assert led.inv[9] == -3 and led.conserved()


def test_post_only_rejects_cross_and_duplicate_ids():
    b, _ = make()
    b.limit(1, 1, SELL, 101, 1)
    ok, reason, _ = b.limit(2, 1, BUY, 101, 1, post_only=True)
    assert not ok and reason == "would_cross"
    ok, reason, _ = b.limit(1, 1, SELL, 105, 1)
    assert not ok and reason == "duplicate_id"


def test_rebate_is_negative_fee():
    inst = Instrument(maker_fee_sub=-5, taker_fee_sub=20)
    b, led = Book(inst), VenueLedger(inst)
    b.limit(1, 1, SELL, 100, 1)
    for f in b.ioc(2, 1, BUY, 1, None)[2]:
        led.apply(f)
    assert led.cash[1] == 100 * 100 + 5 and led.fee_account == 15 and led.conserved()


def test_replay_hash_identical(tmp_path):
    def run(path):
        k = Kernel()
        rec = Recorder(str(path))
        ex = Exchange(k, INST, RngStreams(1), LatencyCfg(), rec)
        ex.submit(1, 1, SELL, 101, 2, True, 0)
        ex.submit(2, 1, SELL, 101, 3, True, 1)
        ex.ioc(9, 1, BUY, 4, None, 2)
        ex.cancel(2, 1, 3)
        rec.emit("end", {str(o): v for o, v in sorted(ex.ledger.cash.items())},
                 {str(o): v for o, v in sorted(ex.ledger.inv.items())}, ex.ledger.fee_account, ex.book.state_digest())
        rec.close()
        return rec.digest

    d1, d2 = run(tmp_path / "a.jsonl"), run(tmp_path / "b.jsonl")
    assert d1 == d2
    rep = replay_log(tmp_path / "a.jsonl", Config(), d1)
    assert rep["ok"], rep["errors"]
    assert rep["fills"] == 2


def test_clone_behaves_like_a_deep_copy_and_is_independent():
    import copy
    import random
    from aegismm.domain import BUY, SELL, Instrument
    from aegismm.sim.book import Book
    for seed in range(30):
        r, b = random.Random(seed), Book(Instrument())
        def act(bk, r):
            owner, side = r.randint(1, 4), r.choice((BUY, SELL))
            k = r.random()
            if k < 0.6:
                return bk.limit(owner, r.randint(1, 400), side, 1000 - side * r.randint(-1, 4), r.randint(1, 5), r.random() < 0.8)[:2]
            if k < 0.8:
                return bk.ioc(owner, r.randint(401, 600), side, r.randint(1, 9), None)[:2]
            return bk.cancel(owner, r.randint(1, 400))
        for _ in range(200):
            act(b, r)
        before, deep, fast = b.state_digest(), copy.deepcopy(b), b.clone()
        r1, r2 = random.Random(seed + 99), random.Random(seed + 99)
        for _ in range(200):
            assert act(deep, r1) == act(fast, r2)
            assert deep.depth(3) == fast.depth(3) and deep.state_digest() == fast.state_digest()
        assert b.state_digest() == before
