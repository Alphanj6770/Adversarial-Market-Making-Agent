"""CHECK 3 evidence collection: which seeds may still be used, what exactly ran, and resumable execution. Stored files are read and
checked in check3_rows, which needs no simulator.

    state/seed_claims.jsonl   append-only, outside every run directory, shared by all future studies (AEGISMM_STATE overrides
                              its directory for several checkouts). A range is a pair of numbers; names protect nothing
    shards                    checksummed chunks, stamped with source, configuration, policies and stage"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import os
import re
import time
import tomllib
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

from . import check3_trace
from .check3_rows import as_cell, check_dir, clean, digest, pack, part_digest, parts_of, read_shard
from .p4_config import BOOT_SEED, HISTORICAL, ROOT, StageError, exclusive, write_bytes
from .p4_run import Task, base_name

HISTORY = (*HISTORICAL, (410_001, 490_020), (BOOT_SEED, BOOT_SEED))      # all of it, opened or not
SHIFT, MAX_SHIFTS = 100_000, 20
REPORT_ONLY = {"evaluation/check3_report.py"}                            # formatting; cannot change evidence


def overlap(a, b) -> bool:
    return a[0] <= b[1] and b[0] <= a[1]


# ====================================================================== seed claims
class Claims:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path(os.environ.get("AEGISMM_STATE") or ROOT / "state") / "seed_claims.jsonl"

    def entries(self) -> list[dict]:
        if not self.path.is_file():
            return []
        out = []
        for i, line in enumerate(self.path.read_text().splitlines(), 1):
            try:
                e = json.loads(line)
                lo, hi = e["range"]
                if e["kind"] not in ("reserve", "open") or type(lo) is not int or type(hi) is not int or lo > hi or not e["study"] or not e["name"]:
                    raise ValueError
            except (ValueError, KeyError, TypeError) as err:
                raise StageError(f"line {i} of {self.path} is damaged; every seed stays closed until it is repaired") from err
            out.append(e)
        return out

    def _append(self, f, rows: list[dict]) -> None:
        f.seek(0, 2)
        f.write("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
        f.flush()
        os.fsync(f.fileno())

    def reserve(self, study: str, blocks: dict[str, list[int]], known, meta: dict) -> dict[str, list[int]]:
        """The first shift of the whole allocation that touches neither `known` intervals nor another claim. One step under
        the lock: audit, choice and reservation. A study that already holds a reservation gets the same one back."""
        with exclusive(self.path, wait=True) as f:
            mine = {e["name"]: e["range"] for e in self.entries() if e["study"] == study and e["kind"] == "reserve"}
            want = digest(blocks)
            if mine:
                if any(e["proposal"] != want for e in self.entries() if e["study"] == study and e["kind"] == "reserve"):
                    raise StageError(f"study {study} already reserved another allocation")
                return mine
            rs = list(blocks.values())
            if any(overlap(a, b) for i, a in enumerate(rs) for b in rs[:i]):
                raise StageError("the proposed blocks overlap each other")
            taken = [tuple(r) for r in known] + [tuple(e["range"]) for e in self.entries()]
            for k in range(MAX_SHIFTS):
                at = {n: [lo + k * SHIFT, hi + k * SHIFT] for n, (lo, hi) in blocks.items()}
                if not any(overlap(r, t) for r in at.values() for t in taken):
                    now = time.strftime("%Y-%m-%dT%H:%M:%S%z")
                    self._append(f, [{"kind": "reserve", "study": study, "name": n, "range": r, "shift": k * SHIFT, "proposal": want, "at": now, **meta}
                                     for n, r in at.items()])
                    return at
        raise StageError("no free block of seeds found")

    def open(self, study: str, name: str, used: list[int], stamp: str, tasks: str) -> None:
        """Spends `used` before the first episode. The same stamp, range and task list may resume; nothing else may."""
        e = {"kind": "open", "study": study, "name": name, "range": list(used), "stamp": stamp, "tasks": tasks, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        with exclusive(self.path, wait=True) as f:
            rows = self.entries()
            own = [r for r in rows if r["kind"] == "reserve" and r["study"] == study and r["name"] == name]
            if len(own) != 1 or not (own[0]["range"][0] <= used[0] <= used[1] <= own[0]["range"][1]):
                raise StageError(f"{name} {used} lies outside the reservation of {study}")
            for r in rows:
                if not overlap(r["range"], used) or r is own[0]:
                    continue
                if r["kind"] == "open" and all(r.get(k) == e[k] for k in ("study", "name", "range", "stamp", "tasks")):
                    return
                raise StageError(f"seeds {used} were {'opened' if r['kind'] == 'open' else 'reserved'} at {r['at']} by {r['study']}/{r['name']} "
                                 "for something else; they are spent")
            self._append(f, [e])


def inventory(root: Path = ROOT, window=(800_000, 10**7)) -> dict:
    """Every seed use that can be seen from this checkout. `conflicts` are numbers in the window of new studies."""
    src, hits = [{"source": "declared history", "range": list(r)} for r in HISTORY], []
    for p in sorted((root / "configs").glob("*.toml")):
        if p.name == "research-check3.toml":
            continue
        xs = sorted(_ints(tomllib.loads(p.read_text())))
        src.append({"source": str(p.relative_to(root)), "numbers": len(xs), "max": max(xs, default=None)})
        hits += [(str(p.relative_to(root)), x) for x in xs if window[0] <= x <= window[1] and x % 10_000]
    for p in sorted((root / "results").rglob("spent_seeds.jsonl")):
        rs = [json.loads(x)["range"] for x in p.read_text().splitlines()]
        src.append({"source": str(p.relative_to(root)), "ranges": rs})
        hits += [(str(p.relative_to(root)), r[1]) for r in rs if r[1] >= window[0]]
    tables = 0
    for base in ("results", "runs"):
        for p in sorted((root / base).rglob("*.csv*")) if (root / base).is_dir() else []:
            if "check3" in p.parts:
                continue
            raw = gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()
            rd = csv.DictReader(io.StringIO(raw.decode(errors="replace")))
            if "seed" not in (rd.fieldnames or ()):
                continue
            tables += 1
            top = max((int(float(r["seed"])) for r in rd if r["seed"]), default=0)
            if top >= window[0]:
                hits.append((str(p.relative_to(root)), top))
    dirs = sorted(str(p.relative_to(root)) for p in (root / "runs").glob("*")) if (root / "runs").is_dir() else []
    text = re.compile(r"(?<![\w.])(8[1-9]\d{4}|9\d{5})(?![\w.])")
    for d in ("src", "scripts"):
        for p in (root / d).rglob("*.py"):
            hits += [(str(p.relative_to(root)), int(x)) for x in text.findall(p.read_text()) if "check3" not in p.name]
    return {"sources": src, "tables_scanned": tables, "run_directories": dirs, "conflicts": sorted(set(hits)),
            "unobservable": "runs on other machines or in deleted directories cannot be seen; the history above lists every range the repository declares"}


def _ints(x) -> set[int]:
    if isinstance(x, dict):
        return set().union(*map(_ints, x.values())) if x else set()
    if isinstance(x, list):
        return set().union(*map(_ints, x)) if x else set()
    return {x} if type(x) is int else set()


# ====================================================================== source
def snapshot(files: list[Path], root: Path = ROOT) -> dict:
    """Hashes of the package as it is on disk, committed or not, without the report writer, plus the given files."""
    pkg = root / "src" / "aegismm"
    ps = [p for p in sorted(pkg.rglob("*.py")) if str(p.relative_to(pkg)) not in REPORT_ONLY] + [root / "uv.lock", root / "pyproject.toml", *files]
    d = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in ps}
    return {"files": d, "sha256": digest(d)}


# ====================================================================== running
_W: dict = {}


def _init(cfg, specs) -> None:
    _W.update(cfg=cfg, specs=specs)


def _chunk(a):
    i, tasks = a
    return i, [clean(r) for t in tasks for r in check3_trace.play(_W["cfg"], _W["specs"], t)]


def run_tasks(cfg, specs: dict, tasks: list[Task], workers: int, shards: Path, stamp: str, guard=None, deadline: float | None = None,
              chunk: int = 24) -> list[dict]:
    """Rows in task order. Finished chunks are verified and reused, missing ones are run. `guard` runs before every store."""
    if len(set(tasks)) != len(tasks):
        raise StageError("duplicate tasks")
    missing = {base_name(n) for t in tasks for n in t.bots} - set(specs)
    if missing:
        raise StageError(f"no bot for {sorted(missing)}")
    parts, ids = parts_of(tasks, chunk), parts_of([as_cell(t) for t in tasks], chunk)
    file = lambda i: shards / f"{i:05d}.json.gz"
    check_dir(shards, len(parts))
    done = {i: read_shard(file(i), stamp, i, ids[i]) for i in range(len(parts)) if file(i).exists()}
    todo = [(i, p) for i, p in enumerate(parts) if i not in done]

    def keep(i, rows):
        if guard:
            guard()
        if deadline is not None and time.time() > deadline:
            raise StageError("the time budget is used up; finished chunks are kept, no partial result is evaluated")
        write_bytes(file(i), pack({"stamp": stamp, "part": i, "tasks": part_digest(ids[i]), "rows": rows}))
        done[i] = rows
    if guard:
        guard()
    if workers <= 1 or len(todo) <= 1:
        _init(cfg, specs)
        for a in todo:
            keep(*_chunk(a))
    else:
        with ProcessPoolExecutor(workers, mp_context=get_context("spawn"), initializer=_init, initargs=(cfg, specs)) as ex:
            try:
                for i, rows in ex.map(_chunk, todo):
                    keep(i, rows)
            except BaseException:
                ex.shutdown(wait=False, cancel_futures=True)
                raise
    return [r for i in range(len(parts)) for r in done[i]]
