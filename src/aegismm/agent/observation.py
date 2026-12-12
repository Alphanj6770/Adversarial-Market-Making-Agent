"""ObservationV1: the fixed, named, bounded feature vector of the Phase 3 policies.

Only the View / Context (delivered events and the agent's own books) and this object's own history of past Views are
used. Every transform is a documented physical scale; a missing value is a fixed sentinel (0) plus an availability bit.
The object is stateful: call `build` exactly once per eligible decision, and use a new object per session.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections import deque

from ..config import AgentCfg
from ..domain import BUY, SELL
from .catalog import Menu, reservation_gap
from .competition import FEATURES as COMPETITION_FIELDS
from .policies import View

OBS_VERSION = 1
FIELDS = (
    # inventory and capacity
    "q/Q", "|q|/Q", "ub/Q", "ua/Q", "room_bid/2Q", "room_ask/2Q", "pending_cancel_bid", "pending_cancel_ask", "credit_ok",
    "as_shift/2",
    # clock
    "elapsed/T", "tau/cap", "drain",
    # market
    "spread/4", "move_1s/2", "move_1s_ok", "move_5s/4", "move_5s_ok", "move_20s/8", "move_20s_ok", "wmid-mid",
    "log_bid_size", "log_ask_size", "log_bid_depth", "log_ask_depth",
    # flow, variance, forecast, toxicity
    "flow", "ofi", "sqrt_V", "log_V_ratio", "alpha/2", "loss_bid/2", "loss_ask/2", "loss_weight_bid", "loss_weight_ask",
    # own orders
    "bid_live", "ask_live", "bid_sent", "ask_sent", "bid_dist/4", "ask_dist/4", "bid_age", "ask_age", "bid_touch_moved",
    "ask_touch_moved",
    # transport and own execution
    "recv_age", "source_age", "trade_age", "tokens", "fill_rate", "signed_fills",
    # what the mathematical children would quote (distance behind the touch)
    "s2_bid/4", "s2_ask/4", "s3a_bid/4", "s3a_ask/4", "s4_bid/4", "s4_ask/4", "s4_has_bid", "s4_has_ask",
)
DIM = len(FIELDS)
SIGNAL_FIELDS = ("alpha/2", "loss_bid/2", "loss_ask/2", "loss_weight_bid", "loss_weight_ask", "wmid-mid", "flow", "ofi",
                 "s3a_bid/4", "s3a_ask/4")      # removed together by the no-forecast/no-toxicity ablation
CLIP = 5.0


HISTORY_SPACING = 4          # decisions between stacked frames (1 s at the 250 ms clock)
HISTORY_LENGTHS = (1, 4)


def fields(version: int = 1) -> tuple:
    """V1 is the Phase 3 vector. V2 appends the public competition features (Phase 4 research)."""
    if version not in (1, 2):
        raise ValueError(f"unknown observation version {version}")
    return FIELDS if version == 1 else FIELDS + COMPETITION_FIELDS


def observation_schema(version: int = 1, history: int = 1) -> dict:
    """(1, 1) is byte-identical to the Phase 3 schema, so Phase 3 bundles load unchanged."""
    if history not in HISTORY_LENGTHS:
        raise ValueError("unsupported history length")
    body = {"version": version, "ordered_fields": list(fields(version)), "clip": CLIP}
    if history > 1:
        body.update(history=history, history_spacing=HISTORY_SPACING)
    return {**body, "sha256": hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()}


class ObservationBuilder:
    def __init__(self, s2_child: AgentCfg, session_s: float | None = None) -> None:
        self.s2 = s2_child
        self.hist: deque = deque()          # (t_us, mid) of past eligible decisions
        self.epoch: int | None = None
        self.v_slow: float | None = None
        self.prev: tuple | None = None      # (t_us, q, fills, bid, ask)
        self.fill_rate = self.signed = 0.0

    def _move(self, now: int, mid: float, lag_s: float) -> tuple[float, float]:
        """Mid change over `lag_s`, valid only when an observed decision lies within 20 % of that lag."""
        target = now - int(lag_s * 1e6)
        best = None
        for t, m in reversed(self.hist):
            if best is None or abs(t - target) <= abs(best[0] - target):
                best = (t, m)
            if t <= target:
                break
        if best is None or abs(best[0] - target) > max(0.2 * lag_s, 0.26) * 1e6:
            return 0.0, 0.0
        return mid - best[1], 1.0

    def build(self, v: View, menu: Menu) -> tuple[float, ...]:
        c, Q = v.ctx, v.cfg.Q
        if self.epoch is not None and c.epoch != self.epoch:
            # A feed gap invalidates every difference between two views. The slow averages (fill_rate, signed, v_slow) are
            # not differences: they keep their last value, undecayed over the gap, and continue with the next decision.
            self.hist.clear()
            self.prev = None
        self.epoch = c.epoch
        if self.prev is not None:
            dt = (v.now - self.prev[0]) / 1e6
            d = 2.0 ** (-dt / 10.0)
            self.fill_rate = self.fill_rate * d + (c.fills - self.prev[2])
            self.signed = self.signed * d + (v.q - self.prev[1])
            self.v_slow += (v.V - self.v_slow) * (1 - 2.0 ** (-dt / 60.0))
            moved = (v.bid - self.prev[3], v.ask - self.prev[4])
        else:
            moved = (0, 0)
            if self.v_slow is None:
                self.v_slow = v.V
        mv = [self._move(v.now, v.mid, s) for s in (1.0, 5.0, 20.0)]
        self.hist.append((v.now, v.mid))
        while self.hist and self.hist[0][0] < v.now - 25_000_000:
            self.hist.popleft()
        self.prev = (v.now, v.q, c.fills, v.bid, v.ask)

        def behind(px, side) -> float:
            return 0.0 if px is None else v.dist(side, px) / 4.0

        ch = menu.children
        s2, s3a, s4 = ch["s2_fee"], ch["s3_alpha"], ch.get("s4_joint", (None, None))
        total = c.elapsed_s + v.remaining_s
        x = (
            v.q / Q, abs(v.q) / Q, c.ub / Q, c.ua / Q, v.n_b / (2 * Q), v.n_a / (2 * Q), float(c.pend_b), float(c.pend_a),
            1.0 if c.credit_lots >= 1 else 0.0, reservation_gap(v, self.s2) / 2,
            c.elapsed_s / total if total > 0 else 1.0, v.tau / v.cfg.tau_cap_s, 0.0 if c.caps is None else 1.0,
            (v.ask - v.bid) / 4, mv[0][0] / 2, mv[0][1], mv[1][0] / 4, mv[1][1], mv[2][0] / 8, mv[2][1], c.x0[0],
            math.log1p(v.bsz) / 2, math.log1p(v.asz) / 2, math.log1p(sum(s for _, s in v.bids)) / 3,
            math.log1p(sum(s for _, s in v.asks)) / 3,
            c.x0[1], c.x0[2], math.sqrt(max(0.0, v.V)), math.log((v.V + 0.05) / (self.v_slow + 0.05)), v.alpha / 2,
            v.loss(BUY, None) / 2, v.loss(SELL, None) / 2, c.loss_weight[0] / (c.loss_weight[0] + 3.0),
            c.loss_weight[1] / (c.loss_weight[1] + 3.0),
            float(c.bid_order[0] == 2), float(c.ask_order[0] == 2), float(c.bid_order[0] == 1), float(c.ask_order[0] == 1),
            behind(v.live_bid, BUY), behind(v.live_ask, SELL), min(1.0, c.bid_order[1] / 5), min(1.0, c.ask_order[1] / 5),
            float(moved[0]), float(moved[1]),
            c.recv_age_s, c.source_age_s, 1.0 if c.trade_age_s is None else min(1.0, c.trade_age_s / 10), c.tokens_frac,
            self.fill_rate / 10, self.signed / 5,
            behind(s2[0], BUY), behind(s2[1], SELL), behind(s3a[0], BUY), behind(s3a[1], SELL), behind(s4[0], BUY),
            behind(s4[1], SELL), float(s4[0] is not None), float(s4[1] is not None),
        )
        if len(x) != DIM:
            raise AssertionError("observation does not match its schema")
        if not all(map(math.isfinite, x)):           # a missing value has its own sentinel above; this is a numerical failure
            raise FloatingPointError("non-finite feature: " + ", ".join(n for n, f in zip(FIELDS, x) if not math.isfinite(f)))
        return tuple(max(-CLIP, min(CLIP, f)) for f in x)


class FrameStack:
    """The current frame followed by the frames 4, 8, 12 eligible decisions earlier: 1, 2, 3 s at the 250 ms clock when no
    decision was skipped, more otherwise. A feed gap or the session start repeats the oldest
    comparable frame, so the network never compares across a gap."""

    def __init__(self, history: int) -> None:
        self.h = history
        self.buf: deque = deque(maxlen=(history - 1) * HISTORY_SPACING + 1)
        self.epoch: int | None = None

    def push(self, x: tuple, epoch: int) -> tuple:
        if epoch != self.epoch:
            self.buf.clear()
            self.epoch = epoch
        self.buf.append(x)
        n, out = len(self.buf), []
        for i in range(self.h):
            out.extend(self.buf[max(0, n - 1 - i * HISTORY_SPACING)])
        return tuple(out)
