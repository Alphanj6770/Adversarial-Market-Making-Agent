"""Causal estimators: volatility, public-move alpha, and fill-conditioned adverse selection.

Label contract (Phase 2). At every decision t0 the engine freezes a `DecisionRec`: the delivered
feature vector x0, the observable reference m0, the forecast alpha0 and the feed epoch. Both the
forecast label y = m_H - m0 and the fill residual e = d [(m_H - m0) - alpha0] use that record, so
nothing is reconstructed later from a different information set. H = t0 + h. m_H is the last valid
two-sided mark at or before H, within `mark_max_age_s`; a label is finalized only once a *delivered*
book update has a venue timestamp past H, and is censored (counted, never guessed) when the mark is
missing, stale, invalid (one-sided book) or the feed had a gap since t0.
"""
from __future__ import annotations

import heapq
from collections import deque
from dataclasses import dataclass, field

from ..config import AgentCfg
from ..domain import BookUpdate, PublicTrade

BUCKETS = 2   # fill-conditioned loss buckets by quote distance: 0 = at/inside touch, 1 = deeper


def decay(dt_us: float, half_life_s: float) -> float:
    return 2.0 ** (-(dt_us / 1e6) / half_life_s)


def dist_bucket(dist: int) -> int:
    return 0 if dist <= 0 else 1


@dataclass
class DecisionRec:
    id: int
    t0: int
    due: int
    m0: float
    x0: tuple
    alpha0: float
    epoch: int
    book_seq: int
    dist: dict = field(default_factory=dict)   # side -> ticks behind the same-side touch at t0


class Features:
    def __init__(self, cfg: AgentCfg) -> None:
        self.cfg = cfg
        self.bids: tuple = ()
        self.asks: tuple = ()
        self.book_ts: int | None = None
        self.book_recv: int | None = None
        self.book_seq = 0
        self.trade_seq = 0
        self.epoch = 0
        self.mid_hist: deque = deque()      # (exchange ts, mid or None)
        self.V = cfg.v0
        self._vol_prev: float | None = None
        self._vol_t: int | None = None
        self._tv = [0.0, 0.0, 0]            # signed volume, volume, last ts
        self._ofi = [0.0, 0.0, 0]           # ofi sum, depth ema, last ts
        self._prev_top: tuple | None = None
        self._adv: dict[tuple[int, int], list] = {}   # (side, bucket) -> [sum w e, sum w, sum w^2, clock]
        self._heap: list = []
        self._n = 0
        self._dec_id = 0
        self.counters: dict[str, int] = {}
        self.labels: list = []              # (x0, m0, alpha0, y) decision-level forecast samples
        self.keep_labels = cfg.log_labels
        self.horizon_us = int(cfg.horizon_s * 1e6)
        self._keep_us = int((cfg.horizon_s + cfg.mark_max_age_s + 30.0) * 1e6)
        self.labelled = 0
        self.censored_stale = 0

    def _cnt(self, k: str, n: int = 1) -> None:
        self.counters[k] = self.counters.get(k, 0) + n

    # ------------------------------------------------------------ ingestion
    def _gap(self, what: str) -> None:
        self._cnt(f"{what}_gap")
        self.epoch += 1                  # invalidates every label still pending
        self._prev_top = None
        if what == "trade":
            self._tv = [0.0, 0.0, self._tv[2]]

    def on_book(self, ev: BookUpdate, now: int) -> bool:
        """Returns False for a duplicate or out-of-order update (ignored)."""
        if ev.seq <= self.book_seq:
            self._cnt("book_dup_or_ooo")
            return False
        if self.book_seq and ev.seq > self.book_seq + 1:
            self._gap("book")
        self.book_seq = ev.seq
        self.bids, self.asks, self.book_ts, self.book_recv = ev.bids, ev.asks, ev.ts, now
        self._update_ofi(ev)
        valid = bool(self.bids and self.asks and self.bids[0][0] < self.asks[0][0])
        mid = (self.bids[0][0] + self.asks[0][0]) / 2 if valid else None
        self.mid_hist.append((ev.ts, mid))
        cut = ev.ts - self._keep_us
        while self.mid_hist and self.mid_hist[0][0] < cut:
            self.mid_hist.popleft()
        self._resolve(ev.ts)
        return True

    def on_trade(self, ev: PublicTrade) -> bool:
        if ev.seq <= self.trade_seq:
            self._cnt("trade_dup_or_ooo")
            return False
        if self.trade_seq and ev.seq > self.trade_seq + 1:
            self._gap("trade")
        self.trade_seq = ev.seq
        d = decay(ev.ts - self._tv[2], self.cfg.imbalance_half_life_s)
        self._tv[0] = self._tv[0] * d + ev.aggressor * ev.qty
        self._tv[1] = self._tv[1] * d + ev.qty
        self._tv[2] = ev.ts
        return True

    def _update_ofi(self, ev: BookUpdate) -> None:
        if not (ev.bids and ev.asks):
            self._prev_top = None
            return
        b, bq, a, aq = ev.bids[0][0], ev.bids[0][1], ev.asks[0][0], ev.asks[0][1]
        if bq <= 0 or aq <= 0:
            self._prev_top = None
            return
        p = self._prev_top
        d = decay(ev.ts - self._ofi[2], self.cfg.imbalance_half_life_s)
        e = 0.0
        if p is not None:
            pb, pbq, pa, paq = p
            e = (bq if b >= pb else 0) - (pbq if b <= pb else 0) - (aq if a <= pa else 0) + (paq if a >= pa else 0)
        self._ofi[0] = self._ofi[0] * d + e
        self._ofi[1] = (self._ofi[1] * d + (bq + aq) * (1 - d)) if self._ofi[1] else float(bq + aq)
        self._ofi[2] = ev.ts
        self._prev_top = (b, bq, a, aq)

    # ------------------------------------------------------------ state
    def fresh(self, now: int) -> bool:
        """Receipt age AND venue-timestamp age: an ancient book that has just arrived is not fresh,
        and a heartbeat is not proof of freshness unless its source time is recent too."""
        return (self.book_recv is not None and now - self.book_recv <= self.cfg.stale_ms * 1000
                and self.book_ts is not None and now - self.book_ts <= self.cfg.source_stale_ms * 1000
                and bool(self.bids) and bool(self.asks) and self.bids[0][0] < self.asks[0][0])

    @property
    def mid(self) -> float:
        return (self.bids[0][0] + self.asks[0][0]) / 2

    def wmid(self) -> float:
        b, B, a, A = self.bids[0][0], self.bids[0][1], self.asks[0][0], self.asks[0][1]
        return (a * B + b * A) / (B + A) if (B + A) > 0 else self.mid

    def feature_vector(self, now: int) -> tuple[float, float, float]:
        """Evaluated AT decision time: flow decays with elapsed time and the signed-flow ratio is
        shrunk toward zero by activity c = V/(V + v0), so a quiet tape does not keep a stale signal."""
        tv = self._tv
        d = decay(now - tv[2], self.cfg.imbalance_half_life_s)
        vol, sgn = tv[1] * d, tv[0] * d
        imb = (sgn / vol) * (vol / (vol + self.cfg.flow_prior_volume)) if vol > 1e-9 else 0.0
        scale = self._ofi[1] if self._ofi[1] > 0 else 1.0
        ofi = max(-1.0, min(1.0, self._ofi[0] * decay(now - self._ofi[2], self.cfg.imbalance_half_life_s) / scale))
        return (self.wmid() - self.mid, imb, ofi)

    def alpha(self, now: int, x: tuple | None = None) -> float:
        x = x or self.feature_vector(now)
        b = self.cfg.beta
        a = b[0] * x[0] + b[1] * x[1] + b[2] * x[2]
        return max(-self.cfg.alpha_max, min(self.cfg.alpha_max, a))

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

    # ------------------------------------------------------------ decision records and labels
    def begin_decision(self, now: int, dist: dict) -> DecisionRec:
        x0 = self.feature_vector(now)
        rec = DecisionRec(self._dec_id, now, now + self.horizon_us, self.mid, x0, self.alpha(now, x0),
                          self.epoch, self.book_seq, dict(dist))
        self._dec_id += 1
        self._push(rec.due, "dec", rec, 0, 0)
        return rec

    def register_fill(self, rec: DecisionRec, side: int, fill_ts: int) -> None:
        self._push(rec.due, "fill", rec, side, fill_ts)

    def _push(self, due: int, kind: str, rec: DecisionRec, side: int, fts: int) -> None:
        self._n += 1
        heapq.heappush(self._heap, (due, self._n, kind, rec, side, fts))

    def _horizon_mark(self, due: int):
        for ts, m in reversed(self.mid_hist):
            if ts <= due:
                if m is None:
                    return None, "invalid"
                if due - ts > self.cfg.mark_max_age_s * 1e6:
                    return None, "stale"
                return m, None
        return None, "no_mark"

    def _resolve(self, ts_now: int) -> None:
        h = self._heap
        while h and h[0][0] < ts_now:
            due, _, kind, rec, side, fts = heapq.heappop(h)
            if rec.epoch != self.epoch:
                self._cnt("censored_gap")
                self.censored_stale += 1
                continue
            mH, why = self._horizon_mark(due)
            if mH is None:
                self._cnt(f"censored_{why}")
                self.censored_stale += 1
                continue
            if kind == "dec":
                if self.keep_labels:
                    self.labels.append((rec.x0, rec.m0, rec.alpha0, mH - rec.m0))
                continue
            move = mH - rec.m0
            e = side * (move - rec.alpha0) if self.cfg.loss_basis == "residual" else side * move
            self._add_residual(side, dist_bucket(rec.dist.get(side, 1)), e, due)
            self.labelled += 1

    def _add_residual(self, side: int, bucket: int, e: float, t: int) -> None:
        s = self._adv.setdefault((side, bucket), [0.0, 0.0, 0.0, t])
        hl = self.cfg.recency_half_life_s
        if t >= s[3]:
            d = decay(t - s[3], hl)
            s[0], s[1], s[2], s[3] = s[0] * d, s[1] * d, s[2] * d * d, t
            w = 1.0
        else:                                    # late label: weight the observation, never rewind the clock
            w = decay(s[3] - t, hl)
        s[0] += w * e
        s[1] += w
        s[2] += w * w

    def _sums(self, side: int, bucket: int | None, now: int) -> tuple[float, float, float]:
        keys = [(side, b) for b in range(BUCKETS)] if bucket is None else [(side, bucket)]
        S = W = W2 = 0.0
        for k in keys:
            s = self._adv.get(k)
            if s:
                d = decay(now - s[3], self.cfg.recency_half_life_s)
                S += s[0] * d
                W += s[1] * d
                W2 += s[2] * d * d
        return S, W, W2

    def adverse_stats(self, side: int, bucket: int | None, now: int) -> dict:
        S, W, W2 = self._sums(side, bucket, now)
        return {"sum_we": S, "weight": W, "n_eff": (W * W / W2) if W2 > 0 else 0.0, "prior_weight": self.cfg.n0}

    def adverse_loss(self, side: int, dist: int | None, now: int, min_w: float = 3.0) -> float:
        """L_d = max(0, -sum(w e) / (n0 + sum w)) on comparable distances when the bucket has
        enough weight, otherwise pooled over distances. Clamped at L_cap."""
        bucket = None if dist is None else dist_bucket(dist)
        S, W, _ = self._sums(side, bucket, now)
        if bucket is not None and W < min_w:
            S, W, _ = self._sums(side, None, now)
        return min(max(0.0, -S / (self.cfg.n0 + W)), self.cfg.L_cap)

    def open_labels(self) -> int:
        return len(self._heap)
