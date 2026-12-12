"""Price-time (FIFO) limit order book and the venue's exact ledger."""
from __future__ import annotations

import heapq
from collections import defaultdict, deque
from dataclasses import dataclass

from ..domain import BUY, SELL, Instrument


class Order:
    __slots__ = ("owner", "cid", "side", "price", "qty", "rem", "live")

    def __init__(self, owner: int, cid: int, side: int, price: int, qty: int) -> None:
        self.owner = owner
        self.cid = cid
        self.side = side
        self.price = price
        self.qty = qty
        self.rem = qty
        self.live = False


@dataclass(frozen=True, slots=True)
class Fill:
    fill_id: int
    price: int
    qty: int
    maker: Order
    taker_owner: int
    taker_cid: int
    taker_side: int
    maker_fee_sub: int
    taker_fee_sub: int


class VenueLedger:
    """Exact integer cash (subticks) and inventory per owner plus the exchange fee account.
    Conservation: sum(cash) + fee_account == 0 and sum(inventory) == 0 at all times."""

    def __init__(self, inst: Instrument) -> None:
        self.inst = inst
        self.cash: dict[int, int] = defaultdict(int)
        self.inv: dict[int, int] = defaultdict(int)
        self.fee_account = 0

    def apply(self, f: Fill) -> None:
        sub = self.inst.subticks
        notional = f.price * f.qty * sub
        buyer, seller = (f.taker_owner, f.maker.owner) if f.taker_side == BUY else (f.maker.owner, f.taker_owner)
        b_fee = f.taker_fee_sub if f.taker_side == BUY else f.maker_fee_sub
        s_fee = f.maker_fee_sub if f.taker_side == BUY else f.taker_fee_sub
        self.cash[buyer] -= notional + b_fee
        self.cash[seller] += notional - s_fee
        self.inv[buyer] += f.qty
        self.inv[seller] -= f.qty
        self.fee_account += b_fee + s_fee

    def conserved(self) -> bool:
        return sum(self.cash.values()) + self.fee_account == 0 and sum(self.inv.values()) == 0


class Book:
    def __init__(self, inst: Instrument) -> None:
        self.inst = inst
        self.levels: dict[int, deque] = {}       # price -> FIFO of orders (dead ones skipped)
        self.size: dict[int, int] = {}           # price -> live remaining
        self.side_prices = {BUY: {}, SELL: {}}   # price -> None, per side (dict as ordered set)
        self._bid_heap: list[int] = []           # negated
        self._ask_heap: list[int] = []
        self.orders: dict[tuple[int, int], Order] = {}
        self.owner_live: dict[int, list[int]] = defaultdict(lambda: [0, 0])  # [bids, asks]
        self._fill_id = 0
        self._stp = False
        self._refused: set[tuple[int, int]] = set()      # a refused id is spent too (docs/PROTOCOL.md rules 3 and 6)

    # ------------------------------------------------------------ queries
    def best_bid(self) -> int | None:
        h = self._bid_heap
        while h and -h[0] not in self.side_prices[BUY]:
            heapq.heappop(h)
        return -h[0] if h else None

    def best_ask(self) -> int | None:
        h = self._ask_heap
        while h and h[0] not in self.side_prices[SELL]:
            heapq.heappop(h)
        return h[0] if h else None

    def depth(self, n: int = 3) -> tuple[tuple, tuple]:
        bids = heapq.nlargest(n, self.side_prices[BUY])
        asks = heapq.nsmallest(n, self.side_prices[SELL])
        return (tuple((p, self.size[p]) for p in bids), tuple((p, self.size[p]) for p in asks))

    def level_size(self, price: int) -> int:
        return self.size.get(price, 0)

    def owner_sides(self, owner: int) -> tuple[bool, bool]:
        c = self.owner_live.get(owner)
        return (bool(c and c[0] > 0), bool(c and c[1] > 0)) if c else (False, False)

    # ------------------------------------------------------------ commands
    def _validate(self, owner, cid, side, price, qty) -> str | None:
        """Strict typing: exact ints only (no bool/float), side in {+1,-1}, positive qty, price in band."""
        for v in (owner, cid, qty):
            if type(v) is not int:
                return "bad_order"
        if type(side) is not int or side not in (BUY, SELL):
            return "bad_side"
        if qty <= 0:
            return "bad_qty"
        if price is not None:
            if type(price) is not int or not (self.inst.price_min <= price <= self.inst.price_max):
                return "bad_price"
        return None

    def limit(self, owner: int, cid: int, side: int, price: int, qty: int, post_only: bool = True):
        """Returns (ok, reason, fills). Non-post-only orders may cross and rest the remainder.
        Self-trade prevention: matching stops at the first resting order of the same owner and the
        taker's remainder is cancelled (reason 'stp'); fills made before that point are returned."""
        bad = self._validate(owner, cid, side, price, qty)
        if bad or price is None:
            return self._refuse(owner, cid, bad or "bad_price")
        if (owner, cid) in self.orders or (owner, cid) in self._refused:
            return False, "duplicate_id", []
        ba, bb = self.best_ask(), self.best_bid()
        crosses = (side == BUY and ba is not None and price >= ba) or (side == SELL and bb is not None and price <= bb)
        if crosses and post_only:
            return self._refuse(owner, cid, "would_cross")
        o = Order(owner, cid, side, price, qty)
        self.orders[(owner, cid)] = o
        fills = self._match(o, price)
        if self._stp:
            self._stp = False
            return True, "stp", fills
        if o.rem > 0:
            self._rest(o)
        return True, "", fills

    def ioc(self, owner: int, cid: int, side: int, qty: int, limit_price: int | None = None):
        """Marketable order: walks depth, partially fills the last level, drops the remainder."""
        bad = self._validate(owner, cid, side, limit_price, qty)
        if bad:
            return self._refuse(owner, cid, bad)
        if (owner, cid) in self.orders or (owner, cid) in self._refused:
            return False, "duplicate_id", []
        o = Order(owner, cid, side, 0, qty)
        self.orders[(owner, cid)] = o
        lim = limit_price if limit_price is not None else (self.inst.price_max if side == BUY else self.inst.price_min)
        o.price = lim
        fills = self._match(o, lim)
        if self._stp:
            self._stp = False
            return True, "stp", fills
        return True, "", fills

    def cancel(self, owner: int, cid: int) -> tuple[bool, int]:
        o = self.orders.get((owner, cid))
        if o is None:
            return False, 0
        if not o.live:
            return False, o.qty - o.rem
        self._unrest(o)
        return True, o.qty - o.rem

    def cum_filled(self, owner: int, cid: int) -> int | None:
        o = self.orders.get((owner, cid))
        return None if o is None else o.qty - o.rem

    # ------------------------------------------------------------ internals
    def _refuse(self, owner, cid, reason: str):
        if type(owner) is int and type(cid) is int and (owner, cid) not in self.orders:
            self._refused.add((owner, cid))
        return False, reason, []

    def _rest(self, o: Order) -> None:
        p = o.price
        if p not in self.levels:
            self.levels[p] = deque()
            self.size[p] = 0
        if p not in self.side_prices[o.side]:
            self.side_prices[o.side][p] = None
            heapq.heappush(self._bid_heap if o.side == BUY else self._ask_heap, -p if o.side == BUY else p)
        self.levels[p].append(o)
        self.size[p] += o.rem
        o.live = True
        self.owner_live[o.owner][0 if o.side == BUY else 1] += 1

    def _unrest(self, o: Order) -> None:
        o.live = False
        self.owner_live[o.owner][0 if o.side == BUY else 1] -= 1
        self.size[o.price] -= o.rem
        self._maybe_drop_level(o.price, o.side)

    def _maybe_drop_level(self, p: int, side: int) -> None:
        if self.size.get(p, 0) <= 0:
            self.size.pop(p, None)
            self.levels.pop(p, None)
            self.side_prices[side].pop(p, None)

    def _match(self, taker: Order, limit: int) -> list[Fill]:
        fills: list[Fill] = []
        opp = SELL if taker.side == BUY else BUY
        while taker.rem > 0:
            best = self.best_ask() if taker.side == BUY else self.best_bid()
            if best is None or (taker.side == BUY and best > limit) or (taker.side == SELL and best < limit):
                break
            q = self.levels[best]
            while taker.rem > 0 and q:
                m = q[0]
                if not m.live:
                    q.popleft()
                    continue
                if m.owner == taker.owner:
                    taker.rem = 0          # cancel the taker's remainder; never trade with ourselves
                    self._stp = True
                    break
                n = min(taker.rem, m.rem)
                m.rem -= n
                taker.rem -= n
                self.size[best] -= n
                self._fill_id += 1
                fills.append(Fill(self._fill_id, best, n, m, taker.owner, taker.cid, taker.side,
                                  self.inst.maker_fee_sub * n, self.inst.taker_fee_sub * n))
                if m.rem == 0:
                    m.live = False
                    self.owner_live[m.owner][0 if m.side == BUY else 1] -= 1
                    q.popleft()
            self._maybe_drop_level(best, opp)
            if self._stp:
                break
        return fills

    def state_digest(self) -> str:
        """Canonical digest of every live order (price-time order within a level)."""
        import hashlib
        rows = []
        for p in sorted(self.levels):
            for o in self.levels[p]:
                if o.live:
                    rows.append((p, o.owner, o.cid, o.side, o.rem))
        return hashlib.sha256(repr(rows).encode()).hexdigest()[:16]

    def clone(self) -> "Book":
        """An independent book with the same future behaviour. Only live orders are copied: matching and cancelling never
        modify a dead order, so dead ones are shared (they are still needed for the duplicate-id check). Cost is
        O(live orders) plus one dict copy instead of a deep copy of the whole session."""
        b = Book(self.inst)
        b.orders = dict(self.orders)
        for p, q in self.levels.items():
            b.levels[p] = new = deque()
            for o in q:
                if o.live:
                    c = Order(o.owner, o.cid, o.side, o.price, o.qty)
                    c.rem, c.live = o.rem, True
                    b.orders[(o.owner, o.cid)] = c
                    new.append(c)
        b.size = dict(self.size)
        b.side_prices = {s: dict(d) for s, d in self.side_prices.items()}
        b._bid_heap, b._ask_heap = list(self._bid_heap), list(self._ask_heap)
        for k, v in self.owner_live.items():
            b.owner_live[k] = list(v)
        b._fill_id, b._stp, b._refused = self._fill_id, self._stp, set(self._refused)
        return b
