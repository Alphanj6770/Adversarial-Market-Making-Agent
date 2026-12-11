"""Episode assembly, paired suites and split control."""
from __future__ import annotations

import hashlib
import math
import time
from dataclasses import dataclass, field

from ..adapters.local import LocalBot
from ..agent.engine import AgentEngine
from ..agent.fillmodel import FillModel
from ..agent.policies import make_policy
from ..config import AgentCfg, Config
from ..domain import US
from ..sim.exchange import Exchange
from ..sim.kernel import Kernel, Recorder, RngStreams
from ..sim.participants import BackgroundMaker, InformedTaker, NoiseTaker
from ..sim.scenarios import build_plan
from . import metrics
from .scoring import liquidate

BOT_OWNER0 = 100


@dataclass
class BotSpec:
    name: str
    cfg: AgentCfg
    fill_model: FillModel | None = None


@dataclass
class BotResult:
    name: str
    policy: str
    pnl: float = 0.0
    pnl_liquidated: float = 0.0
    unliquidated: int = 0
    stress_adj: float = 0.0
    fills: int = 0
    volume: int = 0
    fees: float = 0.0
    rms_inv: float = 0.0
    max_dd: float = 0.0
    uptime: float = 0.0
    hard_violations: int = 0
    gate_violations: int = 0
    final_inv: int = 0
    markout: dict = field(default_factory=dict)
    attribution: dict = field(default_factory=dict)
    counters: dict = field(default_factory=dict)
    decision_p50_us: float = 0.0
    decision_p99_us: float = 0.0
    labelled: int = 0
    censored_stale: int = 0
    open_labels: int = 0
    engine: AgentEngine | None = field(default=None, repr=False)


@dataclass
class EpisodeResult:
    regime: str
    seed: int
    bots: list[BotResult]
    digest: str
    events: int
    wall_s: float
    book_conserved: bool
    sim_trades: int


def stable_seed(*parts) -> int:
    return int.from_bytes(hashlib.sha256("/".join(map(str, parts)).encode()).digest()[:6], "big")


def run_episode(cfg: Config, regime: str, seed: int, bots: list[BotSpec], record_path: str | None = None,
                keep_engines: bool = False, tap: dict | None = None) -> EpisodeResult:
    wall0 = time.perf_counter()
    sim, inst = cfg.sim, cfg.instrument
    plan = build_plan(regime, seed, sim)
    T = plan.T_us
    streams = RngStreams(seed)
    k = Kernel()
    rec = Recorder(record_path)
    hard = {BOT_OWNER0 + i: b.cfg.Q for i, b in enumerate(bots)}
    ex = Exchange(k, inst, streams, cfg.latency, rec, hard)
    for m in range(sim.n_makers):
        BackgroundMaker(m, plan, ex, k)
    NoiseTaker(plan, ex, k)
    InformedTaker(plan, ex, k)
    ex.start_heartbeat(T)

    live: list[tuple[LocalBot, BotSpec]] = []
    for i, spec in enumerate(bots):   # seat i gets arrival precedence 2+i at equal times
        owner = BOT_OWNER0 + i
        eng = AgentEngine(spec.cfg, inst, make_policy(spec.cfg.policy, spec.fill_model),
                          seed=stable_seed(seed, spec.name), t_end_us=T, name=spec.name)
        if tap is not None:
            _install_tap(eng, tap.setdefault(spec.name, {"events": [], "decisions": []}))
        bot = LocalBot(spec.name, owner, eng, ex, k, cfg.latency, streams.get(f"bot/{owner}"),
                       2 + i, plan, T)
        bot.start(0)
        live.append((bot, spec))

    # periodic venue-truth samples: equity, inventory, two-sided uptime
    samples: dict[int, list] = {b.owner: [] for b, _ in live}
    step = sim.sample_ms * 1000

    def sample(t: int) -> None:
        mid = ex.mid_at(t)
        for bot, spec in live:
            o = bot.owner
            if mid is None:
                continue
            eq = ex.ledger.cash[o] / inst.subticks + ex.ledger.inv[o] * mid
            bsd, asd = ex.book.owner_sides(o)
            elig = t < T - int(spec.cfg.final_cancel_s * US)
            samples[o].append((eq, ex.ledger.inv[o], bsd and asd, elig))
        if t + step < T:
            k.at(t + step, sample, t + step, prio=8)

    k.at(step, sample, step, prio=8)
    k.run(T)

    end_mid = ex.mid_at(T)
    if end_mid is None:
        end_mid = plan.F[-1]
    results: list[BotResult] = []
    for bot, spec in live:
        o = bot.owner
        ex.cancel_owner(o, T)
    for bot, spec in live:
        o = bot.owner
        eng = bot.engine
        eng.finalize()
        liq = liquidate(ex.book, o, ex.ledger.cash[o], ex.ledger.inv[o], inst, end_mid, sim.stress_ticks)
        fills = ex.fills_by_owner[o]
        sm = samples[o]
        eqs = [s[0] for s in sm]
        elig = [s for s in sm if s[3]]
        dec = sorted(eng.decision_ns)
        br = BotResult(
            name=spec.name, policy=spec.cfg.policy, pnl=liq.terminal_pnl, pnl_liquidated=liq.pnl_liquidated,
            unliquidated=liq.unliquidated, stress_adj=liq.stress_adj, fills=len(fills),
            volume=sum(f[3] for f in fills), fees=sum(f[4] for f in fills) / inst.subticks,
            rms_inv=math.sqrt(sum(s[1] ** 2 for s in sm) / len(sm)) if sm else 0.0,
            max_dd=metrics.max_drawdown(eqs),
            uptime=(sum(1 for s in elig if s[2]) / len(elig)) if elig else 0.0,
            hard_violations=ex.violations.get(o, 0), gate_violations=len(eng.violations),
            final_inv=ex.ledger.inv[o],
            markout=metrics.markouts(fills, ex.mid_ts, ex.mid_val, int(sim.markout_s * US), T),
            attribution=metrics.decompose(fills, ex.mid_ts, ex.mid_val, inst.subticks, end_mid),
            counters=dict(eng.counters),
            decision_p50_us=dec[len(dec) // 2] / 1000 if dec else 0.0,
            decision_p99_us=dec[min(len(dec) - 1, int(len(dec) * 0.99))] / 1000 if dec else 0.0,
            labelled=eng.feat.labelled, censored_stale=eng.feat.censored_stale,
            open_labels=eng.feat.open_labels(), engine=eng if keep_engines else None)
        results.append(br)
    rec.emit("end", {str(k_): v for k_, v in sorted(ex.ledger.cash.items())},
             {str(k_): v for k_, v in sorted(ex.ledger.inv.items())}, ex.ledger.fee_account)
    rec.close()
    return EpisodeResult(regime, seed, results, rec.digest, k.processed, time.perf_counter() - wall0,
                         ex.ledger.conserved(), ex.trade_count)


def _install_tap(eng: AgentEngine, rec: dict) -> None:
    """Record every delivered event and every decision for causality/parity tests."""
    on_event, decide = eng.on_event, eng.decide

    def ev(e, now):
        rec["events"].append((now, e))
        on_event(e, now)

    def dec(now):
        a = decide(now)
        rec["decisions"].append((now, list(a)))
        return a

    eng.on_event, eng.decide = ev, dec


def single(cfg: Config, name: str, **agent_over) -> BotSpec:
    import dataclasses
    a = dataclasses.replace(cfg.agent, **agent_over) if agent_over else cfg.agent
    return BotSpec(name, a)


def run_suite(cfg: Config, regimes: list[str], seeds: list[int], specs: list[BotSpec]) -> dict:
    """Each spec plays alone in the same exogenous episode. Returns {(name): {(regime, seed): BotResult}}."""
    out: dict = {s.name: {} for s in specs}
    for regime in regimes:
        for seed in seeds:
            for s in specs:
                r = run_episode(cfg, regime, seed, [s])
                out[s.name][(regime, seed)] = r.bots[0]
    return out


def paired_report(results: dict, base: str, name: str, field_: str = "pnl") -> dict:
    diffs: dict[str, list[float]] = {}
    for key, br in results[name].items():
        diffs.setdefault(key[0], []).append(getattr(br, field_) - getattr(results[base][key], field_))
    mean, lo, hi = metrics.paired_bootstrap(diffs)
    return {"mean": mean, "lo": lo, "hi": hi, "n": sum(len(v) for v in diffs.values())}


def aggregate(results: dict, name: str) -> dict:
    rs = list(results[name].values())
    pn = [r.pnl for r in rs]
    tail, tn = metrics.worst_tail_mean(pn)
    n = len(rs)
    return {
        "episodes": n, "pnl_mean": sum(pn) / n, "pnl_sd": metrics.summarize(pn).get("sd", 0.0),
        "worst5_mean": tail, "worst5_n": tn,
        "fills": sum(r.fills for r in rs) / n, "fees": sum(r.fees for r in rs) / n,
        "rms_inv": sum(r.rms_inv for r in rs) / n, "max_dd": sum(r.max_dd for r in rs) / n,
        "uptime": sum(r.uptime for r in rs) / n,
        "hard_violations": sum(r.hard_violations for r in rs),
        "gate_violations": sum(r.gate_violations for r in rs),
        "unliquidated": sum(r.unliquidated for r in rs),
        "zero_fill_episodes": sum(1 for r in rs if r.fills == 0),
        "markout_coverage": _avg([r.markout.get("coverage") for r in rs]),
        "bid_signed_move": _avg([r.markout["bid"]["signed_move"] for r in rs]),
        "ask_signed_move": _avg([r.markout["ask"]["signed_move"] for r in rs]),
    }


def _avg(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None
