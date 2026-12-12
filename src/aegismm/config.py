"""Configuration: validated dataclasses loaded from TOML, with a canonical hash."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

from .domain import Instrument


def is_number(v) -> bool:
    """A finite int or float. An integer too large for a float is not a usable number."""
    try:
        return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)
    except OverflowError:
        return False


def _fin(name: str, v, lo: float | None = None, hi: float | None = None, strict_lo: bool = False) -> None:
    if not is_number(v):
        raise ValueError(f"{name} must be a finite number, got {str(v)[:40]!r}")
    if lo is not None and (v < lo or (strict_lo and v == lo)):
        raise ValueError(f"{name} must be {'>' if strict_lo else '>='} {lo}, got {v}")
    if hi is not None and v > hi:
        raise ValueError(f"{name} must be <= {hi}, got {v}")


def _int(name: str, v, lo: int | None = None) -> None:
    if type(v) is not int:
        raise ValueError(f"{name} must be an integer, got {v!r}")
    if lo is not None and v < lo:
        raise ValueError(f"{name} must be >= {lo}, got {v}")


@dataclass(frozen=True)
class LatencyCfg:
    """Milliseconds. Streams are delivered in order within each stream (monotone per stream)."""
    submit_ms: float = 2.0
    cancel_ms: float = 2.0
    book_ms: float = 5.0
    trade_ms: float = 5.0
    ack_ms: float = 3.0
    fill_ms: float = 6.0
    jitter_ms: float = 0.0
    heartbeat_ms: float = 250.0
    fill_dup_prob: float = 0.0          # fault injection: duplicate fill reports
    drop_private_from_s: float = -1.0   # fault injection: lose private messages in [from, to)
    drop_private_to_s: float = -1.0

    def __post_init__(self) -> None:
        for n in ("submit_ms", "cancel_ms", "book_ms", "trade_ms", "ack_ms", "fill_ms", "jitter_ms"):
            _fin(n, getattr(self, n), 0.0)
            _fin(n, getattr(self, n), None, 60_000.0)
        _fin("heartbeat_ms", self.heartbeat_ms, 0.0, strict_lo=True)
        _fin("fill_dup_prob", self.fill_dup_prob, 0.0, 1.0)
        _fin("drop_private_from_s", self.drop_private_from_s)
        _fin("drop_private_to_s", self.drop_private_to_s)


@dataclass(frozen=True)
class AgentCfg:
    policy: str = "s3"
    Q: int = 10
    size: int = 1
    decision_ms: int = 250
    h0: float = 1.5               # S0/S1 half-width, ticks
    eta: float = 0.3              # S1 skew per lot, ticks
    gamma: float = 0.004          # A-S risk aversion, per tick
    k: float = 0.7                # A-S arrival decay, per tick (declared scenario parameter)
    tau_cap_s: float = 60.0
    vol_half_life_s: float = 20.0
    vol_dt_s: float = 1.0
    v0: float = 0.64              # prior variance rate, tick^2/s
    beta: tuple = (0.0, 0.0, 0.0)  # alpha coefficients on (wmid - mid, trade imbalance, normalized OFI)
    imbalance_half_life_s: float = 5.0
    horizon_s: float = 5.0
    n0: float = 3.0
    recency_half_life_s: float = 60.0
    w: float = 1.0                # sensitivity to fill-conditioned loss (validation-selected)
    L_cap: float = 4.0            # ticks; clamp so one burst cannot withdraw a side forever
    min_width: float = 2.0        # minimum total quote width, ticks
    hysteresis: int = 0           # keep a live quote at most this many ticks less aggressive than desired
    stale_ms: int = 1000
    source_stale_ms: int = 1000   # max age of the venue timestamp of the book (local, comparable clocks)
    mark_max_age_s: float = 5.0
    drain_s: float = 10.0         # reduce-only before the end
    final_cancel_s: float = 3.0   # cancel everything before the end
    msgs_per_s: float = 40.0
    msg_burst: float = 20.0
    credit_sub: int = 10**15
    fill_model_path: str = ""     # S4
    min_gain: float = 0.02        # ticks
    min_obs: int = 30
    probe_keep_prob: float = 0.5
    log_decisions: bool = False
    log_labels: bool = False
    check_invariants: bool = True
    # recovery and integrity (local protocol; official semantics unknown)
    snapshots_available: bool = True
    ack_timeout_ms: int = 3000
    snapshot_timeout_ms: int = 1500
    max_snapshot_retries: int = 3
    reconcile_every_ms: int = 5000
    max_buffer: int = 10000
    cancel_reserve_frac: float = 0.25   # share of the message budget only cancels/snapshots may use
    # estimators
    flow_prior_volume: float = 2.0      # lots; shrinks the signed-flow ratio when flow is thin
    alpha_max: float = 4.0              # |alpha| clip, ticks
    loss_basis: str = "residual"        # "residual" (after alpha) or "drift" (raw signed move)
    # S4
    joint: bool = False                 # joint inventory penalty (s4_joint)
    # guard (s3_guarded)
    z0: float = 0.4
    k_soft: float = 2.0
    c_vol: float = 0.5
    edge_floor: float = 0.0
    z_hard: float = 0.9
    dwell_s: float = 5.0
    vol_ratio: float = 2.0

    def __post_init__(self) -> None:
        _int("Q", self.Q, 1)
        _int("size", self.size, 1)
        _int("decision_ms", self.decision_ms, 1)
        _int("min_obs", self.min_obs, 1)
        _int("hysteresis", self.hysteresis, 0)
        _int("stale_ms", self.stale_ms, 1)
        _int("source_stale_ms", self.source_stale_ms, 1)
        for n in ("ack_timeout_ms", "snapshot_timeout_ms", "reconcile_every_ms", "max_buffer"):
            _int(n, getattr(self, n), 1)
        _int("max_snapshot_retries", self.max_snapshot_retries, 0)
        _int("credit_sub", self.credit_sub, 0)
        if self.size > self.Q:
            raise ValueError("need 1 <= size <= Q")
        for n in ("h0", "eta", "tau_cap_s", "vol_half_life_s", "vol_dt_s", "horizon_s", "imbalance_half_life_s",
                  "recency_half_life_s", "k", "gamma", "msgs_per_s", "msg_burst"):
            _fin(n, getattr(self, n), 0.0, strict_lo=True) if n not in ("h0", "eta") else _fin(n, getattr(self, n), 0.0)
        for n in ("v0", "n0", "w", "L_cap", "min_width", "mark_max_age_s", "drain_s", "final_cancel_s", "min_gain",
                  "flow_prior_volume", "alpha_max", "z0", "k_soft", "c_vol", "dwell_s", "vol_ratio", "edge_floor"):
            _fin(n, getattr(self, n), 0.0)
        _fin("probe_keep_prob", self.probe_keep_prob, 0.0, 1.0)
        _fin("cancel_reserve_frac", self.cancel_reserve_frac, 0.0, 0.9)
        _fin("z_hard", self.z_hard, 0.0, 1.0)
        for n in ("joint", "log_decisions", "log_labels", "check_invariants", "snapshots_available"):
            if type(getattr(self, n)) is not bool:
                raise ValueError(f"{n} must be true or false, got {getattr(self, n)!r}")
        if self.fill_model_path is not None and not isinstance(self.fill_model_path, str):
            raise ValueError("fill_model_path must be a path")
        if len(self.beta) != 3:
            raise ValueError("beta needs three coefficients")
        for b in self.beta:
            _fin("beta", b)
        if self.final_cancel_s > self.drain_s:
            raise ValueError("final_cancel_s must not exceed drain_s")
        if self.loss_basis not in ("residual", "drift"):
            raise ValueError("loss_basis must be 'residual' or 'drift'")


@dataclass(frozen=True)
class SimCfg:
    episode_s: float = 300.0
    f0: float = 1000.0
    step_ms: int = 100
    sample_ms: int = 1000
    n_makers: int = 3
    maker_refresh_s: float = 0.5
    maker_noise: float = 0.4
    stress_ticks: float = 10.0    # predeclared valuation penalty per unliquidated lot
    load_factor: float = 1.0      # 10x load profile multiplies flow and refresh rates
    markout_s: float = 5.0
    initial_cash_sub: int = 0     # starting wealth W0 for the local score
    drain_ms: int = 2000          # post-cutoff window to deliver already-generated private reports
    stale_mark_s: float = 30.0    # a terminal reference older than this is flagged stale

    def __post_init__(self) -> None:
        _fin("episode_s", self.episode_s, 0.0, strict_lo=True)
        _fin("f0", self.f0, 0.0, strict_lo=True)
        _int("step_ms", self.step_ms, 1)
        _int("sample_ms", self.sample_ms, 1)
        _int("n_makers", self.n_makers, 1)
        _int("drain_ms", self.drain_ms, 0)
        _int("initial_cash_sub", self.initial_cash_sub)
        for n in ("maker_refresh_s", "load_factor", "markout_s", "stale_mark_s"):
            _fin(n, getattr(self, n), 0.0, strict_lo=True)
        _fin("maker_noise", self.maker_noise, 0.0)
        _fin("stress_ticks", self.stress_ticks, 0.0)


@dataclass(frozen=True)
class SeedsCfg:
    train: tuple = tuple(range(1, 9))
    val: tuple = tuple(range(101, 109))
    test: tuple = tuple(range(1001, 1013))

    def __post_init__(self) -> None:
        sets = {"train": set(self.train), "val": set(self.val), "test": set(self.test)}
        for n, v in sets.items():
            if not v:
                raise ValueError(f"seeds.{n} must be non-empty")
            if any(type(x) is not int for x in v):
                raise ValueError(f"seeds.{n} must contain integers")
        if (sets["train"] & sets["val"]) or (sets["train"] & sets["test"]) or (sets["val"] & sets["test"]):
            raise ValueError("train, val and test seeds must be disjoint")


@dataclass(frozen=True)
class Config:
    instrument: Instrument = field(default_factory=Instrument)
    latency: LatencyCfg = field(default_factory=LatencyCfg)
    agent: AgentCfg = field(default_factory=AgentCfg)
    sim: SimCfg = field(default_factory=SimCfg)
    seeds: SeedsCfg = field(default_factory=SeedsCfg)
    extra: dict = field(default_factory=dict)


def build(cls: type, data: dict[str, Any]):
    """Instantiate a dataclass from a dict, rejecting unknown keys (typos must not pass)."""
    if not isinstance(data, dict):
        raise ValueError(f"{cls.__name__} must be given as an object")
    names = {f.name for f in fields(cls)}
    unknown = set(data) - names
    if unknown:
        raise ValueError(f"unknown keys for {cls.__name__}: {sorted(unknown)}")
    kw = {}
    for k, v in data.items():
        if isinstance(v, list):
            v = tuple(v)
        kw[k] = v
    return cls(**kw)


RESERVED_KEYS = {"meta", "research", "phase3", "phase4", "demo"}


def from_dict(d: dict[str, Any]) -> Config:
    known = {"instrument", "latency", "agent", "sim", "seeds"}
    unknown = set(d) - known - RESERVED_KEYS
    if unknown:
        raise ValueError(f"unknown top-level config keys: {sorted(unknown)}")
    return Config(
        instrument=build(Instrument, d.get("instrument", {})),
        latency=build(LatencyCfg, d.get("latency", {})),
        agent=build(AgentCfg, d.get("agent", {})),
        sim=build(SimCfg, d.get("sim", {})),
        seeds=build(SeedsCfg, d.get("seeds", {})),
        extra={k: v for k, v in d.items() if k not in known},
    )


def load_config(path: str | Path) -> Config:
    with open(path, "rb") as f:
        return from_dict(tomllib.load(f))


def with_agent(cfg: Config, **kw) -> Config:
    return dataclasses.replace(cfg, agent=dataclasses.replace(cfg.agent, **kw))


def with_sim(cfg: Config, **kw) -> Config:
    return dataclasses.replace(cfg, sim=dataclasses.replace(cfg.sim, **kw))


def with_latency(cfg: Config, **kw) -> Config:
    return dataclasses.replace(cfg, latency=dataclasses.replace(cfg.latency, **kw))


def to_jsonable(obj: Any) -> Any:
    if dataclasses.is_dataclass(obj):
        return {f.name: to_jsonable(getattr(obj, f.name)) for f in fields(obj)}
    if isinstance(obj, (tuple, list)):
        return [to_jsonable(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    return obj


def config_hash(cfg: Config) -> str:
    blob = json.dumps(to_jsonable(cfg), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()[:16]
