"""CHECK 3 stored evidence: packing, task inventory and completeness. Imports neither the simulator nor a policy, so a decision can
be recomputed from files alone."""
from __future__ import annotations

import gzip
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import NamedTuple


class EvidenceError(RuntimeError):
    """A stored file is missing, damaged or belongs to something else."""


def canonical(x) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(x) -> str:
    return hashlib.sha256(canonical(x)).hexdigest()


def clean(r: dict) -> dict:
    """JSON has no NaN. An unscorable P&L is stored as null and stays visible through `scorable`."""
    return {k: None if isinstance(v, float) and not math.isfinite(v) else v for k, v in r.items()}


def pack(obj) -> bytes:
    body = canonical(obj)
    return gzip.compress(canonical({"sha256": hashlib.sha256(body).hexdigest(), "body": body.decode()}), 6, mtime=0)


def unpack(path: Path):
    try:
        d = json.loads(gzip.decompress(Path(path).read_bytes()))
        if hashlib.sha256(d["body"].encode()).hexdigest() != d["sha256"]:
            raise ValueError
        return json.loads(d["body"])
    except FileNotFoundError as e:
        raise EvidenceError(f"missing {path}") from e
    except (OSError, EOFError, ValueError, KeyError, TypeError) as e:
        raise EvidenceError(f"{path} is corrupt; move it away only after finding out why") from e


# ====================================================================== tasks
class Cell(NamedTuple):
    """The identity of one episode: the fields of p4_run.Task that CHECK 3 uses."""
    panel: str
    regime: str
    seed: int
    bots: tuple
    perturb: str = "none"
    lat: tuple = ()

    @property
    def key(self) -> tuple:
        return (self.panel, self.regime, self.seed, self.perturb, "|".join(self.bots), ";".join(f"{n}:{x}" for n, x in self.lat))


def as_cell(t) -> Cell:
    return Cell(t.panel, t.regime, t.seed, tuple(t.bots), t.perturb, tuple(tuple(x) for x in t.lat))


def cells_of(saved: list) -> list[Cell]:
    return [Cell(p, g, s, tuple(b), u, tuple(tuple(x) for x in lat)) for p, g, s, b, u, lat in saved]


def part_digest(tasks: list[Cell]) -> str:
    return digest([list(t) for t in tasks])


def parts_of(tasks: list, chunk: int) -> list[list]:
    return [tasks[i:i + chunk] for i in range(0, len(tasks), chunk)]


def read_shard(path: Path, stamp: str, i: int, tasks: list[Cell]) -> list[dict]:
    d = unpack(path)
    if (d["stamp"], d["part"], d["tasks"]) != (stamp, i, part_digest(tasks)):
        raise EvidenceError(f"{path} belongs to other code, policies or tasks")
    return d["rows"]


def check_dir(shards: Path, n: int) -> None:
    if shards.is_dir():
        extra = {p.name for p in shards.iterdir() if not p.name.startswith(".")} - {f"{i:05d}.json.gz" for i in range(n)}
        if extra:
            raise EvidenceError(f"unexpected files in {shards}: {sorted(extra)[:3]}")


def read_rows(shards: Path, stamp: str, tasks: list[Cell], chunk: int) -> list[dict]:
    """All rows of a finished stage, in task order."""
    parts = parts_of(tasks, chunk)
    check_dir(shards, len(parts))
    return [r for i, p in enumerate(parts) for r in read_shard(shards / f"{i:05d}.json.gz", stamp, i, p)]


# ====================================================================== rows against the task list
NEEDED = ("panel", "regime", "seed", "perturb", "seat", "policy", "bot", "lineup", "lat", "digest", "pnl_sub", "scorable", "hard", "gate", "viol",
          "integrity", "halted", "nonfinite", "clean", "conserved", "checks", "bad_rejects", "rms", "uptime", "lots", "fills")
NUMBERS = ("hard", "gate", "viol", "integrity", "halted", "nonfinite", "checks", "bad_rejects", "rms", "uptime", "lots", "fills")


def row_key(r: dict) -> tuple:
    return (r["panel"], r["regime"], r["seed"], r["perturb"], r["lineup"], r["lat"])


def check_rows(rows: list[dict], tasks: list[Cell]) -> list[str]:
    """Problems that make the evidence incomplete, in words. Empty when every expected seat of every task is there once."""
    bad, want = [], {t.key: t for t in tasks}
    if len(want) != len(tasks):
        bad.append("duplicate tasks")
    if not tasks:
        bad.append("no tasks")
    got = defaultdict(list)
    for i, r in enumerate(rows):
        lack = [k for k in NEEDED if k not in r or (r[k] is None and k != "pnl_sub")]
        lack += [k for k in NUMBERS if k not in lack and not (isinstance(r[k], (int, float)) and math.isfinite(r[k]))]
        if lack:
            bad.append(f"row {i} lacks {lack}")
            continue
        got[row_key(r)].append(r)
    bad += [f"foreign row {c}" for c in sorted(got.keys() - want.keys(), key=str)]
    for c, t in want.items():
        rs = sorted(got.get(c, ()), key=lambda r: r["seat"])
        if [(r["seat"], r["bot"], r["policy"]) for r in rs] != [(i, n, n.split("#")[0]) for i, n in enumerate(t.bots)]:
            bad.append(f"seats of {c} are {[(r['seat'], r['bot']) for r in rs]}")
        elif len({r["digest"] for r in rs}) != 1:
            bad.append(f"the seats of {c} come from different episodes")
        elif any(type(r["pnl_sub"]) is not int for r in rs):
            bad.append(f"no integer score in {c}")
        if len(t.bots) == 2 and t.bots[0] != t.bots[1] and t._replace(bots=t.bots[::-1]).key not in want:
            bad.append(f"{c} has no seat-swapped twin")
    return bad


COUNTERS = ("hard", "gate", "viol", "integrity", "halted", "nonfinite", "bad_rejects")


def unsafe(rows: list[dict]) -> dict[str, int]:
    """Counters that must be zero, over every player. No rows: no evidence of safety, hence an empty dict."""
    n = Counter()
    for r in rows:
        n.update({k: int(r[k]) for k in COUNTERS})
        n.update(unscorable=int(not r["scorable"]), unclean=int(not r["clean"]), unconserved=int(not r["conserved"]), unchecked=int(r["checks"] <= 0))
    return dict(n)


def episodes_of(rows: list[dict], names) -> list[dict]:
    """Every row of the episodes in which one of `names` plays, its rivals included."""
    played = {row_key(r) for r in rows if r["policy"] in names}
    return [r for r in rows if row_key(r) in played]


def quarantine(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """(usable, dropped) matches for diagnosis. A failed match takes its seat-swapped twin with it, within its own panel only."""
    key = lambda r: (r["panel"], r["regime"], r["seed"], r["perturb"], r["lat"], frozenset(r["lineup"].split("|")))
    lost = {key(r) for r in rows if any(unsafe([r]).values())}
    return [r for r in rows if key(r) not in lost], [r for r in rows if key(r) in lost]
