"""Configuration: validated dataclasses loaded from TOML, with a canonical hash."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

from .domain import Instrument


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
    check_invariants: bool = False

    def __post_init__(self) -> None:
        if self.size < 1 or self.Q < self.size:
            raise ValueError("need 1 <= size <= Q")
        if self.decision_ms <= 0 or self.horizon_s <= 0:
            raise ValueError("decision_ms and horizon_s must be positive")
        if self.w < 0 or self.gamma <= 0 or self.k <= 0:
            raise ValueError("w >= 0, gamma > 0 and k > 0 required")
        if self.final_cancel_s > self.drain_s:
            raise ValueError("final_cancel_s must not exceed drain_s")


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


@dataclass(frozen=True)
class SeedsCfg:
    train: tuple = tuple(range(1, 9))
    val: tuple = tuple(range(101, 109))
    test: tuple = tuple(range(1001, 1013))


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


def from_dict(d: dict[str, Any]) -> Config:
    known = {"instrument", "latency", "agent", "sim", "seeds"}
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
