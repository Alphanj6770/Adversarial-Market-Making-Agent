"""Selectors: observation + mask -> action id. Pure Python, deterministic, validated, no third-party dependency.

static     always one behaviour (through its alias representative)
random     uniform over legal actions (seeded engine stream); control and data collection only
heuristic  frozen rule on inventory and variance (control)
linear     one linear score per action (contextual bandit control)
network    one or more ReLU MLPs; plain argmax of the mean, or gated around an incumbent action:
               D_k(a) = Q_k(a) - Q_k(incumbent),  incumbent = whatever S4_joint would quote now
               S(a) = mean_k D_k(a) - c sd_k D_k(a)
           and the incumbent is played unless max_a S(a) > margin.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from operator import mul

from ..config import is_number
from .catalog import ACTION_IDS, WITHDRAW, Menu
from .observation import FIELDS, HISTORY_LENGTHS, fields

MODES = ("static", "random", "heuristic", "linear", "network")
MAX_WIDTH, MAX_LAYERS, MAX_NETS = 256, 4, 16
HEURISTIC_KEYS = {"q_hi", "vol_ratio_hi", "base", "wide", "only_bid", "only_ask"}


@dataclass(frozen=True)
class SelectorSpec:
    """Picklable policy resource. nets: tuple of networks, each a tuple of (weight rows, bias) layers."""
    kind: str                                   # hybrid | direct
    children: dict
    fill_model: object
    mode: str
    action: int = WITHDRAW                      # static
    params: dict = field(default_factory=dict)  # heuristic
    nets: tuple = ()                            # network / linear (one layer)
    mean: tuple = ()
    scale: tuple = ()
    gate: dict | None = None                    # {"margin": ticks, "c": standard deviations}
    banned: tuple = ()                          # action ids removed by an ablation
    zeroed: tuple = ()                          # feature names removed by an ablation
    digest: str = ""
    obs_version: int = 1                        # 1 = Phase 3 vector, 2 = plus competition features
    history: int = 1                            # stacked frames, newest first

    @property
    def fields(self) -> tuple:
        return fields(self.obs_version)

    @property
    def input_dim(self) -> int:
        return len(self.fields) * self.history

    def __post_init__(self) -> None:
        k = len(ACTION_IDS[self.kind]) if self.kind in ACTION_IDS else 0
        if not k or self.mode not in MODES:
            raise ValueError("unknown catalogue or selector mode")
        if type(self.action) is not int or not isinstance(self.params, dict) or any(type(b) is not int for b in self.banned):
            raise ValueError("action ids must be integers and parameters an object")
        if self.mode == "static" and not 0 <= self.action < k:
            raise ValueError("static action out of range")
        if self.mode == "heuristic" and set(self.params) != HEURISTIC_KEYS:
            raise ValueError("heuristic parameters do not match the schema")
        if any(not 0 < b < k for b in self.banned) or any(z not in self.fields for z in self.zeroed):
            raise ValueError("bad ablation list (withdraw can never be banned)")
        if self.mode in ("linear", "network"):
            if self.history not in HISTORY_LENGTHS or len(self.mean) != self.input_dim or len(self.scale) != self.input_dim or not all(map(is_number, (*self.mean, *self.scale))) or min(self.scale) <= 0:
                raise ValueError("normalizer does not match the observation")
            if not 1 <= len(self.nets) <= MAX_NETS or (self.mode == "linear" and any(len(n) != 1 for n in self.nets)):
                raise ValueError("bad network count")
            for net in self.nets:
                _check_net(net, self.input_dim, k)
        if self.gate is not None:
            g = self.gate
            if set(g) != {"margin", "c"} or not all(map(is_number, g.values())) or not g["margin"] >= 0 or not g["c"] >= 0:
                raise ValueError("bad gate")


def _check_net(net, d_in: int, d_out: int) -> None:
    if not 1 <= len(net) <= MAX_LAYERS:
        raise ValueError("bad layer count")
    d = d_in
    for W, b in net:
        if not 1 <= len(b) <= MAX_WIDTH or len(W) != len(b) or any(len(r) != d for r in W):
            raise ValueError("network shape mismatch")
        if not all(type(w) is float and math.isfinite(w) for r in W for w in r) or not all(math.isfinite(w) for w in b):
            raise ValueError("network weights must be finite floats")
        d = len(b)
    if d != d_out:
        raise ValueError("network output does not match the catalogue")


_dot = getattr(math, "sumprod", None) or (lambda a, b: sum(map(mul, a, b)))   # sumprod: Python >= 3.12, ~3x faster


def forward(net, x) -> list[float]:
    """Raises FloatingPointError (or OverflowError from sumprod) instead of returning a non-finite value."""
    last = len(net) - 1
    for i, (W, b) in enumerate(net):
        y = [_dot(r, x) + c for r, c in zip(W, b)]
        if not math.isfinite(sum(y)):                                 # before the ReLU, which would hide a NaN
            raise FloatingPointError("non-finite activation")
        x = y if i == last else [v if v > 0.0 else 0.0 for v in y]
    return x


class Selector:
    def __init__(self, spec: SelectorSpec) -> None:
        self.s = spec
        n = len(spec.fields)
        self._zero = tuple(spec.fields.index(z) + n * i for i in range(spec.history) for z in spec.zeroed)
        self._iq, self._iv = FIELDS.index("q/Q"), FIELDS.index("log_V_ratio")
        self.last_q: list | None = None

    def normalize(self, x) -> list[float]:
        if len(x) != self.s.input_dim:
            raise ValueError(f"observation has {len(x)} values, the network takes {self.s.input_dim}")
        if not all(map(math.isfinite, x)):
            raise FloatingPointError("non-finite observation")        # clipping would turn it into an ordinary number
        z = [max(-5.0, min(5.0, (a - m) / s)) for a, m, s in zip(x, self.s.mean, self.s.scale)]
        for i in self._zero:
            z[i] = 0.0
        return z

    def mask(self, menu: Menu) -> list[bool]:
        """Legal representatives after ablation bans. An alias of a banned id may still be reached by another id."""
        if not self.s.banned:
            return menu.mask
        seen, out = set(), [False] * len(menu.mask)
        for i, r in enumerate(menu.rep):
            if r >= 0 and i not in self.s.banned and r not in seen:
                seen.add(r)
                out[i] = True
        return out

    def q_values(self, x) -> list[list[float]]:
        z = self.normalize(x)
        return [forward(n, z) for n in self.s.nets]

    @staticmethod
    def _allowed(menu: Menu, mask: list, action: int) -> int:
        """The offered id with the same effective quote as `action`, or -1 if a ban or the market leaves none."""
        r = menu.rep[action] if action >= 0 else -1
        return next((i for i, ok in enumerate(mask) if ok and menu.rep[i] == r), -1) if r >= 0 else -1

    def choose(self, x, menu: Menu, rng) -> int:
        """Always an id that `mask` offers. A static or heuristic choice that is unavailable or banned withdraws. If the
        incumbent quote itself is banned there is nothing to be gated around: the best offered id is played."""
        s = self.s
        self.last_q = None
        mask = self.mask(menu)
        if s.mode == "static":
            return max(self._allowed(menu, mask, s.action), WITHDRAW)
        legal = [i for i, ok in enumerate(mask) if ok]
        if s.mode == "random":
            return legal[rng.randrange(len(legal))]
        if s.mode == "heuristic":
            p = s.params
            a = (p["only_ask"] if x[self._iq] >= p["q_hi"] else p["only_bid"] if x[self._iq] <= -p["q_hi"]
                 else p["wide"] if x[self._iv] >= p["vol_ratio_hi"] else p["base"])
            return max(self._allowed(menu, mask, a), WITHDRAW)
        qs = self.q_values(x)
        n = len(qs)
        inc = self._allowed(menu, mask, menu.incumbent)
        if s.gate is None or inc < 0:
            score = self.last_q = [sum(q[a] for q in qs) / n for a in range(len(mask))]
            if not all(map(math.isfinite, score)):
                raise FloatingPointError("non-finite action value")
            return max(legal, key=lambda a: (score[a], -a))             # ties: lowest id
        best, best_s, c = inc, s.gate["margin"], s.gate["c"]
        self.last_q = [0.0] * len(mask)
        for a in legal:
            if a == inc:
                continue
            d = [q[a] - q[inc] for q in qs]
            m = sum(d) / n
            if c > 0 and n > 1:
                m -= c * math.sqrt(sum((v - m) ** 2 for v in d) / (n - 1))
            if not math.isfinite(m):
                raise FloatingPointError("non-finite advantage")
            self.last_q[a] = m
            if m > best_s + 1e-12:
                best, best_s = a, m
        return best
