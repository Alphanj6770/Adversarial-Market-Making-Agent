"""Phase 4 pipeline: prepare -> train -> select -> estimators -> economic -> pilot -> validate -> lock -> evaluate -> match
-> report -> reproduce.

Each stage reads only what earlier stages froze and refuses to overwrite its own output. The locked splits (`locked`,
`locked_b`, `flow`, `match`) can be opened only by `evaluate` and `match`, which first verify the lock (configuration,
code, bundles, clean commit) and write the opening to an append-only registry outside the run directory."""
from __future__ import annotations

import csv
import gzip
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from ..config import Config, config_hash
from ..sim.scenarios import TUNE_REGIMES
from . import flow_sweep as fs
from . import p4_stats as st
from .p4_config import (LOCKED, P4, PUBLISHED_LOCK, PUBLISHED_RESERVES, ROOT, StageError, bundle_bot, exclusive, load, origin, read, spec_digest, stamp_of, write,
                        write_bytes)
from .p4_run import Task, code_guard, play, run_tasks, task_hash
from .runner import BotSpec, run_episode

CORE4 = ("s5h", "s6r", "s4_tuned", "s4_joint")
CAND = "p4"                                     # runtime name of the Study B winner


# ====================================================================== bots and tasks
def rule_bots(p: P4) -> dict[str, BotSpec]:
    """Opponents that are never candidates. `improver` and `refill` are test-only: no earlier stage may ask for them."""
    import dataclasses
    from ..agent.research import Improver, RefillResponder
    r = lambda n, **kw: BotSpec(n, dataclasses.replace(p.cfg.agent, **kw))
    return {"tight": r("tight", policy="s0", h0=1.0), "val_s0": r("val_s0", policy="s0", h0=1.5),
            "val_s1": r("val_s1", policy="s1", h0=2.0, eta=0.25),
            "improver": dataclasses.replace(r("improver", policy="s0"), factory=Improver),
            "refill": dataclasses.replace(r("refill", policy="s0"), factory=RefillResponder)}


def all_bots(p: P4, out: Path) -> dict[str, BotSpec]:
    bots = {**p.bots, **rule_bots(p)}
    sel = out / "select.json"
    if sel.is_file():
        champ = read(sel)["champion"]
        bots[CAND] = bundle_bot(CAND, out / "bundles" / f"{champ}.json", p.cfg)
    return bots


def solo(panel: str, names, seeds) -> list[Task]:
    """Randomized panel `<panel>_rand` and nominal control `<panel>_nom` on identical regimes and seeds."""
    return [Task(f"{panel}_{k}", r, s, (n,), perturb=u) for k, u in (("rand", "stress"), ("nom", "none")) for s in seeds
            for r in TUNE_REGIMES for n in names]


def versus(panel: str, pairs, seeds, regimes, lats=((),)) -> list[Task]:
    """Both seats of every pair; a policy meeting itself needs one ordering, with names that keep its streams apart."""
    out = []
    for a, b in pairs:
        orders = [(a, b), (b, a)] if a != b else [(a, f"{b}#2")]
        out += [Task(panel, r, s, o, lat=x) for x in lats for s in seeds for r in regimes for o in orders]
    return out


def flow_tasks(panel: str, names, seeds, cells) -> list[Task]:
    return [Task(panel, c.regime, s, (n,), flow=c.name) for c in cells for s in seeds for n in names]


# ====================================================================== rows on disk
def save_rows(path: Path, rows: list[dict]) -> None:
    """Deterministic gzip CSV. Floats use repr, so a reloaded row equals the original exactly."""
    keys = list(dict.fromkeys(k for r in rows for k in r))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(keys)
    for r in rows:
        w.writerow([_enc(r.get(k)) for k in keys])
    write_bytes(path, gzip.compress(buf.getvalue().encode(), 9, mtime=0))


def _enc(v) -> str:
    return "" if v is None else repr(v) if isinstance(v, (bool, int, float)) else str(v)


def _dec(s: str):
    if s in ("True", "False", ""):
        return {"True": True, "False": False, "": None}[s]
    try:
        return int(s)
    except ValueError:
        try:
            return float(s)
        except ValueError:
            return s


TEXT = {"panel", "cell", "regime", "perturb", "policy", "bot", "lineup", "lat", "digest"}


def load_rows(path: Path) -> list[dict]:
    rd = csv.reader(io.StringIO(gzip.decompress(path.read_bytes()).decode()))
    keys = next(rd)
    return [{k: (v if k in TEXT else _dec(v)) for k, v in zip(keys, r)} for r in rd]


# ====================================================================== timing
def latency(p: P4, bots: dict, names, regimes=TUNE_REGIMES) -> dict:
    """Decision time (recovery, estimators, policy, risk, checks) in one process, debug seeds. Wall clock: run it on an
    otherwise idle machine. Transport delays of the simulated venue are not part of it."""
    out = {}
    for n in names:
        ns = []
        for r in regimes:
            ns += run_episode(p.cfg, r, p.seeds("debug")[0], [bots[n]], keep_engines=True).bots[0].engine.decision_ns
        ns.sort()
        q = lambda f: ns[min(len(ns) - 1, int(len(ns) * f))] / 1e3
        out[n] = {"p50_us": q(0.5), "p95_us": q(0.95), "p99_us": q(0.99), "max_us": ns[-1] / 1e3, "n": len(ns)}
    return out


# ====================================================================== stages before the lock
def stage_prepare(p: P4, out: Path, ctx: dict) -> None:
    from ..rl.p4_train import stage_normalizer
    write(out / "manifest.json", {**ctx["manifest"], "declared_before_training": True})
    stage_normalizer(p, out)


def stage_train(p: P4, out: Path, ctx: dict) -> None:
    from ..rl.p4_train import stage_train as run
    run(p, out, ctx["code"], tuple(ctx["arms"]) if ctx["arms"] else None)


def stage_select(p: P4, out: Path, ctx: dict) -> None:
    from .p4_select import stage_select as run
    r = run(p, out, ctx)
    if r["follow_up"] and "champion" not in r:
        print(f"{' and '.join(r['follow_up'])} each beat the reference: run `p4 train --arms f1_combined`, then `p4 select` again")
    else:
        print(f"champion {r['champion_form']}")


def stage_estimators(p: P4, out: Path, ctx: dict) -> None:
    from .p4_research import stage_estimators as run
    run(p, out, ctx)


def stage_economic(p: P4, out: Path, ctx: dict) -> None:
    from .p4_research import stage_economic as run
    run(p, out, ctx)


def stage_pilot(p: P4, out: Path, ctx: dict) -> None:
    """Paired SD of S6R - S5H on 40 pilot seeds -> N of the locked primary. Also a dry run of the flow panel."""
    seeds, inf = p.seeds("pilot"), p.raw["inference"]
    rows, made = play(p, ctx, p.bots, solo("pilot", CORE4, seeds), out / "shards" / "pilot")
    if any(st.unsafe(rows).values()):
        raise StageError(f"the pilot has invalid episodes and cannot size the study: {st.unsafe(rows)}")
    d = st.paired(st.select(rows, policy="s6r", panel="pilot_rand"), st.select(rows, policy="s5h", panel="pilot_rand"))
    ci = st.boot_ci(d)
    n = st.sample_size(ci["sd_paired"], inf["effect"], inf["min_seeds"])
    flow, _ = play(p, ctx, p.bots, flow_tasks("pilot_flow", CORE4, seeds, fs.CORE), out / "shards" / "pilot_flow")
    save_rows(out / "pilot" / "episodes.csv.gz", rows)
    save_rows(out / "pilot" / "flow.csv.gz", flow)
    write(out / "pilot.json", {"split": "pilot", "made_by": made, "paired": ci, "sd_paired": ci["sd_paired"], "N": n, "N_allowed": n <= inf["max_seeds"],
                               "expected_half_width": 1.96 * ci["sd_paired"] / n ** 0.5,
                               "power_note": "80 % against zero at a true effect of 2 ticks; the gate that the estimate be at least 2 "
                                             "passes about half the time at that effect",
                               "summary": {k: {b: brief(st.select(rows, policy=b, panel=f"pilot_{k}")) for b in CORE4} for k in ("rand", "nom")}})
    print(f"paired SD {ci['sd_paired']:.2f}, difference {ci['mean']:+.2f} [{ci['lo']:.2f}, {ci['hi']:.2f}], N = {n}")


def brief(rows: list[dict]) -> dict:
    s = st.summary(rows)
    return {k: s[k] for k in ("episodes", "mean", "sd", "J", "es5", "rms", "uptime", "fills", "lots", "unsafe")}


def _validate(p: P4, out: Path, ctx: dict, tag: str, split: str, cand: str, names, level: float) -> dict:
    """One gate. The split is registered as spent first; only an interrupted run of the same code, configuration and
    policies may continue on it."""
    rivals, bots, seeds = ("tight", "val_s0", "val_s1"), all_bots(p, out), p.seeds(split)
    focal = [n for n in names if n in ("s5h", cand)]
    tasks = solo(tag, names, seeds)
    mt = versus(f"match_{tag}", [(n, o) for n in focal for o in rivals], seeds, p.match_regimes)
    made = origin(p.cfg, ctx["code"], {n: bots[n] for n in (*names, *rivals)})
    _register(p, split, "validation", stamp_of(made), tasks + mt, ctx["git"]["git_sha"])
    rows, _ = play(p, ctx, bots, tasks, out / "shards" / tag)
    mrows, _ = play(p, ctx, bots, mt, out / "shards" / f"match_{tag}")
    ms = st.match_pairs(mrows)
    h2h = {o: {n: st.head_to_head(ms, n, o) for n in focal} for o in rivals}
    lat = latency(p, bots, focal)
    rnd, nom = st.select(rows, panel=f"{tag}_rand"), st.select(rows, panel=f"{tag}_nom")
    g = st.gate(rnd, nom, cand, "s5h", h2h["tight"], lat[cand]["p99_us"], p.gates, level,
                match_unsafe=st.match_evidence(mrows, focal))
    others = [st.contrast(rnd, a, b) for a, b in ((cand, "s4_tuned"), ("s5h", "s4_tuned"), (cand, "s6r")) if a != b and a in names and b in names]
    save_rows(out / tag / "episodes.csv.gz", rows)
    save_rows(out / tag / "matches.csv.gz", mrows)
    res = {"study": tag, "split": split, "made_by": made, "candidate": cand, "gate": g, "latency": lat, "head_to_head": h2h, "other_contrasts": others,
           "summary": {k: {n: st.summary(st.select(x, policy=n)) for n in names} for k, x in (("rand", rnd), ("nom", nom))}}
    write(out / f"{tag}.json", res)
    d = g["randomized"]
    f2 = lambda v: "unavailable" if v is None else f"{v:+.2f}"
    print(f"{tag}: {cand} - s5h randomized {f2(d['mean'])} [{f2(d['lo'])}, {f2(d['hi'])}], nominal {f2(g['nominal']['mean'])}; "
          f"{'PASS' if g['pass'] else 'FAIL ' + ', '.join(g['failed'])}")
    return res


def stage_validate(p: P4, out: Path, ctx: dict) -> None:
    """The single validation gate of Study A, then that of Study B. Each split is read once."""
    _clean(ctx)
    for s in ("pilot.json", "select.json"):
        read(out / s)
    if not (out / "validate_a.json").exists():
        _validate(p, out, ctx, "validate_a", "validate", "s6r", (*CORE4, "s2_fee"), p.raw["inference"]["level_a"])
    _validate(p, out, ctx, "validate_b", "validate_b", CAND, (CAND, "s5h", "s6r", "s4_tuned"), p.raw["inference"]["level_b"])


# ====================================================================== lock
BEFORE_LOCK = ("select", "estimators", "economic", "pilot", "validate_a", "validate_b")


def _clean(ctx: dict) -> None:
    if not ctx["git"]["git_sha"] or ctx["git"]["git_dirty"]:
        raise StageError("this stage needs a clean commit of src, tests, configs and the lockfile")


def check_origins(p: P4, out: Path, ctx: dict) -> None:
    """Every result that led to the lock must come from the code, configuration and policies that are being locked."""
    now = {n: spec_digest(b) for n, b in all_bots(p, out).items()}
    for s in BEFORE_LOCK:
        o = read(out / f"{s}.json")["made_by"]
        for k, v in (("config_hash", config_hash(p.cfg)), ("code_hash", ctx["code"])):
            if o[k] != v:
                raise StageError(f"{s}.json was made with another {k[:-5]}: run that stage again before the lock")
        old = [n for n, h in o["bots"].items() if n in now and now[n] != h]
        if old:
            raise StageError(f"{s}.json was made with other versions of {old}")
    if CAND not in read(out / "validate_b.json")["made_by"]["bots"]:
        raise StageError("validate_b.json does not name the challenger it tested")


def plan_tasks(p: P4, out: Path, n: int, open_a: bool, open_b: bool) -> dict[str, list[Task]]:
    names_f = (*CORE4, "s2_fee", CAND)
    field = ["s5h", "s6r", "s4_tuned", "s7", "s2_fee", CAND, "tight", "improver", "refill"]
    pairs = [(a, b) for i, a in enumerate(field) for b in field[i:]]
    ms = p.seeds("match")
    one = [(f, r) for f in ("s5h", "s6r", CAND) for r in ("tight", "improver")]
    lat = [Task("match_latency", g, s, o, lat=((who, kind),)) for f, r in one for kind in ("slow_cancel", "slow_feed") for who in (f, r)
           for s in ms for g in p.match_regimes for o in ((f, r), (r, f))]
    from itertools import permutations
    three = [Task("match_three", g, s, o) for f in ("s5h", "s6r", CAND) for s in ms for g in p.match_regimes
             for o in permutations((f, "tight", "improver"))]
    t = {"flow": flow_tasks("flow", names_f, p.seeds("flow"), fs.CORE + fs.BACKGROUND + fs.STRUCTURAL),
         "match": versus("match", pairs, ms, p.match_regimes) + lat + three}
    if open_a:
        t["locked"] = solo("locked", CORE4, p.seeds("locked", n))
    if open_b:
        t["locked_b"] = solo("locked_b", (CAND, "s5h", "s6r", "s4_tuned"), p.seeds("locked_b"))
    return t


def bundle_hashes(p: P4, out: Path) -> dict:
    h = dict(p.raw["sha256"])
    h[CAND] = read(out / "bundles" / f"{read(out / 'select.json')['champion']}.json")["bundle_sha256"]
    return h


def stage_lock(p: P4, out: Path, ctx: dict) -> None:
    git = ctx["git"]
    _clean(ctx)
    if (out / "lock.json").exists():
        raise StageError("this run is already locked")
    check_origins(p, out, ctx)
    pil, a, b = read(out / "pilot.json"), read(out / "validate_a.json"), read(out / "validate_b.json")
    open_a, open_b = a["gate"]["pass"] and pil["N_allowed"], b["gate"]["pass"]
    tasks = plan_tasks(p, out, pil["N"], open_a, open_b)
    _unspent(p, LOCKED)
    body = {"schema": p.raw["schema"], "study": "phase4", "locked_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "config_hash": config_hash(p.cfg),
            "code_hash": ctx["code"], **git, "bundles": bundle_hashes(p, out), "N": pil["N"], "validation_a_passed": a["gate"]["pass"],
            "validation_b_passed": open_b, "opens": sorted(tasks), "stays_closed": sorted(set(LOCKED) - set(tasks)),
            "tasks": {k: {"episodes": len(v), "sha256": task_hash(v)} for k, v in tasks.items()}, "gate": p.gates,
            "inference": p.raw["inference"], "seeds": {k: p.raw["seeds"][k] for k in LOCKED}}
    src = subprocess.run(["git", "archive", "--format=tar.gz", git["git_sha"], "src", "tests", "configs", "pyproject.toml", "uv.lock"],
                         cwd=ROOT, capture_output=True, check=True).stdout
    (out / "locked_source.tar.gz").unlink(missing_ok=True)                       # left by an interrupted attempt: there is no lock yet
    write_bytes(out / "locked_source.tar.gz", src)
    write_bytes(out / "lock.json", json.dumps(body, indent=1).encode())          # whole or absent, and never two of them
    print(f"locked; will open {body['opens']}, keeps closed {body['stays_closed']}")


def _registry(p: P4) -> list[dict]:
    f = p.registry
    try:
        return [json.loads(x) for x in f.read_text().splitlines() if x] if f.is_file() else []
    except ValueError as e:
        raise StageError(f"{f} is damaged; every split stays closed until it is repaired by hand: {e}") from e


def _claims(e: dict) -> dict:
    """Every seed range an opening holds: its own, and the locked ranges declared by the same lock, opened or not."""
    return {**e.get("reserves", PUBLISHED_RESERVES if e["stamp"] == PUBLISHED_LOCK else {}), e["split"]: e["range"]}


def _unspent(p: P4, splits, stamp: str | None = None, own: bool = False) -> None:
    """Seeds are spent, not names: a new study may reuse a split name on fresh seeds, and no name makes old seeds fresh.
    Only the same split on the same range may continue, under the same stamp. own=True skips that stamp check; it is the
    early test of a whole configuration, before it is known which stage will run."""
    for e in _registry(p):
        for name, (lo, hi) in _claims(e).items():
            for s in splits:
                a, b = p.raw["seeds"][s]
                if a <= hi and lo <= b and not (s == name and [a, b] == [lo, hi] and (own or e["stamp"] == stamp)):
                    raise StageError(f"seeds {max(a, lo)} to {min(b, hi)} of split {s} belong to {name}, opened at {e['opened_at']} "
                                     f"for something else; they are spent")


def _register(p: P4, split: str, kind: str, stamp: str, tasks: list[Task], sha: str) -> None:
    """One line per opening, checked and appended under one file lock. All locked splits belong to one lock: a second
    lock on the same seeds cannot open even an untouched one."""
    entry = {"split": split, "kind": kind, "range": p.raw["seeds"][split], "episodes": len(tasks), "tasks": task_hash(tasks), "stamp": stamp,
             "git_sha": sha, "opened_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    if kind == "locked":
        entry["reserves"] = {s: p.raw["seeds"][s] for s in LOCKED}
    with exclusive(p.registry, wait=True) as f:
        _unspent(p, LOCKED if kind == "locked" else (split,), stamp)
        for e in _registry(p):
            if (e["split"], e["stamp"]) == (split, stamp):
                if any(e.get(k, entry[k]) != entry[k] for k in ("kind", "range", "episodes", "tasks")):
                    raise StageError(f"split {split} was opened for another task list; its seeds are spent")
                return
        f.write(json.dumps(entry) + "\n")
        f.flush()
        os.fsync(f.fileno())


def lock_digest(out: Path) -> str:
    import hashlib
    return hashlib.sha256((out / "lock.json").read_bytes()).hexdigest()


def verify_lock(p: P4, out: Path, ctx: dict) -> dict:
    lk = read(out / "lock.json")
    now = {"config_hash": config_hash(p.cfg), "code_hash": ctx["code"], "bundles": bundle_hashes(p, out)}
    for k, v in now.items():
        if lk[k] != v:
            raise StageError(f"{k} changed after the lock; the locked splits stay closed")
    if ctx["git"]["git_dirty"]:
        raise StageError("the working tree is dirty; the locked splits stay closed")
    tasks = plan_tasks(p, out, lk["N"], "locked" in lk["opens"], "locked_b" in lk["opens"])
    if set(tasks) != set(lk["tasks"]) or sorted(tasks) != lk["opens"]:
        raise StageError("the lock opens other splits than the validations allow")
    for k, v in tasks.items():
        if task_hash(v) != lk["tasks"][k]["sha256"]:
            raise StageError(f"the task list of {k} changed after the lock")
    return lk


def _open(p: P4, out: Path, ctx: dict, lk: dict, split: str, tasks: list[Task]) -> list[dict]:
    """Register, then run. An interrupted split resumes only under the same lock and from shards with equal task hashes.
    The source on disk is compared with the lock before every chunk is stored."""
    sha, guard = lock_digest(out), code_guard(ctx, lk["code_hash"])
    guard()
    _register(p, split, "locked", sha, tasks, lk["git_sha"])
    t0 = time.time()
    rows, pr = run_tasks(p.cfg, all_bots(p, out), tasks, p.workers, out / "shards" / split, sha, guard=guard)
    print(f"  {split}: {len(tasks)} episodes in {time.time() - t0:.0f}s ({pr.resumed}/{pr.chunks} chunks resumed)", flush=True)
    return rows


def stage_evaluate(p: P4, out: Path, ctx: dict) -> None:
    lk = verify_lock(p, out, ctx)
    tasks = plan_tasks(p, out, lk["N"], "locked" in lk["opens"], "locked_b" in lk["opens"])
    for split in ("locked", "locked_b", "flow"):
        f = out / "evaluate" / f"{split}.csv.gz"
        if split in tasks and not f.exists():
            save_rows(f, _open(p, out, ctx, lk, split, tasks[split]))


def stage_match(p: P4, out: Path, ctx: dict) -> None:
    lk = verify_lock(p, out, ctx)
    f = out / "evaluate" / "match.csv.gz"
    if f.exists():
        raise StageError("the match panel already ran; its seeds are spent")
    save_rows(f, _open(p, out, ctx, lk, "match", plan_tasks(p, out, lk["N"], False, False)["match"]))


def stage_timing(p: P4, out: Path, ctx: dict) -> None:
    """Final decision-time table, measured with nothing else running."""
    write(out / "timing.json", {"host": ctx["manifest"]["platform"], "python": ctx["manifest"]["python"],
                                "decision": latency(p, all_bots(p, out), [*p.bots, CAND, "improver", "refill"])})


def stage_report(p: P4, out: Path, ctx: dict) -> None:
    from .p4_report import stage_report as run
    run(p, out)


def stage_reproduce(p: P4, out: Path, ctx: dict) -> None:
    from .p4_report import reproduce
    reproduce(p, p.results / "main")


def stage_profile(p: P4, out: Path, ctx: dict) -> None:
    from ..rl.p4_profile import stage_profile as run
    run(p, out, ctx)


def stage_smoke(p: P4, out: Path, ctx: dict) -> None:
    """The whole locked workflow on debug seeds in a scratch directory: proves the machinery, not a result. S7 stands in
    for a trained candidate, so neither torch nor any research split is touched."""
    import dataclasses
    import shutil
    import tempfile
    lo = p.raw["seeds"]["debug"][0]
    opened = ("validate", "validate_b", *LOCKED)                                # each needs seeds of its own
    at = {k: lo + 2 * (1 + opened.index(k)) if k in opened else lo for k in p.raw["seeds"]}
    raw = {**p.raw, "seeds": {k: [v, v + 1] for k, v in at.items()},
           "inference": {**p.raw["inference"], "min_seeds": 2, "max_seeds": 2, "effect": 1e9}}
    with tempfile.TemporaryDirectory() as d:
        run = Path(d) / "run"
        q = dataclasses.replace(p, raw=raw, results=Path(d) / "results", match_regimes=("balanced",))
        c = {**ctx, "git": {"git_sha": ctx["git"]["git_sha"] or "HEAD", "git_dirty": False}}
        (run / "bundles").mkdir(parents=True)
        shutil.copy(ROOT / p.raw["bundles"]["s7"], run / "bundles" / "stand_in.json")
        made = {"made_by": origin(p.cfg, ctx["code"], p.bots)}
        for n, x in (("manifest", c["manifest"]), ("normalizer", {}), ("estimators", made), ("economic", made), ("select", {"champion": "stand_in", **made})):
            write(run / f"{n}.json", x)
        for f in (stage_pilot, stage_validate, stage_lock, stage_evaluate, stage_match, stage_timing, stage_report, stage_reproduce):
            f(q, run, c)
        rep = read(run / "report.json")
        bad = {k: v for k, v in rep["competition"]["unsafe"].items() if any(v.values())}
        if bad:
            raise StageError(f"safety counters are not zero: {bad}")
    print("SMOKE OK: pilot, validation, lock, evaluation, matches, report and reproduction on debug seeds")


STAGES = {"prepare": stage_prepare, "train": stage_train, "select": stage_select, "estimators": stage_estimators,
          "economic": stage_economic, "pilot": stage_pilot, "validate": stage_validate, "lock": stage_lock,
          "evaluate": stage_evaluate, "match": stage_match, "timing": stage_timing, "report": stage_report,
          "reproduce": stage_reproduce, "smoke": stage_smoke, "profile": stage_profile}


def run_stage(cfg: Config, stage: str, out: Path, rehash, git: dict, manifest: dict, arms=None) -> int:
    """`rehash` digests the source on disk; it is called again during long stages. A run directory has one writer at a time."""
    t0 = time.time()
    ctx = {"rehash": rehash, "git": git, "manifest": manifest, "arms": arms}
    try:
        p = load(cfg)
    except ValueError as e:                                                     # includes a refused bundle
        print(f"invalid study configuration: {e}", file=sys.stderr)
        return 2
    try:
        if stage in ("reproduce", "smoke"):                                     # they write to a temporary directory only
            STAGES[stage](p, out, {**ctx, "code": rehash()})
        else:
            _unspent(p, [s for s in p.raw["seeds"] if s not in ("debug", "load")], own=True)
            with exclusive(out / ".writer", wait=False):
                STAGES[stage](p, out, {**ctx, "code": rehash()})
    except StageError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(f"{stage} finished in {time.time() - t0:.0f}s")
    return 0
