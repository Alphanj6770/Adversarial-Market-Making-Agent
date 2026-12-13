"""Phase 4 episode jobs: one flat row per bot and episode, computed in worker processes, stored in resumable shards.

A row holds exact numerators and denominators; every statistic is computed later, from rows only (p4_stats)."""
from __future__ import annotations

import dataclasses
import gzip
import hashlib
import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from multiprocessing import get_context
from pathlib import Path

from ..config import Config, LatencyCfg
from ..rl.domain_randomization import STRESS_BOUNDS, TRAIN_BOUNDS, sample
from ..sim.scenarios import Perturbation
from . import attribution as att
from . import flow_sweep as fs
from .p4_config import StageError, origin, stamp_of
from .runner import BOT_OWNER0, BotSpec, EpisodeSession

PERTURB = {"stress": STRESS_BOUNDS, "train": TRAIN_BOUNDS}


@dataclass(frozen=True)
class Task:
    """One episode. `bots` are names in seat order; a name may carry a '#2' suffix for self-play."""
    panel: str
    regime: str
    seed: int
    bots: tuple
    perturb: str = "none"                       # none | train | stress: the cell's market is a pure function of (seed, regime)
    flow: str = ""                              # name of a controlled-flow cell
    lat: tuple = ()                             # ((bot name, scenario), ...): latency belongs to a bot, not to a seat
    detail: bool = False                        # also return fill rows

    @property
    def cell(self) -> str:
        return self.flow or self.regime


LATENCY = {"slow_cancel": dict(cancel_ms=300.0), "slow_feed": dict(book_ms=25.0, trade_ms=25.0)}    # +300 ms / +20 ms


def base_name(n: str) -> str:
    return n.split("#")[0]


def latency(cfg: Config, tag: str) -> LatencyCfg:
    d = LATENCY[tag]
    return dataclasses.replace(cfg.latency, **{k: getattr(cfg.latency, k) + (v if k == "cancel_ms" else 20.0) for k, v in d.items()})


def perturbation(t: Task) -> Perturbation | None:
    if t.flow:
        c = fs.CELLS[t.flow]
        return Perturbation(vol=c.vol, size=c.size) if (c.vol, c.size) != (1.0, 1.0) else None
    return None if t.perturb == "none" else sample(t.seed, t.regime, PERTURB[t.perturb])


def inside_training_support(p: Perturbation | None) -> bool | None:
    if p is None:
        return None
    ok = all(TRAIN_BOUNDS[n][0] <= getattr(p, n) <= TRAIN_BOUNDS[n][1] for n in ("vol", "drift", "noise", "informed", "refresh",
                                                                                "size", "jitter_ms"))
    return ok and p.cancel_ms in TRAIN_BOUNDS["cancel_ms"]


def run_task(cfg: Config, specs: dict[str, BotSpec], t: Task, observe=None) -> list[dict]:
    """observe(session, trace) may attach passive observers and returns f(seat, fills) -> extra row fields. Inert by default."""
    lat = dict(t.lat)
    bots = [dataclasses.replace(specs[base_name(n)], name=n, latency=latency(cfg, lat[n]) if n in lat else specs[base_name(n)].latency)
            for n in t.bots]
    trace, log, kw = att.VenueTrace(), [], {}
    if t.flow:
        kw = {"plan_transform": fs.plan_transform(fs.CELLS[t.flow], t.seed), "participants": fs.traced(log)}
    pert = perturbation(t)
    s = EpisodeSession(cfg, t.regime, t.seed, bots, perturb=pert, sink=trace, **kw)
    widths = [_watch_quotes(b.engine) for b, _ in s.live]
    extra = observe(s, trace) if observe is not None else None
    s.k.run(s.T)
    r = s.finalize()
    out = []
    for i, b in enumerate(r.bots):
        o, c = BOT_OWNER0 + i, b.counters
        fills = att.fill_rows(s, o, trace)
        rec = att.reconcile(s, o, fills, b.pnl_sub) if b.scorable else None
        if rec is not None and abs(rec["identity_error"]) > att.ABS_TOL:
            raise AssertionError(f"wealth identity broken by {rec['identity_error']}")
        w = widths[i]
        row = {"panel": t.panel, "cell": t.cell, "regime": t.regime, "seed": t.seed, "perturb": t.perturb, "seat": i,
               "policy": base_name(b.name), "bot": b.name, "lineup": "|".join(t.bots), "lat": ";".join(f"{n}:{x}" for n, x in t.lat),
               "in_support": inside_training_support(pert), "digest": r.digest[:16],
               "pnl_sub": b.pnl_sub, "pnl": b.pnl, "scorable": b.scorable, "fills": b.fills, "lots": b.volume, "fees": b.fees,
               "rms": b.rms_inv, "max_q": b.max_abs_inv, "max_dd": b.max_dd, "uptime": b.uptime, "one_sided": b.one_sided_frac,
               "hard": b.hard_violations, "gate": b.gate_violations, "viol": b.violation_events, "integrity": b.integrity_incidents,
               "halted": c.get("halted", 0), "clean": b.clean_shutdown, "nonfinite": b.policy_stats.get("nonfinite_withdraw", 0),
               "checks": b.invariant_checks, "conserved": r.book_conserved, "orders": b.orders_sent, "cancels": b.cancels_sent,
               "snapshots": c.get("snapshots_requested", 0), "rejects": b.rejects, "unliquidated": b.unliquidated,
               "stress_adj": b.stress_adj, "final_inv": b.final_inv, "mark_age_s": b.terminal_mark_age_s,
               "width_sum": w[0], "two_sided": w[1], "decisions": w[2],
               "f_edge": rec and rec["edge"], "f_reval": rec and rec["revaluation"], "f_liq": rec and rec["liquidation"],
               **att.inventory_path(fills, s.T), **att.aggregate(fills)}
        if t.flow:
            row.update(att.attempt_counts(log, trace, fills))
        if extra is not None:
            row.update(extra(i, fills))
        if t.detail:
            row["_fills"] = fills
        out.append(row)
    return out


def _watch_quotes(eng) -> list:
    """Evaluation-only tally of the desired two-sided width. Reads the quote the policy already returned."""
    acc, finish = [0.0, 0, 0], eng.finish

    def wrapped(p, quote):
        acc[2] += 1
        if quote is not None and quote.bid_px is not None and quote.ask_px is not None and quote.bid_sz and quote.ask_sz:
            acc[0] += quote.ask_px - quote.bid_px
            acc[1] += 1
        return finish(p, quote)

    eng.finish = wrapped
    return acc


# ====================================================================== parallel, resumable execution
_W: dict = {}


def _init(cfg, specs) -> None:
    _W.update(cfg=cfg, specs=specs)


def _chunk(args):
    i, tasks = args
    return i, [row for t in tasks for row in run_task(_W["cfg"], _W["specs"], t)]


def default_workers() -> int:
    return max(1, (os.cpu_count() or 2) - 1)


def task_hash(tasks: list[Task]) -> str:
    return hashlib.sha256(json.dumps([dataclasses.astuple(t) for t in tasks], separators=(",", ":")).encode()).hexdigest()


@dataclass
class Progress:
    chunks: int = 0
    resumed: int = 0
    files: list = field(default_factory=list)


def code_guard(ctx: dict, want: str | None = None):
    """A check that the source on disk is still the source this process started from (and the locked one, if given)."""
    def check() -> None:
        now = ctx["rehash"]()
        if now != ctx["code"] or (want is not None and now != want):
            raise StageError("the source code changed during the run; the running chunk is discarded")
    return check


def play(p, ctx: dict, bots: dict[str, BotSpec], tasks: list[Task], shards: Path, chunk: int = 24) -> tuple[list[dict], dict]:
    """Run tasks for a stage before the lock -> (rows, origin). Shards are stamped with the configuration, the code and the
    content of every policy in the tasks, so a rerun after any change cannot pick up old results."""
    o = origin(p.cfg, ctx["code"], {n: bots[n] for n in {base_name(n) for t in tasks for n in t.bots}})
    rows, _ = run_tasks(p.cfg, bots, tasks, p.workers, shards, stamp_of(o), chunk, code_guard(ctx))
    return rows, o


def run_tasks(cfg: Config, specs: dict[str, BotSpec], tasks: list[Task], workers: int, shards: Path | None = None,
              stamp: str = "", chunk: int = 24, guard=None) -> tuple[list[dict], Progress]:
    """Rows in task order, identical for any worker count. With `shards`, every finished chunk is written atomically and
    an interrupted run continues from the chunks whose stamp and task hash match; anything else is refused. `guard` runs
    before the first episode and before each chunk is stored, and raises if the chunk must not be trusted."""
    if len(set(tasks)) != len(tasks):
        raise ValueError("duplicate evaluation cells")
    missing = {base_name(n) for t in tasks for n in t.bots} - set(specs)
    if missing:
        raise ValueError(f"no bot for {sorted(missing)}")
    parts = [tasks[i:i + chunk] for i in range(0, len(tasks), chunk)]
    done: dict[int, list] = {}
    pr = Progress(len(parts))
    if shards is not None:
        shards.mkdir(parents=True, exist_ok=True)
        for i, p in enumerate(parts):
            f = shards / f"{i:05d}.json.gz"
            if f.exists():
                d = json.loads(gzip.decompress(f.read_bytes()))
                if d["stamp"] != stamp or d["tasks"] != task_hash(p):
                    raise StageError(f"{f} was made by other code, policies, configuration or tasks; move its directory away to start again")
                done[i] = d["rows"]
                pr.resumed += 1
    todo = [(i, p) for i, p in enumerate(parts) if i not in done]

    if guard:
        guard()

    def keep(i, rows):
        if guard:
            guard()
        done[i] = rows
        if shards is not None:
            f = shards / f"{i:05d}.json.gz"
            tmp = f.with_suffix(".tmp")                               # one writer per run directory, see phase4.run_stage
            tmp.write_bytes(gzip.compress(json.dumps({"stamp": stamp, "tasks": task_hash(parts[i]), "rows": rows}).encode(), 5, mtime=0))
            os.replace(tmp, f)

    if workers <= 1 or len(todo) <= 1:
        _init(cfg, specs)
        for a in todo:
            keep(*_chunk(a))
    else:
        with ProcessPoolExecutor(workers, mp_context=get_context("spawn"), initializer=_init, initargs=(cfg, specs)) as ex:
            for i, rows in ex.map(_chunk, todo):
                keep(i, rows)
    return [r for i in range(len(parts)) for r in done[i]], pr


def finite_rows(rows: list[dict]) -> None:
    for r in rows:
        for k, v in r.items():
            if isinstance(v, float) and not math.isfinite(v) and k != "pnl":
                raise ValueError(f"non-finite {k} in a result row")
