"""P0-4: validation, duplicate IOC, atomic self-trade prevention (differential matcher added in 2B)."""
import pytest

from aegismm.domain import BUY, SELL, Instrument
from aegismm.sim.book import Book, VenueLedger

INST = Instrument()


def test_duplicate_ioc_id_does_not_execute_twice():
    b = Book(INST)
    b.limit(1, 1, SELL, 101, 5)
    assert b.ioc(9, 1, BUY, 1, None)[0]
    ok, reason, fills = b.ioc(9, 1, BUY, 1, None)
    assert not ok and not fills


@pytest.mark.parametrize("args", [
    (2, 1, 0, 100, 1),          # invalid side
    (2, 1, 1, 100, True),       # bool quantity
    (2, 1, 1, 100.5, 1),        # float price
    (2, 1, 1, 100, 1.0),        # float quantity
    (2, 1, 1, 0, 1),            # below band
    (2, 1, 1, 10**9, 1),        # above band
])
def test_invalid_orders_are_rejected_not_raised(args):
    b = Book(INST)
    ok, reason, fills = b.limit(*args)
    assert not ok and not fills and not b.orders


def test_self_cross_after_other_fill_is_atomic_and_prevented():
    b, led = Book(INST), VenueLedger(INST)
    b.limit(1, 1, SELL, 101, 1)          # someone else first in the queue
    b.limit(9, 1, SELL, 101, 1)          # our own resting ask behind it
    ok, reason, fills = b.limit(9, 2, BUY, 101, 3, post_only=False)   # our buy sweeps; hits own ask second
    assert ok                                                          # must not raise after mutating
    for f in fills:
        led.apply(f)
    assert [f.maker.owner for f in fills] == [1]                       # trades with other, stops at own order
    assert led.conserved()
    assert b.level_size(101) == 1                                      # our own ask is untouched


# ---------------------------------------------------------------- differential test
import random


class RefBook:
    """Deliberately naive reference: flat lists, linear scans, independent cash arithmetic."""

    def __init__(self, inst):
        self.inst = inst
        self.live = []                    # dicts in arrival order
        self.seen = set()
        self.cash = {}
        self.inv = {}
        self.fees = 0
        self.seq = 0
        self.fills = []

    def _best(self, side):
        cand = [o for o in self.live if o["side"] == side]
        if not cand:
            return None
        return max(o["price"] for o in cand) if side == BUY else min(o["price"] for o in cand)

    def _run(self, owner, cid, side, limit, qty, rest, post_only):
        key = (owner, cid)
        if key in self.seen:
            return False, "duplicate_id", []
        self.seen.add(key)
        if post_only:
            ba, bb = self._best(SELL), self._best(BUY)
            if (side == BUY and ba is not None and limit >= ba) or (side == SELL and bb is not None and limit <= bb):
                return False, "would_cross", []
        rem, out, stp = qty, [], False
        while rem > 0 and not stp:
            opp = [o for o in self.live if o["side"] == -side]
            if side == BUY:
                opp = [o for o in opp if o["price"] <= limit]
                opp.sort(key=lambda o: (o["price"], o["seq"]))
            else:
                opp = [o for o in opp if o["price"] >= limit]
                opp.sort(key=lambda o: (-o["price"], o["seq"]))
            if not opp:
                break
            m = opp[0]
            if m["owner"] == owner:
                stp = True
                break
            n = min(rem, m["rem"])
            m["rem"] -= n
            rem -= n
            out.append((m["price"], n, m["owner"], m["cid"]))
            sub = self.inst.subticks
            buyer, seller = (owner, m["owner"]) if side == BUY else (m["owner"], owner)
            bf = self.inst.taker_fee_sub * n if side == BUY else self.inst.maker_fee_sub * n
            sf = self.inst.maker_fee_sub * n if side == BUY else self.inst.taker_fee_sub * n
            self.cash[buyer] = self.cash.get(buyer, 0) - m["price"] * n * sub - bf
            self.cash[seller] = self.cash.get(seller, 0) + m["price"] * n * sub - sf
            self.inv[buyer] = self.inv.get(buyer, 0) + n
            self.inv[seller] = self.inv.get(seller, 0) - n
            self.fees += bf + sf
            self.live = [o for o in self.live if o["rem"] > 0]
        if rest and rem > 0 and not stp:
            self.seq += 1
            self.live.append({"owner": owner, "cid": cid, "side": side, "price": limit, "rem": rem, "seq": self.seq})
        return True, "stp" if stp else "", out

    def limit(self, owner, cid, side, price, qty, post_only=True):
        return self._run(owner, cid, side, price, qty, True, post_only)

    def ioc(self, owner, cid, side, qty, price):
        lim = price if price is not None else (10**6 if side == BUY else 1)
        return self._run(owner, cid, side, lim, qty, False, False)

    def cancel(self, owner, cid):
        for o in self.live:
            if (o["owner"], o["cid"]) == (owner, cid):
                self.live.remove(o)
                return True
        return False

    def snapshot(self):
        return sorted((o["price"], o["seq"], o["owner"], o["cid"], o["side"], o["rem"]) for o in self.live)


@pytest.mark.parametrize("seed", range(25))
def test_matches_reference_book_on_random_sequences(seed):
    rng = random.Random(seed)
    b, led, ref = Book(INST), VenueLedger(INST), RefBook(INST)
    cids = {o: 0 for o in range(1, 6)}
    for step in range(400):
        owner = rng.randint(1, 5)
        op = rng.choice(("limit", "limit", "limit", "ioc", "cancel"))
        px = rng.randint(95, 105)
        side = rng.choice((BUY, SELL))
        qty = rng.randint(1, 4)
        if op == "cancel":
            if not cids[owner]:
                continue
            cid = rng.randint(1, cids[owner])
            got = b.cancel(owner, cid)[0]
            want = ref.cancel(owner, cid)
            assert got == want, (seed, step)
        else:
            cids[owner] += 1
            cid = cids[owner]
            if op == "limit":
                po = rng.random() < 0.5
                ok, reason, fills = b.limit(owner, cid, side, px, qty, po)
                rok, rreason, rfills = ref.limit(owner, cid, side, px, qty, po)
            else:
                lim = px if rng.random() < 0.7 else None
                ok, reason, fills = b.ioc(owner, cid, side, qty, lim)
                rok, rreason, rfills = ref.ioc(owner, cid, side, qty, lim)
            assert (ok, reason) == (rok, rreason), (seed, step)
            for f in fills:
                led.apply(f)
            assert [(f.price, f.qty, f.maker.owner, f.maker.cid) for f in fills] == rfills, (seed, step)
        # resting orders agree in price-time order, and so does the ledger
        got_live = sorted((o.price, 0, o.owner, o.cid, o.side, o.rem)
                          for lvl in b.levels.values() for o in lvl if o.live)
        want_live = sorted((p, 0, ow, c, sd, r) for p, _, ow, c, sd, r in ref.snapshot())
        assert got_live == want_live, (seed, step)
        assert {k: v for k, v in led.cash.items() if v} == {k: v for k, v in ref.cash.items() if v}
        assert led.fee_account == ref.fees and led.conserved()
        bb, ba = b.best_bid(), b.best_ask()
        assert bb is None or ba is None or bb < ba
