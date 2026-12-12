"""Episode assembly, paired suites and split control."""
from __future__ import annotations

import dataclasses
import hashlib
import math
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

from ..adapters.local import LocalBot
from ..agent.engine import AgentEngine
from ..agent.fillmodel import FillModel
from ..agent.policies import make_policy
from ..config import AgentCfg, Config, LatencyCfg
from ..domain import US
from ..sim.exchange import Exchange
from ..sim.kernel import Kernel, Recorder, RngStreams
from ..sim.participants import BackgroundMaker, InformedTaker, NoiseTaker
from ..sim.scenarios import build_plan
from . import metrics
from .scoring import SCORE_VERSION, liquidate

BOT_OWNER0 = 100


@dataclass
class BotSpec:
    name: str
    cfg: AgentCfg
    fill_model: FillModel | None = None
    latency: LatencyCfg | None = None       # per-bot transport (both directions); None = exchange default
    allow_fallback: bool = False            # explicit S4 -> S3 fallback (never silent)
    rl: object | None = None                # SelectorSpec for the Phase 3 catalogue policies
    factory: object | None = None           # research only: picklable zero-argument policy constructor (never in a bundle)


@dataclass
class BotResult:
    name: str
    policy: str
    pnl: float = 0.0
    pnl_sub: int = 0
    scorable: bool = True
    conserved: bool = True               # the venue ledger of the episode balances
    pnl_liquidated: float = 0.0
    unliquidated: int = 0
    stress_adj: float = 0.0
    terminal_mark_age_s: float = 0.0
    terminal_mark_stale: bool = False
    fills: int = 0
    volume: int = 0
    fees: float = 0.0
    rms_inv: float = 0.0
    max_abs_inv: int = 0
    near_limit_frac: float = 0.0
    max_dd: float = 0.0
    uptime: float = 0.0
    one_sided_frac: float = 0.0
    hard_violations: int = 0
    gate_violations: int = 0
    violation_events: int = 0
    invariant_checks: int = 0
    integrity_incidents: int = 0
    final_inv: int = 0
    live_at_cutoff: int = 0
    agent_active_at_cutoff: int = 0
    pending_risk_at_final: int = 0
    clean_shutdown: bool = True
    shutdown_note: str = ""
    orders_sent: int = 0
    cancels_sent: int = 0
    rejects: int = 0
    markout: dict = field(default_factory=dict)
    attribution: dict = field(default_factory=dict)
    counters: dict = field(default_factory=dict)
    policy_stats: dict = field(default_factory=dict)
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
    post_cutoff_rejects: int = 0
    plan_stats: dict = field(default_factory=dict)


def stable_seed(*parts) -> int:
    return int.from_bytes(hashlib.sha256("/".join(map(str, parts)).encode()).digest()[:6], "big")


def _terminal_mark(ex: Exchange, T: int, stale_s: float):
    """(reference, age_s, stale): the last valid two-sided venue mark at or before T; never hidden F.
    A mark stays valid until the book stops being two-sided, so its age is the time since it ceased
    to be valid (0 if it is still valid at T), not the time since its last change."""
    from bisect import bisect_right
    i = bisect_right(ex.mid_ts, T)
    while i > 0:
        i -= 1
        if ex.mid_val[i] is not None:
            valid_until = ex.mid_ts[i + 1] if i + 1 < len(ex.mid_ts) and ex.mid_ts[i + 1] <= T else T
            age = (T - valid_until) / US
            return ex.mid_val[i], age, age > stale_s
    return None, 0.0, True


def run_episode(cfg: Config, regime: str, seed: int, bots: list[BotSpec], record_path: str | None = None,
                keep_engines: bool = False, tap: dict | None = None, perturb=None, adversary=None) -> EpisodeResult:
    s = EpisodeSession(cfg, regime, seed, bots, record_path, tap, perturb, adversary)
    s.k.run(s.T)
    return s.finalize(keep_engines)


class EpisodeSession:
    """One episode: assembly, the kernel and the single finalization path. `run_episode` runs it straight through;
    the RL environment pauses the same kernel at the learner's decisions. There is no second simulator.

    perturb: scenarios.Perturbation (None = nominal). adversary: sim.adversary.Controller (None = absent).
    Phase 4 evaluation hooks, all inert by default: `plan_transform` maps the fresh plan to another plan before any
    participant registers, `participants` replaces the (maker, noise, informed) constructors with tracing subclasses,
    and `sink` observes the venue event log without entering its hash."""

    def __init__(self, cfg: Config, regime: str, seed: int, bots: list[BotSpec], record_path: str | None = None,
                 tap: dict | None = None, perturb=None, adversary=None, plan_transform=None, participants=None,
                 sink=None) -> None:
        self.wall0 = time.perf_counter()
        if perturb is not None and perturb.jitter_ms > 0:
            cfg = dataclasses.replace(cfg, latency=_jitter(cfg.latency, perturb.jitter_ms))
            bots = [b if b.latency is None else dataclasses.replace(b, latency=_jitter(b.latency, perturb.jitter_ms))
                    for b in bots]
        self.cfg, self.regime, self.seed = cfg, regime, seed
        self.finalized = False
        sim, inst = cfg.sim, cfg.instrument
        plan = build_plan(regime, seed, sim, perturb)
        if adversary is not None:
            if plan_transform is not None or participants is not None:
                raise ValueError("a controlled plan and an adversary cannot be combined")
            plan = adversary.wrap(plan)
        if plan_transform is not None:
            plan = plan_transform(plan)
        T = plan.T_us
        streams = RngStreams(seed)
        k = Kernel()
        rec = Recorder(record_path, sink)
        hard = {BOT_OWNER0 + i: b.cfg.Q for i, b in enumerate(bots)}
        ex = Exchange(k, inst, streams, cfg.latency, rec, hard, {"regime": regime, "seed": seed})
        Maker, Noise, Informed = participants or (
            (BackgroundMaker, NoiseTaker, InformedTaker) if adversary is None else adversary.participants())
        for m in range(sim.n_makers):
            Maker(m, plan, ex, k)
        Noise(plan, ex, k)
        Informed(plan, ex, k)
        if adversary is not None:
            adversary.install(ex, k)
        ex.start_heartbeat(T)

        live: list[tuple[LocalBot, BotSpec]] = []
        for i, spec in enumerate(bots):   # seat i gets arrival precedence 2+i at equal times
            owner = BOT_OWNER0 + i
            policy = (spec.factory() if spec.factory is not None
                      else make_policy(spec.cfg.policy, spec.fill_model, spec.allow_fallback, spec.rl))
            eng = AgentEngine(spec.cfg, inst, policy,
                              seed=stable_seed(seed, spec.name), t_end_us=T, name=spec.name)
            if tap is not None:
                _install_tap(eng, tap.setdefault(spec.name, {"events": [], "decisions": []}))
            bot = LocalBot(spec.name, owner, eng, ex, k, spec.latency or cfg.latency, streams.get(f"bot/{owner}"),
                           2 + i, plan, T)
            bot.start(0)
            live.append((bot, spec))

        samples: dict[int, list] = {b.owner: [] for b, _ in live}
        step = sim.sample_ms * 1000

        def sample(t: int) -> None:
            mid = ex.mid_at(t)
            for bot, spec in live:
                o = bot.owner
                bsd, asd = ex.book.owner_sides(o)
                elig = t < T - int(spec.cfg.final_cancel_s * US)
                eq = (ex.ledger.cash[o] - sim.initial_cash_sub) / inst.subticks + ex.ledger.inv[o] * mid if mid is not None else None
                samples[o].append((eq, ex.ledger.inv[o], bsd and asd, bsd != asd, elig))
            if t + step < T:
                k.at(t + step, sample, t + step, prio=8)

        k.at(step, sample, step, prio=8)
        self.plan, self.T, self.k, self.rec, self.ex, self.live, self.samples = plan, T, k, rec, ex, live, samples

    def finalize(self, keep_engines: bool = False) -> EpisodeResult:
        """Freeze, drain, reconcile, sweep a clone of the book and score. Once."""
        if self.finalized:
            raise RuntimeError("episode already finalized")
        if self.k.t < self.T:
            raise RuntimeError("episode has not reached the cutoff")
        self.finalized = True
        cfg, ex, k, T, rec, live, samples, plan = (self.cfg, self.ex, self.k, self.T, self.rec, self.live, self.samples,
                                                   self.plan)
        sim, inst = cfg.sim, cfg.instrument

        # ---- session cutoff: record state BEFORE any sweep, freeze matching, drain delivered reports
        cut = {}
        for bot, spec in live:
            o = bot.owner
            ex_b, ex_a = ex.book.owner_live[o]
            eng = bot.engine
            cut[o] = {"venue_live": ex_b + ex_a, "agent_active": len(eng.orders.active()),
                      "inv_before_drain": ex.ledger.inv[o]}
        ex.frozen = True
        k.run(T + sim.drain_ms * 1000)
        for bot, spec in live:
            o = bot.owner
            eng = bot.engine
            v_inv, v_cash = ex.ledger.inv[o], ex.ledger.cash[o]
            note = []
            if eng.paused or eng.halted:
                note.append("engine paused/halted at cutoff")
            if eng.ledger.inventory != v_inv:
                note.append(f"inventory agent {eng.ledger.inventory} != venue {v_inv}")
            if eng.ledger.cash_sub != v_cash:
                note.append("cash differs")
            cut[o]["clean"] = not note
            cut[o]["note"] = "; ".join(note)
            cut[o]["active_after_drain"] = len(eng.orders.active())
        for bot, spec in live:
            ex.cancel_owner(bot.owner, T)             # documented close sweep, NOT evidence the agent cancelled

        ref, ref_age, ref_stale = _terminal_mark(ex, T, sim.stale_mark_s)
        results: list[BotResult] = []
        for bot, spec in live:
            o = bot.owner
            eng = bot.engine
            eng.finalize()
            inv_o = ex.ledger.inv[o]
            scorable = not (inv_o != 0 and ref is None)
            if scorable:
                liq = liquidate(ex.book, o, ex.ledger.cash[o], inv_o, inst, ref, sim.stress_ticks, sim.initial_cash_sub)
                pnl_sub, pnl_liq, unl, stress = liq.terminal_pnl_sub, liq.pnl_liquidated, liq.unliquidated, liq.stress_adj
            else:
                pnl_sub, pnl_liq, unl, stress = 0, 0.0, abs(inv_o), 0.0
            fills = ex.fills_by_owner[o]
            sm = samples[o]
            eqs = [0.0] + [s[0] for s in sm if s[0] is not None] + ([pnl_sub / inst.subticks] if scorable else [])
            elig = [s for s in sm if s[4]]
            invs = [abs(s[1]) for s in sm]
            dec = sorted(eng.decision_ns)
            c = eng.counters
            rej = sum(v for k_, v in c.items() if k_.startswith("reject_"))
            br = BotResult(
                name=spec.name, policy=spec.cfg.policy, pnl=(pnl_sub / inst.subticks) if scorable else float("nan"),
                pnl_sub=pnl_sub, scorable=scorable, pnl_liquidated=pnl_liq, unliquidated=unl, stress_adj=stress,
                terminal_mark_age_s=ref_age, terminal_mark_stale=ref_stale, fills=len(fills),
                volume=sum(f[3] for f in fills), fees=sum(f[4] for f in fills) / inst.subticks,
                rms_inv=math.sqrt(sum(s[1] ** 2 for s in sm) / len(sm)) if sm else 0.0,
                max_abs_inv=max(invs) if invs else 0,
                near_limit_frac=(sum(1 for x in invs if x >= 0.8 * spec.cfg.Q) / len(invs)) if invs else 0.0,
                max_dd=metrics.max_drawdown(eqs),
                uptime=(sum(1 for s in elig if s[2]) / len(elig)) if elig else 0.0,
                one_sided_frac=(sum(1 for s in elig if s[3]) / len(elig)) if elig else 0.0,
                hard_violations=ex.violations.get(o, 0), gate_violations=len(eng.violations),
                violation_events=eng.violation_events, invariant_checks=eng.checks_run,
                integrity_incidents=c.get("integrity_incident", 0), final_inv=inv_o,
                live_at_cutoff=cut[o]["venue_live"], agent_active_at_cutoff=cut[o]["agent_active"],
                pending_risk_at_final=eng.pending_risk_at_final, clean_shutdown=cut[o]["clean"],
                shutdown_note=cut[o]["note"], orders_sent=c.get("orders_sent", 0), cancels_sent=c.get("cancels_sent", 0),
                rejects=rej,
                markout=metrics.markouts(fills, ex.mid_ts, ex.mid_val, int(sim.markout_s * US), T, inst.subticks),
                attribution=metrics.decompose(fills, ex.mid_ts, ex.mid_val, inst.subticks, ref,
                                              sim.initial_cash_sub / inst.subticks),
                counters=dict(c), policy_stats=eng.policy_stats(),
                decision_p50_us=dec[len(dec) // 2] / 1000 if dec else 0.0,
                decision_p99_us=dec[min(len(dec) - 1, int(len(dec) * 0.99))] / 1000 if dec else 0.0,
                labelled=eng.feat.labelled, censored_stale=eng.feat.censored_stale,
                open_labels=eng.feat.open_labels(), engine=eng if keep_engines else None)
            results.append(br)
        rec.emit("end", {str(k_): v for k_, v in sorted(ex.ledger.cash.items())},
                 {str(k_): v for k_, v in sorted(ex.ledger.inv.items())}, ex.ledger.fee_account, ex.book.state_digest())
        rec.close()
        for br in results:
            br.conserved = ex.ledger.conserved()
        return EpisodeResult(self.regime, self.seed, results, rec.digest, k.processed, time.perf_counter() - self.wall0,
                             ex.ledger.conserved(), ex.trade_count, ex.post_cutoff_rejects, plan_stats(plan))


def _jitter(lat: LatencyCfg, ms: float) -> LatencyCfg:
    return dataclasses.replace(lat, jitter_ms=max(lat.jitter_ms, ms))


def plan_stats(plan) -> dict:
    """Evidence that a stress actually occurred (jumps, informed arrivals, ...)."""
    dF = [abs(plan.F[i + 1] - plan.F[i]) for i in range(len(plan.F) - 1)]
    return {"informed_arrivals": len(plan.informed), "noise_arrivals": len(plan.noise),
            "big_moves": sum(1 for x in dF if x > 3.0), "max_move": max(dF) if dF else 0.0,
            "burst_steps": sum(1 for b in plan.burst_steps if b), "maker_refreshes": sum(len(m) for m in plan.makers)}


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


def _task(args):
    cfg, regime, seed, spec = args
    r = run_episode(cfg, regime, seed, [spec])
    return spec.name, regime, seed, r.bots[0]


def run_suite(cfg: Config, regimes: list[str], seeds: list[int], specs: list[BotSpec], workers: int | None = None) -> dict:
    """Each spec plays alone in the same exogenous episode. Returns {name: {(regime, seed): BotResult}}.
    Results are identical for any worker count (each episode is a pure function of its inputs)."""
    out: dict = {s.name: {} for s in specs}
    tasks = [(cfg, regime, seed, s) for regime in regimes for seed in seeds for s in specs]
    if workers and workers > 1 and len(tasks) > 4:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for name, regime, seed, br in pool.map(_task, tasks, chunksize=max(1, len(tasks) // (workers * 8))):
                out[name][(regime, seed)] = br
    else:
        for t in tasks:
            name, regime, seed, br = _task(t)
            out[name][(regime, seed)] = br
    return out


def paired_report(results: dict, base: str, name: str, field_: str = "pnl", cluster: str = "regime") -> dict:
    """cluster='regime': stratified bootstrap within regime; cluster='seed': resample whole seeds
    (a seed shared across regimes may induce dependence), the conservative choice."""
    diffs: dict = {}
    for key, br in results[name].items():
        d = getattr(br, field_) - getattr(results[base][key], field_)
        diffs.setdefault(key[0] if cluster == "regime" else key[1], []).append(d)
    if cluster == "regime":
        mean, lo, hi = metrics.paired_bootstrap(diffs)
    else:
        mean, lo, hi = metrics.cluster_bootstrap(diffs)
    return {"mean": mean, "lo": lo, "hi": hi, "n": sum(len(v) for v in diffs.values()), "cluster": cluster}


def aggregate(results: dict, name: str) -> dict:
    rs = list(results[name].values())
    ok = [r for r in rs if r.scorable]
    pn = [r.pnl for r in ok]
    tail, tn = metrics.worst_tail_mean(pn)
    n = max(1, len(rs))
    fills = sum(r.fills for r in rs)
    sent = sum(r.orders_sent for r in rs)
    return {
        "episodes": len(rs), "unscorable": len(rs) - len(ok),
        "pnl_mean": sum(pn) / len(pn) if pn else float("nan"),
        "pnl_median": metrics.percentile(pn, 0.5) if pn else float("nan"),
        "pnl_sd": metrics.summarize(pn).get("sd", 0.0), "sharpe_like": metrics.sharpe_like(pn),
        "win_frac": sum(1 for x in pn if x > 0) / len(pn) if pn else float("nan"),
        "worst5_mean": tail, "worst5_n": tn,
        "fills": fills / n, "fees": sum(r.fees for r in rs) / n,
        "rms_inv": sum(r.rms_inv for r in rs) / n, "max_abs_inv": max((r.max_abs_inv for r in rs), default=0),
        "near_limit_frac": sum(r.near_limit_frac for r in rs) / n,
        "max_dd": sum(r.max_dd for r in rs) / n,
        "uptime": sum(r.uptime for r in rs) / n, "one_sided_frac": sum(r.one_sided_frac for r in rs) / n,
        "hard_violations": sum(r.hard_violations for r in rs),
        "gate_violations": sum(r.gate_violations for r in rs),
        "violation_events": sum(r.violation_events for r in rs),
        "invariant_checks_min": min((r.invariant_checks for r in rs), default=0),
        "invariant_checks_total": sum(r.invariant_checks for r in rs),
        "integrity_incidents": sum(r.integrity_incidents for r in rs),
        "unclean_shutdowns": sum(1 for r in rs if not r.clean_shutdown),
        "unliquidated": sum(r.unliquidated for r in rs),
        "zero_fill_episodes": sum(1 for r in rs if r.fills == 0),
        "orders_sent": sent / n, "cancels_sent": sum(r.cancels_sent for r in rs) / n,
        "rejects": sum(r.rejects for r in rs), "fill_per_order": (fills / sent) if sent else None,
        "markout_coverage": _avg([r.markout.get("coverage") for r in rs]),
        "bid_signed_move": _avg([r.markout["bid"]["signed_move"] for r in rs]),
        "ask_signed_move": _avg([r.markout["ask"]["signed_move"] for r in rs]),
        "bid_net_markout_lw": _avg([r.markout["bid"]["net_markout_lot_weighted"] for r in rs]),
        "ask_net_markout_lw": _avg([r.markout["ask"]["net_markout_lot_weighted"] for r in rs]),
        "score_version": SCORE_VERSION,
    }


def _avg(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None
