"""Causal estimators: volatility, public-move alpha, and fill-conditioned adverse selection.

Everything here consumes only delivered events. Markout labels are resolved only after the
horizon has elapsed *and* a later book update has been delivered, so no label ever feeds a
decision before it is knowable.
"""
from __future__ import annotations

from collections import deque

from ..config import AgentCfg
from ..domain import BUY, BookUpdate, PublicTrade

BUCKETS = 2   # fill-conditioned loss buckets by quote distance: 0 = at/inside touch, 1 = deeper


def decay(dt_us: float, half_life_s: float) -> float:
    return 2.0 ** (-(dt_us / 1e6) / half_life_s)


def dist_bucket(dist: int) -> int:
    return 0 if dist <= 0 else 1


class Features:
    def __init__(self, cfg: AgentCfg) -> None:
        self.cfg = cfg
        self.bids: tuple = ()
        self.asks: tuple = ()
        self.book_ts: int | None = None
        self.book_recv: int | None = None
        self.mid_hist: deque = deque()      # (exchange ts, mid)
        self.alpha_hist: deque = deque()    # (exchange ts, alpha)
        # volatility V (tick^2 / s)
        self.V = cfg.v0
        self._vol_prev: float | None = None
        self._vol_t: int | None = None
        # flow features
        self._tv = [0.0, 0.0, 0]      # signed volume, volume, last ts
        self._ofi = [0.0, 0.0, 0]     # ofi sum, depth ema, last ts
        self._prev_top: tuple | None = None
        # fill-conditioned adverse drift: (side, bucket) -> [sum w e, sum w, last ts]
        self._adv: dict[tuple[int, int], list] = {}
        self.pending: deque = deque()   # (due, fill_ts, side, bucket)
        self.labelled = 0
        self.censored_stale = 0
        self.horizon_us = int(cfg.horizon_s * 1e6)
        self._keep_us = int((cfg.horizon_s + cfg.mark_max_age_s + 30.0) * 1e6)

    # ------------------------------------------------------------ ingestion
    def on_book(self, ev: BookUpdate, now: int) -> None:
        self.bids, self.asks, self.book_ts, self.book_recv = ev.bids, ev.asks, ev.ts, now
        self._update_ofi(ev)
        if self.bids and self.asks:
            mid = (self.bids[0][0] + self.asks[0][0]) / 2
            self.mid_hist.append((ev.ts, mid))
            self.alpha_hist.append((ev.ts, self.alpha()))
            cut = ev.ts - self._keep_us
            while self.mid_hist and self.mid_hist[0][0] < cut:
                self.mid_hist.popleft()
            while self.alpha_hist and self.alpha_hist[0][0] < cut:
                self.alpha_hist.popleft()
        self._resolve(ev.ts)

    def on_trade(self, ev: PublicTrade) -> None:
        d = decay(ev.ts - self._tv[2], self.cfg.imbalance_half_life_s)
        self._tv[0] = self._tv[0] * d + ev.aggressor * ev.qty
        self._tv[1] = self._tv[1] * d + ev.qty
        self._tv[2] = ev.ts

    def _update_ofi(self, ev: BookUpdate) -> None:
        if not (ev.bids and ev.asks):
            self._prev_top = None
            return
        b, bq, a, aq = ev.bids[0][0], ev.bids[0][1], ev.asks[0][0], ev.asks[0][1]
        p = self._prev_top
        d = decay(ev.ts - self._ofi[2], self.cfg.imbalance_half_life_s)
        e = 0.0
        if p is not None:
            pb, pbq, pa, paq = p
            e = (bq if b >= pb else 0) - (pbq if b <= pb else 0) - (aq if a <= pa else 0) + (paq if a >= pa else 0)
        self._ofi[0] = self._ofi[0] * d + e
        self._ofi[1] = self._ofi[1] * d + (bq + aq) * (1 - d) if self._ofi[1] else float(bq + aq)
        self._ofi[2] = ev.ts
        self._prev_top = (b, bq, a, aq)

    # ------------------------------------------------------------ state
    def fresh(self, now: int) -> bool:
        return (self.book_recv is not None and now - self.book_recv <= self.cfg.stale_ms * 1000
                and bool(self.bids) and bool(self.asks) and self.bids[0][0] < self.asks[0][0])

    @property
    def mid(self) -> float:
        return (self.bids[0][0] + self.asks[0][0]) / 2

    def wmid(self) -> float:
        b, B, a, A = self.bids[0][0], self.bids[0][1], self.asks[0][0], self.asks[0][1]
        return (a * B + b * A) / (B + A)

    def feature_vector(self) -> tuple[float, float, float]:
        tv = self._tv
        imb = tv[0] / tv[1] if tv[1] > 1e-9 else 0.0
        scale = self._ofi[1] if self._ofi[1] > 0 else 1.0
        ofi = max(-1.0, min(1.0, self._ofi[0] / scale))
        return (self.wmid() - self.mid, imb, ofi)

    def alpha(self) -> float:
        x = self.feature_vector()
        b = self.cfg.beta
        return b[0] * x[0] + b[1] * x[1] + b[2] * x[2]

    def observe_vol(self, now: int) -> None:
        """One observation per vol_dt on equally spaced fresh marks; gaps reset, never smear."""
        step = int(self.cfg.vol_dt_s * 1e6)
        if not self.fresh(now):
            self._vol_prev = None
            return
        if self._vol_t is not None and now - self._vol_t < step:
            return
        m = self.mid
        if self._vol_prev is not None and self._vol_t is not None and now - self._vol_t <= int(1.5 * step):
            dt = (now - self._vol_t) / 1e6
            rho = 2.0 ** (-dt / self.cfg.vol_half_life_s)
            self.V = rho * self.V + (1 - rho) * (m - self._vol_prev) ** 2 / dt
        self._vol_prev, self._vol_t = m, now

    # ------------------------------------------------------------ history lookups
    def _before(self, hist: deque, t: int, strict: bool):
        for ts, v in reversed(hist):
            if ts < t or (not strict and ts == t):
                return ts, v
        return None

    # ------------------------------------------------------------ fill-conditioned residual
    def register_fill(self, fill_ts: int, side: int, bucket: int) -> None:
        self.pending.append((fill_ts + self.horizon_us, fill_ts, side, bucket))

    def _resolve(self, ts_now: int) -> None:
        while self.pending and self.pending[0][0] < ts_now:
            due, fts, side, bucket = self.pending.popleft()
            m1 = self._before(self.mid_hist, due, strict=False)
            m0 = self._before(self.mid_hist, fts, strict=True)
            a0 = self._before(self.alpha_hist, fts, strict=True)
            if (m1 is None or m0 is None or a0 is None
                    or due - m1[0] > self.cfg.mark_max_age_s * 1e6
                    or fts - m0[0] > self.cfg.mark_max_age_s * 1e6):
                self.censored_stale += 1
                continue
            e = side * ((m1[1] - m0[1]) - a0[1])
            s = self._adv.setdefault((side, bucket), [0.0, 0.0, due])
            d = decay(due - s[2], self.cfg.recency_half_life_s)
            s[0], s[1], s[2] = s[0] * d + e, s[1] * d + 1.0, due
            self.labelled += 1

    def _sums(self, side: int, bucket: int | None, now: int) -> tuple[float, float]:
        keys = [(side, b) for b in range(BUCKETS)] if bucket is None else [(side, bucket)]
        S = W = 0.0
        for k in keys:
            s = self._adv.get(k)
            if s:
                d = decay(now - s[2], self.cfg.recency_half_life_s)
                S += s[0] * d
                W += s[1] * d
        return S, W

    def adverse_loss(self, side: int, dist: int | None, now: int, min_w: float = 3.0) -> float:
        """L_d = max(0, -sum(w e) / (n0 + sum w)) on comparable distances when the bucket has
        enough weight, otherwise pooled over distances. Clamped at L_cap."""
        bucket = None if dist is None else dist_bucket(dist)
        S, W = self._sums(side, bucket, now)
        if bucket is not None and W < min_w:
            S, W = self._sums(side, None, now)
        L = max(0.0, -S / (self.cfg.n0 + W))
        return min(L, self.cfg.L_cap)

    def open_labels(self) -> int:
        return len(self.pending)
