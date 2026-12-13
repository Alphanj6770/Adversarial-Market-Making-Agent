"""CHECK 4 stored evidence. Like check3_rows it imports neither the simulator nor a policy.

Two things differ from CHECK 3. The identity of an episode includes the controlled-flow cell: without it the pi20 and pi50 episodes of one
seed share a key. And a row is checked field by field with exact types before anything is added up, so a wrong type or an impossible value
cannot be rounded into a pass or cancelled by another row."""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import NamedTuple

from .check3_rows import EvidenceError, check_dir, digest, parts_of, unpack

Q, SESSION_S, SUBTICKS, MAKER_FEE_SUB = 10, 150.0, 100, 10
IDENTITY_TOL = 1e-7


class Cell(NamedTuple):
    """Every field of p4_run.Task that CHECK 4 uses."""
    panel: str
    regime: str
    seed: int
    bots: tuple
    perturb: str = "none"
    flow: str = ""
    lat: tuple = ()

    @property
    def id(self) -> str:
        return digest(list(self))


def as_cell(t) -> Cell:
    return Cell(t.panel, t.regime, t.seed, tuple(t.bots), t.perturb, t.flow, tuple(tuple(x) for x in t.lat))


def cells_of(saved: list) -> list[Cell]:
    return [Cell(p, g, s, tuple(b), u, f, tuple(tuple(x) for x in lat)) for p, g, s, b, u, f, lat in saved]


def part_digest(cells: list[Cell]) -> str:
    return digest([list(c) for c in cells])


def read_shard(path: Path, stamp: str, i: int, cells: list[Cell]) -> list[dict]:
    d = unpack(path)
    if (d["stamp"], d["part"], d["tasks"]) != (stamp, i, part_digest(cells)):
        raise EvidenceError(f"{path} belongs to other code, policies or tasks")
    return d["rows"]


def read_rows(shards: Path, stamp: str, cells: list[Cell], chunk: int) -> list[dict]:
    parts = parts_of(cells, chunk)
    check_dir(shards, len(parts))
    return [r for i, p in enumerate(parts) for r in read_shard(shards / f"{i:05d}.json.gz", stamp, i, p)]


# ====================================================================== one row
ZERO = ("hard", "gate", "viol", "integrity", "halted", "nonfinite", "bad_rejects", "taker_fills")        # any nonzero value is a failure
TRUE = ("clean", "scorable", "conserved")
COUNTS = (*ZERO, "would_cross", "checks", "lots", "fills", "orders", "cancels", "snapshots", "decisions", "max_q", "max_q_event", "unliquidated",
          "resting_at_cutoff", "active_at_cutoff", "active_after_drain", "late_commands", "raced_before", "raced_at", "raced_after", "clocks", "overlap_clocks",
          "new_overlap", "enlarging")
NUMBERS = ("pnl", "fees", "rms", "uptime", "one_sided", "max_dd", "int_q2", "t_ge5", "t_gt5", "f_edge", "f_reval", "f_liq", "edge_informed", "edge_noise",
           "stress_adj", "width_sum", "peak_reach")
TEXT = ("panel", "regime", "perturb", "flow", "policy", "bot", "lineup", "lat", "task", "digest", "rec_digest", "plan")
INTS = ("seed", "seat", "pnl_sub", "final_inv")


def problem_of(r: dict) -> str | None:
    """What is wrong with one player's row, taken alone. None: complete, typed, finite, consistent and safe."""
    if type(r) is not dict:
        return "not an object"
    for names, ok, what in ((TEXT, lambda v: type(v) is str, "text"), (INTS, lambda v: type(v) is int, "an integer"),
                            (COUNTS, lambda v: type(v) is int and v >= 0, "a count"), (TRUE, lambda v: type(v) is bool, "a boolean"),
                            (NUMBERS, lambda v: type(v) in (int, float) and math.isfinite(v), "a finite number")):
        for k in names:
            if k not in r:
                return f"{k} is missing"
            if not ok(r[k]):
                return f"{k}={r[k]!r} is not {what}"
    for k in ZERO:
        if r[k]:
            return f"unsafe: {k}={r[k]}"
    for k in TRUE:
        if r[k] is not True:
            return f"unsafe: {k} is false"
    if r["checks"] < 1 or r["decisions"] < 1:
        return "unsafe: nothing was checked or decided"
    if not (0 <= r["uptime"] <= 1 and 0 <= r["one_sided"] <= 1 and r["uptime"] + r["one_sided"] <= 1 + 1e-12):
        return "uptime is not a fraction"
    if not (0 <= r["rms"] <= r["max_q"] + 1e-12 and r["max_q"] <= r["max_q_event"] <= Q and abs(r["final_inv"]) <= r["max_q_event"]):
        return "inventory statistics contradict each other"
    if not (0 <= r["int_q2"] <= SESSION_S * r["max_q_event"] ** 2 + 1e-6 and 0 <= r["t_gt5"] <= r["t_ge5"] <= SESSION_S + 1e-9 and r["max_dd"] >= 0):
        return "event-time exposure is impossible"
    if r["lots"] != r["fills"]:
        return "one-lot makers trade one lot per fill"
    if r["raced_before"] + r["raced_at"] + r["raced_after"] > r["fills"]:
        return "more raced fills than fills"
    if r["fills"] > r["orders"] or r["cancels"] > r["orders"]:
        return "more fills or cancels than orders"
    if round(r["fees"] * SUBTICKS) != r["lots"] * MAKER_FEE_SUB or abs(r["fees"] * SUBTICKS - r["lots"] * MAKER_FEE_SUB) > 1e-6:
        return "fees differ from lots times the maker fee"
    if r["pnl"] != r["pnl_sub"] / SUBTICKS:
        return "P&L differs from its subticks"
    if abs(r["pnl"] - math.fsum((r["f_edge"], r["f_reval"], r["f_liq"]))) > IDENTITY_TOL:
        return "P&L is not edge plus revaluation plus liquidation"
    if abs(r["final_inv"] - r["lots"]) % 2 or r["unliquidated"] > abs(r["final_inv"]) or r["active_after_drain"] > r["active_at_cutoff"]:
        return "terminal quantities contradict each other"
    return None


# ====================================================================== all rows against the task list
COPY = "opp_h"                                                                 # a second, separate H
MIRRORED = "c4_core"                                                           # the only competition panel with equal latencies


def check_rows(rows: list[dict], cells: list[Cell], focals) -> list[str]:
    """Why the stage cannot be used, in words. Empty: every expected seat of every task once, each row sound, twins present."""
    bad, want = [], {c.id: c for c in cells}
    if not cells:
        bad.append("no tasks")
    if len(want) != len(cells):
        bad.append("duplicate tasks")
    got = defaultdict(list)
    for i, r in enumerate(rows):
        p = problem_of(r)
        if p:
            bad.append(f"row {i} ({r.get('policy') if type(r) is dict else '?'}): {p}")
            continue
        c = want.get(r["task"])
        if c is None:
            bad.append(f"row {i} belongs to no expected task")
        elif (r["panel"], r["regime"], r["seed"], r["perturb"], r["flow"], r["lineup"], r["lat"]) != (
                c.panel, c.regime, c.seed, c.perturb, c.flow, "|".join(c.bots), ";".join(f"{n}:{x}" for n, x in c.lat)):
            bad.append(f"row {i} carries the identity of another task")
        else:
            got[r["task"]].append(r)
    plans = defaultdict(set)
    for k, c in want.items():
        rs = sorted(got.get(k, ()), key=lambda r: r["seat"])
        if [(r["seat"], r["bot"], r["policy"]) for r in rs] != [(i, n, n) for i, n in enumerate(c.bots)]:
            bad.append(f"seats of {tuple(c)} are {[(r['seat'], r['bot']) for r in rs]}")
            continue
        if len({(r["rec_digest"], r["plan"]) for r in rs}) != 1 or any(len(r["rec_digest"]) != 64 or not r["rec_digest"].startswith(r["digest"]) for r in rs):
            bad.append(f"the seats of {tuple(c)} come from different episodes")
        plans[c.panel, c.regime, c.seed, c.perturb, c.flow].add(rs[0]["plan"])
        if sum(n in focals for n in c.bots) != 1:
            bad.append(f"{tuple(c)} has no single focal policy")
        if len(c.bots) > 2 or len(set(c.bots)) != len(c.bots):
            bad.append(f"{tuple(c)} is no match of two players")
        if len(c.bots) == 2 and c._replace(bots=c.bots[::-1]).id not in want:
            bad.append(f"{tuple(c)} has no seat-swapped twin")
    bad += [f"{k} was played on {len(v)} different exogenous plans" for k, v in plans.items() if len(v) != 1]
    for k, c in want.items():                                                  # identical copies with equal latency: swapping seats swaps the results
        if c.panel == MIRRORED and c.bots == ("H", COPY) and not bad:
            a, b = ({r["bot"]: r["pnl_sub"] for r in got[x.id]} for x in (c, c._replace(bots=c.bots[::-1])))
            if (a["H"], a[COPY]) != (b[COPY], b["H"]):
                bad.append(f"self-play of H is not symmetric at {c.regime}/{c.seed}")
    return bad


def safety_counts(rows: list[dict]) -> dict[str, int]:
    """For the report only; the decision uses check_rows."""
    n = Counter(dict.fromkeys((*ZERO, "unclean", "unscorable", "unconserved", "would_cross"), 0))
    for r in rows:
        n.update({k: r[k] for k in (*ZERO, "would_cross")})
        n.update(unclean=int(not r["clean"]), unscorable=int(not r["scorable"]), unconserved=int(not r["conserved"]))
    return dict(n)
