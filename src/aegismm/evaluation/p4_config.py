"""Strict configuration of Phase 4: schema, seed ledger, frozen inputs. Nothing here runs an episode."""
from __future__ import annotations

import contextlib
import dataclasses
import functools
import hashlib
import json
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ..agent.bundle import load_bundle
from ..agent.fillmodel import FillModel
from ..config import Config, config_hash
from .p4_stats import BOOT_SEED, B_MEAN, B_TAIL, GATES
from .runner import BotSpec

ROOT = Path(__file__).resolve().parents[3]
SCHEMA = "p4.v1"
SPLITS = ("debug", "train", "fit", "holdout", "select", "validate_b", "pilot", "validate", "replicas", "locked", "locked_b",
          "flow", "match", "load")
LOCKED = ("locked", "locked_b", "flow", "match")
# every seed of Phases 1 to 3, including retired tests, pilots and optimizer replicas
HISTORICAL = ((1, 8), (101, 108), (1000, 1012), (2000, 2024), (3001, 3016), (4001, 4030), (5000, 5030), (10001, 11999),
              (12001, 12080), (13001, 13100), (14001, 14040), (15001, 15010), (90001, 90020))
# what the published study looked at while it was being developed: good for development, worthless as a judge
EXAMINED = {"debug": (410001, 410020), "train": (420001, 422500), "fit": (422501, 422560), "holdout": (422561, 422600),
            "select": (424001, 424040), "pilot": (430001, 430040)}
JUDGES = ("validate", "validate_b", *LOCKED)
TRAIN_KEYS = {"episodes", "replicas", "pilot_replicas", "gamma", "lam_inventory", "lam_message", "randomize", "opponent"}
# the published study declared these but never opened them; its registry lines predate the `reserves` field
PUBLISHED_LOCK = "bcaaccd07f7629fdbb94b4b347b2bc0a788310b5c88cb2f82e8aacf4e8efa3d0"
PUBLISHED_RESERVES = {"locked": [460001, 460400], "locked_b": [465001, 465200]}
INFER_KEYS = {"bootstrap_seed", "bootstrap_mean", "bootstrap_tail", "level_a", "level_b", "effect", "min_seeds", "max_seeds"}


class StageError(RuntimeError):
    pass


def _keys(what: str, got, want) -> None:
    if set(got) != set(want):
        raise ValueError(f"{what}: unknown or missing keys {sorted(set(got) ^ set(want))}")


def check_seeds(seeds: dict) -> None:
    _keys("[phase4.seeds]", seeds, SPLITS)
    taken = [(lo, hi, "an earlier phase") for lo, hi in HISTORICAL]
    for name, r in seeds.items():
        if not (isinstance(r, list) and len(r) == 2 and all(type(v) is int for v in r) and 0 < r[0] <= r[1]):
            raise ValueError(f"seed range {name} must be [low, high]")
        for lo, hi, who in taken:
            if r[0] <= hi and lo <= r[1]:
                raise ValueError(f"seeds of {name} overlap {who}")
        if name in JUDGES and any(r[0] <= hi and lo <= r[1] for lo, hi in EXAMINED.values()):
            raise ValueError(f"seeds of {name} were already examined during the development of the published study")
        taken.append((*r, name))


def _check_values(raw: dict) -> None:
    """Known keys with meaningless values would start an expensive run; refuse them here."""
    tr, g, inf = raw["train"], raw["gate"], raw["inference"]
    count = lambda v: type(v) is int and v >= 1
    unit = lambda v: 0 <= v <= 1
    grid = lambda xs: isinstance(xs, list) and xs and all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in xs)
    ok = {"workers": count(raw["workers"]), **{f"train.{k}": count(tr[k]) for k in ("episodes", "replicas", "pilot_replicas")},
          "train.gamma": unit(tr["gamma"]), **{f"train.{k}": tr[k] >= 0 for k in ("lam_inventory", "lam_message")},
          **{f"train.{k}": unit(tr[k]) for k in ("randomize", "opponent")}, "select.margins": grid(raw["select"]["margins"]),
          "select.c": grid(raw["select"]["c"]), **{f"gate.{k}": g[k] >= 0 for k in ("min_gain", "es5_margin", "rms_margin", "win_margin")},
          **{f"gate.{k}": unit(g[k]) for k in ("uptime_floor", "activity")}, **{f"gate.{k}": g[k] > 0 for k in ("rms_cap", "p99_us")},
          **{f"inference.{k}": 0.5 < inf[k] < 1 for k in ("level_a", "level_b")}, "inference.effect": inf["effect"] > 0,
          "inference.min_seeds": count(inf["min_seeds"]), "inference.max_seeds": count(inf["max_seeds"]) and inf["max_seeds"] >= inf["min_seeds"]}
    bad = [k for k, v in ok.items() if not v]
    if bad:
        raise ValueError(f"[phase4] values out of range: {', '.join(bad)}")


@dataclass(frozen=True)
class P4:
    cfg: Config
    raw: dict
    bots: dict                      # frozen inputs, name -> BotSpec
    results: Path = ROOT / "results" / "phase4"      # publication root and home of the spent-seed registry
    match_regimes: tuple = ("balanced", "trend", "thin", "queue_pressure")

    def seeds(self, split: str, n: int | None = None) -> list[int]:
        lo, hi = self.raw["seeds"][split]
        s = list(range(lo, hi + 1))
        if n is not None and n > len(s):
            raise StageError(f"{split} has only {len(s)} seeds")
        return s if n is None else s[:n]

    @property
    def workers(self) -> int:
        from .p4_run import default_workers
        return min(self.raw["workers"], default_workers())

    @property
    def registry(self) -> Path:
        return self.results / "spent_seeds.jsonl"

    @property
    def gates(self) -> dict:
        return self.raw["gate"]


def load(cfg: Config) -> P4:
    raw = cfg.extra.get("phase4")
    if raw is None:
        raise ValueError("configuration has no [phase4] section")
    _keys("[phase4]", raw, {"schema", "workers", "bundles", "sha256", "seeds", "train", "select", "gate", "inference"})
    if raw["schema"] != SCHEMA:
        raise ValueError(f"unsupported study schema {raw['schema']}")
    check_seeds(raw["seeds"])
    _keys("[phase4.train]", raw["train"], TRAIN_KEYS)
    _keys("[phase4.select]", raw["select"], {"margins", "c"})
    _keys("[phase4.gate]", raw["gate"], GATES)
    _keys("[phase4.inference]", raw["inference"], INFER_KEYS)
    _keys("[phase4.sha256]", raw["sha256"], raw["bundles"])
    inf = raw["inference"]
    if (inf["bootstrap_seed"], inf["bootstrap_mean"], inf["bootstrap_tail"]) != (BOOT_SEED, B_MEAN, B_TAIL):
        raise ValueError("the bootstrap constants in the configuration differ from the implementation")
    for k, v in {**raw["gate"], **raw["train"], **inf}.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"{k} must be a finite number")
    _check_values(raw)
    bots = {}
    for n, path in raw["bundles"].items():
        b = load_bundle(ROOT / path, cfg.instrument)
        if b.sha256 != raw["sha256"][n]:
            raise ValueError(f"frozen input {n} is {b.sha256[:12]}, not the pinned {raw['sha256'][n][:12]}")
        bots[n] = BotSpec(n, b.agent, b.fill_model, rl=b.rl)
    return P4(cfg, raw, bots)


def bundle_bot(name: str, path: Path, cfg: Config) -> BotSpec:
    b = load_bundle(path, cfg.instrument)
    return BotSpec(name, b.agent, b.fill_model, rl=b.rl)


def renamed(b: BotSpec, name: str) -> BotSpec:
    return dataclasses.replace(b, name=name)


def canon(x):
    """Plain, order-independent JSON value of a policy resource. An object of unknown kind is an error, so nothing that
    could change a policy is left out of its digest."""
    if x is None or isinstance(x, (bool, int, float, str)):
        return x
    if isinstance(x, (tuple, list)):
        return [canon(v) for v in x]
    if isinstance(x, dict):
        return {"dict": sorted(([canon(k), canon(v)] for k, v in x.items()), key=repr)}
    if isinstance(x, FillModel):                                  # a lookup may leave an empty cell behind; it changes nothing
        d = json.loads(x.to_json())
        return {"fill_model": {**d, "cells": [c for c in d["cells"] if c[1] or c[2]]}}
    if isinstance(x, functools.partial):
        return {"partial": [canon(x.func), canon(x.args), canon(x.keywords)]}
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return {type(x).__qualname__: {f.name: canon(getattr(x, f.name)) for f in dataclasses.fields(x)}}
    if callable(x) and hasattr(x, "__qualname__"):
        return f"{x.__module__}.{x.__qualname__}"
    if type(x).__module__.startswith("aegismm."):                 # fitted models: plain holders of numbers
        return {type(x).__qualname__: canon(vars(x))}
    raise TypeError(f"cannot digest {type(x).__name__}")


def spec_digest(b: BotSpec) -> str:
    """Content of a policy. The display name and the file hash of a loaded bundle are left out, so that a selected form and
    its saved bundle can be compared."""
    b = dataclasses.replace(b, name="", rl=b.rl and dataclasses.replace(b.rl, digest=""))
    return hashlib.sha256(json.dumps(canon(b), sort_keys=True).encode()).hexdigest()


def origin(cfg: Config, code: str, bots: dict) -> dict:
    """What produced a stage output: configuration, source code and the content of every policy that played."""
    return {"config_hash": config_hash(cfg), "code_hash": code, "bots": {n: spec_digest(b) for n, b in sorted(bots.items())}}


def stamp_of(o: dict) -> str:
    return hashlib.sha256(json.dumps(o, sort_keys=True).encode()).hexdigest()


def write_bytes(path: Path, data: bytes) -> None:
    """Never overwrites, and a crash leaves either nothing or the whole file. Publication is a hard link, which the file
    system refuses if the name exists, so two writers cannot both succeed."""
    if path.exists():
        raise StageError(f"refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o644)
        os.link(tmp, path)
    except FileExistsError as e:
        raise StageError(f"refusing to overwrite {path}") from e
    finally:
        os.unlink(tmp)


@contextlib.contextmanager
def exclusive(path: Path, wait: bool):
    """Holds an advisory lock on `path` (created if missing). The system releases it if the process dies."""
    import fcntl
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError as e:
            raise StageError(f"another process is working in {path.parent}") from e
        yield f


def write(path: Path, obj) -> None:
    from ..config import to_jsonable
    write_bytes(path, json.dumps(to_jsonable(obj), indent=1, allow_nan=False).encode())


def read(path: Path):
    if not path.is_file():
        raise StageError(f"missing {path}: run the earlier stage first")
    return json.loads(path.read_text())
