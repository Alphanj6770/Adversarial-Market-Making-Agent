"""CHECK 4 stages that play episodes: preflight, smoke, freeze, develop, confirm, diagnose. Each spends its seeds before the first episode and decides
from the rows it reads back from disk. Nothing here can change the submitted agent."""
from __future__ import annotations

import csv
import dataclasses
import gzip
import importlib.util
import io
import json
import os
import platform
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime
from multiprocessing import get_context
from pathlib import Path

from ..agent.bundle import load_bundle
from ..agent.composite import file_sha, load_composite
from ..agent.engine import AgentEngine
from ..config import Config, load_config, with_sim
from ..sim.scenarios import TUNE_REGIMES
from . import bench, check3_evidence as ev, check4_stats as st, check4_trace as tr
from .check3_rows import EvidenceError, canonical, check_dir, clean, digest, pack, parts_of, unpack
from .check4_rows import as_cell, check_rows, part_digest, problem_of, read_rows, read_shard
from .p4_config import ROOT, StageError, exclusive, load as load_p4, spec_digest, write_bytes
from .p4_run import Task, base_name
from .phase4 import rule_bots
from .replay import replay_log
from .runner import BotSpec, EpisodeSession, stable_seed

SCHEMA, CHUNK = "check4.v1", 16
KEYS = {"schema", "study", "workers", "draws", "stop_at", "forecast_factor", "slate", "diagnostics", "reference", "bundles", "composites", "seeds", "limits"}
BLOCKS = ("debug", "develop", "confirm", "statistics", "d1", "d2")
SLATES = (["H", "C", "A", "B", "M", "MP"], ["H", "C", "A", "B"], ["H", "C"])                        # the only reductions there are
REGIMES = ("balanced", "trend", "thin", "queue_pressure")
COMP_LAT = (("thin", "slow_feed"), ("queue_pressure", "slow_cancel"))
REPORT_ONLY = {"evaluation/check3_report.py", "evaluation/check4_report.py"}                        # formatting; cannot change evidence
HISTORY = ev.HISTORY


# ====================================================================== configuration
@dataclass(frozen=True)
class Setup:
    raw: dict
    cfg: Config
    bots: dict                          # name -> BotSpec, focals and rivals
    pins: dict                          # name -> what identifies the policy
    files: tuple


def _same(what: str, got, want) -> None:
    if got != want:
        raise StageError(f"{what}: {got} is not {want}")


def load_setup(path: Path, root: Path = ROOT) -> Setup:
    path = Path(path).resolve()
    raw = tomllib.loads(path.read_text())
    _same("keys of the study configuration", sorted(raw), sorted(KEYS))
    _same("schema", raw["schema"], SCHEMA)
    _same("seed blocks", sorted(raw["seeds"]), sorted(BLOCKS))
    _same("limits", raw["limits"], st.LIMITS)
    _same("bundles", sorted(raw["bundles"]), ["A", "B", "C", "H"])
    _same("composites", sorted(raw["composites"]), ["M", "MP"])
    if raw["slate"] not in SLATES or raw["diagnostics"] not in (["d1", "d2"], ["d1"], []):
        raise StageError("unknown slate or diagnostics")
    if type(raw["workers"]) is not int or not 1 <= raw["workers"] <= 9 or raw["draws"] != st.DRAWS or raw["forecast_factor"] != 2.0:
        raise StageError("1 to 9 workers, the fixed number of draws and the fixed forecast factor")
    ref = root / raw["reference"]["config"]
    _same("hash of the reference configuration", file_sha(ref), raw["reference"]["sha256"])
    cfg = load_config(str(ref))
    if cfg.sim.episode_s != 150.0 or cfg.agent.Q != 10 or (cfg.instrument.maker_fee_sub, cfg.instrument.taker_fee_sub, cfg.instrument.subticks) != (10, 20, 100):
        raise StageError("the study is defined for 150 s, ten lots and the local fees")
    bots, pins, files = {}, {}, [path, ref]
    for n, d in raw["bundles"].items():
        _same(f"keys of bundle {n}", sorted(d), ["bundle_sha256", "file_sha256", "path"])
        _same(f"file hash of {n}", file_sha(root / d["path"]), d["file_sha256"])
        b = load_bundle(root / d["path"], cfg.instrument)
        _same(f"bundle hash of {n}", b.sha256, d["bundle_sha256"])
        bots[n], pins[n] = BotSpec(n, b.agent, b.fill_model, rl=b.rl), {"artifact": b.sha256}
        files.append(root / d["path"])
    for n, d in raw["composites"].items():
        _same(f"keys of composite {n}", sorted(d), ["file_sha256", "path", "sha256"])
        _same(f"file hash of {n}", file_sha(root / d["path"]), d["file_sha256"])
        x = load_composite(root / d["path"], root, cfg.instrument, expect=d["sha256"])
        _same(f"policy of {n}", x.policy_id, {"M": "handoff_m", "MP": "handoff_mp"}[n])
        _same(f"children of {n}", [x.children[k].sha256 for k in "HC"], [pins[k]["artifact"] for k in "HC"])
        bots[n], pins[n] = BotSpec(n, x.agent, factory=x.factory()), {"artifact": x.sha256}
        files.append(root / d["path"])
    rules = rule_bots(load_p4(cfg))
    bots |= {n: rules[n] for n in st.RIVALS if n != st.COPY}
    bots[st.COPY] = dataclasses.replace(bots["H"], name=st.COPY)
    for n, b in bots.items():
        pins.setdefault(n, {"artifact": None})["spec"] = spec_digest(b)
    if any(b.cfg.size != 1 or b.cfg.Q != 10 or b.cfg.decision_ms != 250 for b in bots.values()):
        raise StageError("every player quotes one lot, holds at most ten and decides every 250 ms")
    files += [root / "scripts" / "check4_sample.sh"]
    return Setup(raw, cfg, bots, pins, tuple(files))


# ====================================================================== panels
def seats(panel, regime, seed, focal, rival, **kw) -> list[Task]:
    return [Task(panel, regime, seed, o, **kw) for o in ((focal, rival), (rival, focal))]


def panel(focals, seeds, confirm: bool = False) -> list[Task]:
    """Protocol section 3: 62 episodes per focal and seed, 64 in confirmation. Seeds vary slowest."""
    P, out = st.PANELS, []
    for s in seeds:
        for f in focals:
            out += [t for r in st.RIVALS for g in REGIMES for t in seats(P["core"], g, s, f, r)]
            out += [Task(P["nominal"], g, s, (f,)) for g in TUNE_REGIMES] + [Task(P["stress"], g, s, (f,), perturb="stress") for g in TUNE_REGIMES]
            out += [t for r in st.RIVALS for g, x in COMP_LAT for t in seats(P["comp_stress"], g, s, f, r, perturb="stress", lat=((f, x),))]
            if confirm:
                out += [Task(P["flow"], "balanced", s, (f,), flow=x) for x in ("pi20", "pi50")]
    return out


def diagnostic(name: str, focals, seeds) -> list[Task]:
    """D1 crosses the background size with the focal cancel delay; D2 plays reversals and changing regimes against the improver."""
    if name == "d1":
        return [t for s in seeds for f in focals for flow in ("pi20", "thin_book") for x in ("", "slow_cancel") for lat in [((f, x),) if x else ()]
                for t in (Task("c4_d1", "balanced", s, (f,), flow=flow, lat=lat), *seats("c4_d1", "balanced", s, f, "tight", flow=flow, lat=lat))]
    return [t for s in seeds for f in focals for g in ("jump_reversal", "shift") for t in seats("c4_d2", g, s, f, "improver")]


# ====================================================================== seeds
def inventory(blocks: dict, root: Path = ROOT, own=("check4", "CHECK4"), study: str = "check4-v1") -> dict:
    """Every seed this checkout can show: declared ranges, registries, distinct seeds in stored tables, and numbers in source, tests and documents.
    Files and registry entries of this study describe the proposal itself and are left out. `conflicts` are uses that touch a proposed block;
    `mentions` are such numbers in tests and documents, which draw no market by themselves."""
    want, uses = [tuple(b) for b in blocks.values()], [("declared history", lo, hi) for lo, hi in HISTORY]
    mine = lambda p: any(x in str(p.relative_to(root)) for x in own)

    def pairs(x):
        if isinstance(x, dict):
            for v in x.values():
                yield from pairs(v)
        elif isinstance(x, list):
            if len(x) == 2 and all(type(v) is int for v in x) and x[0] <= x[1]:
                yield tuple(x)
            for v in x:
                yield from pairs(v)
        elif type(x) is int:
            yield x, x
    scanned = {"configurations": 0, "registries": 0, "tables": 0, "texts": 0}
    for p in sorted((root / "configs").glob("*.toml")):
        if not mine(p):
            scanned["configurations"] += 1
            uses += [(str(p.relative_to(root)), *r) for r in pairs(tomllib.loads(p.read_text()))]
    for p in (q for d in ("results", "runs", "state") if (root / d).is_dir() for q in sorted((root / d).rglob("*seed*.jsonl"))):
        if not mine(p) and p.resolve() != ev.Claims().path.resolve():
            scanned["registries"] += 1
            entries = [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
            uses += [(str(p.relative_to(root)), *r) for e in entries if e.get("study") != study for r in pairs(e)]
    top = 0
    for p in (q for d in ("results", "runs") if (root / d).is_dir() for q in sorted((root / d).rglob("*.csv*"))):
        raw = gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()
        rd = csv.DictReader(io.StringIO(raw.decode(errors="replace")))
        if "seed" in (rd.fieldnames or ()) and not mine(p):
            scanned["tables"] += 1
            xs = {int(float(r["seed"])) for r in rd if r["seed"]}
            top = max(top, *xs, 0)
            uses += [(str(p.relative_to(root)), x, x) for x in xs if any(ev.overlap((x, x), b) for b in want)]
    num, mentions = re.compile(r"(?<![\w.])\d{6}(?![\w.])"), []
    for p in (q for d in ("src", "scripts", "tests", "docs") if (root / d).is_dir() for q in sorted((root / d).rglob("*")) if q.suffix in (".py", ".md", ".sh")):
        if not mine(p):
            scanned["texts"] += 1
            found = [(str(p.relative_to(root)), int(x), int(x)) for x in num.findall(p.read_text(errors="replace"))]
            if p.relative_to(root).parts[0] in ("src", "scripts"):
                uses += found                                                  # code that could play it
            else:
                mentions += found                                              # a test or a document: listed for review, see CHECK4_RESULTS.md
    bad = sorted({u for u in uses if any(ev.overlap(u[1:], b) for b in want)})
    return {"scanned": scanned, "largest_stored_seed": top, "conflicts": [list(u) for u in bad],
            "mentions": [list(u) for u in sorted({u for u in mentions if any(ev.overlap(u[1:], b) for b in want)})],
            "unobservable": "runs on other machines or in deleted directories cannot be seen"}


def reserve(claims: ev.Claims, study: str, blocks: dict, conflicts: list, meta: dict) -> dict:
    """All blocks exactly as proposed, or nothing, in one step under the registry lock. No shifting."""
    if set(blocks) != set(BLOCKS) or any(type(x) is not int for b in blocks.values() for x in b) or any(len(b) != 2 or b[0] > b[1] for b in blocks.values()):
        raise StageError("malformed seed blocks")
    rs = list(blocks.values())
    if any(ev.overlap(a, b) for i, a in enumerate(rs) for b in rs[:i]):
        raise StageError("the proposed blocks overlap each other")
    with exclusive(claims.path, wait=True) as f:
        rows = claims.entries()
        mine = {e["name"]: e["range"] for e in rows if e["study"] == study and e["kind"] == "reserve"}
        if mine:
            _same("the reservation of this study", mine, {n: list(b) for n, b in blocks.items()})
            return mine
        if conflicts:
            raise StageError(f"seeds were used before: {conflicts[:3]}; the protocol must be reissued")
        hit = [e for e in rows if any(ev.overlap(e["range"], b) for b in rs)]
        if hit:
            raise StageError(f"seeds are claimed by {hit[0]['study']}/{hit[0]['name']}; the protocol must be reissued")
        now = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        claims._append(f, [{"kind": "reserve", "study": study, "name": n, "range": list(b), "proposal": digest(blocks), "at": now, **meta} for n, b in blocks.items()])
        return {n: list(b) for n, b in blocks.items()}


# ====================================================================== running
_W: dict = {}


class TimeUp(StageError):
    pass


def _init(cfg, specs) -> None:
    _W.update(cfg=cfg, specs=specs)


def _chunk(i: int, tasks: list[Task], stop: float) -> tuple[int, list[dict]]:
    """`stop` is on the monotonic clock, which all processes of this machine share. It is checked before every episode."""
    out = []
    for t in tasks:
        if time.monotonic() >= stop:
            raise TimeUp("the time for simulations is over")
        out += [clean(r) for r in tr.play(_W["cfg"], _W["specs"], t)]
    return i, out


def run_tasks(cfg, specs: dict, tasks: list[Task], workers: int, shards: Path, stamp: str, stop: float = float("inf"), guard=None, chunk: int = CHUNK) -> None:
    """Writes one checked shard per chunk. Shards of the same stamp are kept, others are refused. At most two chunks per worker are queued."""
    if len(set(tasks)) != len(tasks):
        raise StageError("duplicate tasks")
    missing = {base_name(n) for t in tasks for n in t.bots} - set(specs)
    if missing:
        raise StageError(f"no bot for {sorted(missing)}")
    parts, ids = parts_of(tasks, chunk), parts_of([as_cell(t) for t in tasks], chunk)
    file = lambda i: shards / f"{i:05d}.json.gz"
    check_dir(shards, len(parts))
    for i in range(len(parts)):
        if file(i).exists():
            read_shard(file(i), stamp, i, ids[i])
    todo = [i for i in range(len(parts)) if not file(i).exists()]

    def keep(i, rows):
        if guard:
            guard()
        write_bytes(file(i), pack({"stamp": stamp, "part": i, "tasks": part_digest(ids[i]), "rows": rows}))
    if guard:
        guard()
    if workers <= 1:
        _init(cfg, specs)
        for i in todo:
            keep(*_chunk(i, parts[i], stop))
        return
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn"), initializer=_init, initargs=(cfg, specs)) as ex:
        live, queue = set(), iter(todo)
        try:
            while True:
                while len(live) < 2 * workers and (i := next(queue, None)) is not None:
                    live.add(ex.submit(_chunk, i, parts[i], stop))
                if not live:
                    return
                done, live = wait(live, return_when=FIRST_COMPLETED)
                for f in done:
                    keep(*f.result())
        except BaseException:
            ex.shutdown(wait=False, cancel_futures=True)
            raise


# ====================================================================== runtime and replay
def decision_times(cfg, spec, seeds) -> dict:
    """Full invariant checks on; warm-up, then five separate runs. The worst p99 counts."""
    warm, *rest = seeds
    bench._run(cfg, "mixed", [warm], spec, True)
    runs = [{"seed": s, **bench._run(cfg, "mixed", [s], spec, True)} for s in rest]
    if len(runs) != 5 or any(r["decision_us"]["n"] < 1 for r in runs):
        raise StageError("the benchmark needs five runs with decisions")
    heavy = bench._run(with_sim(cfg, load_factor=10.0), "mixed", [rest[0]], spec, True)
    return {"p99_us": max(r["decision_us"]["p99"] for r in runs), "max_us": max(r["decision_us"]["max"] for r in runs), "p50_us": max(r["decision_us"]["p50"] for r in runs),
            "events_per_s": min(r["events_per_s"] for r in runs), "load_10x": heavy, "runs": runs,
            "process_peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1e6 if sys.platform == "darwin" else 1e3)}


def sample_run(name: str) -> dict:
    """The one-command sample from an empty environment, timed from outside."""
    t = time.perf_counter()
    r = subprocess.run(["sh", str(ROOT / "scripts" / "check4_sample.sh"), name], capture_output=True, text=True, timeout=600, cwd=ROOT,
                       env={k: v for k, v in os.environ.items() if k not in ("UV_PROJECT_ENVIRONMENT", "PYTHONPATH", "VIRTUAL_ENV")})
    wall = time.perf_counter() - t
    if r.returncode != 0:
        raise StageError(f"the sample of {name} failed: {r.stderr.strip()[-400:]}")
    d = json.loads(r.stdout.strip().splitlines()[-1])
    return {"sample_s": wall, "replay": d["pass"] is True, "inside": d}


def runtime_of(cfg, spec, seeds) -> dict:
    return {**decision_times(cfg, spec, seeds[:6]), **sample_run(spec.name)}


def inference_replay(cfg, spec: BotSpec, regime: str, seed: int) -> dict:
    """Records what one live engine was told and answered, then asks a fresh engine again with the same deliveries. No simulator the second time."""
    s = EpisodeSession(cfg, regime, seed, [spec])
    e, log = s.live[0][0].engine, []
    on_event, decide = e.on_event, e.decide
    e.on_event = lambda x, now: (log.append(("event", now, x, None)), on_event(x, now))[1]

    def answer(now):
        a = decide(now)
        log.append(("decide", now, None, list(a)))
        return a
    e.decide = answer
    s.k.run(s.T)
    r = s.finalize()
    fresh = AgentEngine(spec.cfg, cfg.instrument, spec.factory() if spec.factory else _policy(spec), seed=stable_seed(seed, spec.name), t_end_us=s.T, name=spec.name)
    wrong = 0
    for kind, now, x, acts in log:
        if kind == "event":
            fresh.on_event(x, now)
        else:
            wrong += list(fresh.decide(now)) != acts
    same = (fresh.ledger.cash_sub, fresh.ledger.inventory) == (e.ledger.cash_sub, e.ledger.inventory)
    return {"decisions": sum(k == "decide" for k, *_ in log), "events": sum(k == "event" for k, *_ in log), "different": wrong, "same_books": same, "digest": r.digest,
            "ok": wrong == 0 and same}


def _policy(spec):
    from ..agent.policies import make_policy
    return make_policy(spec.cfg.policy, spec.fill_model, spec.allow_fallback, spec.rl)


def sample(setup: Setup, name: str, seed: int) -> dict:
    """One match in both seats and one solo episode, twice; the venue log replayed; the policy asked again from recorded deliveries."""
    t = time.perf_counter()
    ts = [*seats("c4_sample", "queue_pressure", seed, name, "tight"), Task("c4_sample", "mixed", seed, (name,))]
    a, b = ([clean(r) for x in ts for r in tr.play(setup.cfg, setup.bots, x)] for _ in range(2))
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "events.jsonl"
        s = EpisodeSession(setup.cfg, "mixed", seed, [setup.bots[name]], record_path=str(f))
        s.k.run(s.T)
        r = s.finalize()
        venue = replay_log(f, setup.cfg, r.digest, require_digest=True)
    again = inference_replay(setup.cfg, setup.bots[name], "mixed", seed)
    checks = {"same_rows_twice": canonical(a) == canonical(b), "safe": all(problem_of(x) is None for x in a), "venue_log_replays": venue["ok"] and venue["digest_verified"],
              "inference_replays": again["ok"], "tracing_is_neutral": r.digest == a[-1]["rec_digest"] == again["digest"]}
    return {"policy": name, "artifact": setup.pins[name]["artifact"], "seed": seed, "pass": all(checks.values()), "checks": checks, "venue_commands": venue["commands"],
            "inference": again, "torch_importable": importlib.util.find_spec("torch") is not None, "seconds": time.perf_counter() - t,
            "episodes": [{"market": x["regime"], "seat": x["seat"], "bot": x["bot"], "pnl_ticks": x["pnl"], "lots": x["lots"], "digest": x["digest"]} for x in a]}


# ====================================================================== the study
class Study:
    """One run directory. `play`, `runtime`, `claims` and `now` can be replaced, which the pipeline test uses."""

    def __init__(self, config: Path, out: Path, play=run_tasks, runtime=runtime_of, claims: ev.Claims | None = None, setup: Setup | None = None, say=print, now=time.time) -> None:
        self.setup, self.out, self.play, self.runtime, self.say, self.now = setup or load_setup(config), Path(out), play, runtime, say, now
        self.claims, self.raw = claims or ev.Claims(), self.setup.raw
        self.stop_at = datetime.fromisoformat(self.raw["stop_at"]).timestamp()
        self.code = self.snapshot()

    # ---------------------------------------------------------------- files
    def snapshot(self) -> dict:
        """The package as it is on disk, committed or not, without the two report writers, plus every file that determines a policy or a number."""
        pkg = ROOT / "src" / "aegismm"
        ps = [p for p in sorted(pkg.rglob("*.py")) if str(p.relative_to(pkg)) not in REPORT_ONLY] + [ROOT / "uv.lock", ROOT / "pyproject.toml", *self.setup.files]
        d = {str(p.relative_to(ROOT)): file_sha(p) for p in ps}
        return {"files": d, "sha256": digest(d)}

    def guard(self) -> None:
        if self.snapshot()["sha256"] != self.code["sha256"]:
            raise StageError("the source or an input changed during the run; the running chunk is discarded")

    def get(self, name: str) -> dict:
        p = self.out / name
        if not p.is_file():
            raise StageError(f"missing {p}: run the earlier stage first")
        try:
            return json.loads(p.read_bytes())
        except ValueError as e:
            raise StageError(f"{p} is damaged") from e

    def put(self, name: str, obj) -> dict:
        write_bytes(self.out / name, canonical(obj))
        return obj

    def put_seal(self, name: str, body: dict) -> dict:
        return self.put(name, {"body": body, "sha256": digest(body)})["body"]

    def get_seal(self, name: str) -> dict:
        d = self.get(name)
        if set(d) != {"body", "sha256"} or digest(d["body"]) != d["sha256"]:
            raise StageError(f"the seal {name} is broken")
        return d["body"]

    def log(self, **kw) -> None:
        with exclusive(self.out / "status.jsonl", wait=True) as f:
            f.seek(0, 2)
            f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **kw}, sort_keys=True) + "\n")

    def left(self) -> float:
        return self.stop_at - self.now()

    def forecast(self, episodes: int, spe: float, extra_s: float) -> float:
        need = self.raw["forecast_factor"] * spe * episodes + extra_s
        if need > self.left():
            raise StageError(f"insufficient time: {episodes} episodes need {need:.0f} s at twice the measured cost, {self.left():.0f} s are left")
        return need

    def seeds(self, block: str) -> list[int]:
        lo, hi = self.get("preflight.json")["allocation"][block]
        return list(range(lo, hi + 1))

    # ---------------------------------------------------------------- preflight and smoke
    def preflight(self) -> dict:
        inv = inventory(self.raw["seeds"])
        at = reserve(self.claims, self.raw["study"], self.raw["seeds"], inv["conflicts"], {"run": str(self.out), "source": self.code["sha256"]})
        git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout
        d = {"allocation": at, "inventory": inv, "git": {"head": git("rev-parse", "HEAD").strip(), "status": git("status", "--short").splitlines()},
             "python": sys.version, "platform": platform.platform(), "cpus": os.cpu_count()}
        if (self.out / "preflight.json").is_file():
            _same("allocation of this run directory", self.get("preflight.json")["allocation"], at)
        else:
            self.put("preflight.json", d)
        self.log(stage="preflight", event="done", source=self.code["sha256"])
        return d

    def smoke(self) -> dict:
        """Debug seeds only: the costliest match shapes in small chunks over the real pool, worker equality, strict rows, then speed on an idle machine."""
        name = f"smoke/{self.code['sha256'][:16]}.json"
        if (self.out / name).is_file() or (self.out / "freeze.json").is_file():
            raise StageError("this source already passed its smoke stage, or the study is frozen")
        dbg, cfg, bots, slate, t0 = self.seeds("debug"), self.setup.cfg, self.setup.bots, self.raw["slate"], time.time()
        costly = [n for n in ("C", "MP" if "MP" in slate else "H") if n in slate]
        match = [t for s in dbg[:5] for f in costly for t in (*seats("c4_core", "trend", s, f, st.COPY), *seats("c4_comp_stress", "thin", s, f, st.COPY, perturb="stress", lat=((f, "slow_feed"),)))]
        solo = [Task("c4_stress", g, s, (f,), perturb="stress") for s in dbg[5:8] for f in slate for g in TUNE_REGIMES]
        whole = panel(slate, dbg[8:9], confirm=True) + [t for d in ("d1", "d2") for t in diagnostic(d, [n for n in slate if n not in st.CONTROLS], dbg[9:10])]
        out, spe, bad, rows_n = {}, {}, [], 0
        tmp = self.out / "smoke" / f"tmp-{int(t0)}"
        try:
            for label, ts in (("match", match), ("solo", solo), ("whole", whole)):
                t = time.time()
                self.play(cfg, bots, ts, self.raw["workers"], tmp / label, "debug", chunk=2)
                spe[label] = (time.time() - t) / len(ts)
                rows = read_rows(tmp / label, "debug", [as_cell(x) for x in ts], 2)
                bad += check_rows(rows, [as_cell(x) for x in ts], slate)
                rows_n += len(rows)
                out[label] = rows
            some = match[:4] + solo[:2]
            self.play(cfg, bots, some, 1, tmp / "serial", "debug", chunk=2)
            serial = read_rows(tmp / "serial", "debug", [as_cell(x) for x in some], 2)
            equal = canonical(serial) == canonical(read_rows(tmp / "match", "debug", [as_cell(x) for x in match], 2)[:8] + out["solo"][:2])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        speed = {n: self.runtime(cfg, bots[n], dbg[10:16]) for n in slate}
        t = time.time()
        d = st.Draws(160, 1)
        d.es([[float((i * 7919 + j * 104729) % 1000) for j in range(32)] for i in range(160)])
        stat_s = 30 * (time.time() - t)                                               # generous: about a dozen such resamplings per comparison
        ok = equal and not bad and all(v["replay"] for v in speed.values())
        r = {"source": self.code["sha256"], "episodes": len(match) + len(solo) + len(whole) + len(some), "rows": rows_n, "problems": bad[:20], "workers_equal_script": equal,
             "seconds_per_episode": spe, "worst_seconds_per_episode": max(spe.values()), "statistics_s": stat_s, "runtime": speed, "wall_s": time.time() - t0, "pass": ok,
             "activation": {n: st.activation_of(out["match"] + out["whole"], n) for n in ("M", "MP") if n in slate}}
        self.put(name if ok else f"smoke/failed-{int(t0)}.json", r)
        self.log(stage="smoke", event="finished", wall_s=time.time() - t0, passed=ok)
        return r

    # ---------------------------------------------------------------- freeze
    def body(self) -> dict:
        """Everything that must not change once an evaluation seed is open."""
        slate, ids = self.raw["slate"], lambda ts: {"episodes": len(ts), "rows": sum(len(t.bots) for t in ts), "sha256": part_digest([as_cell(t) for t in ts])}
        diag = [n for n in slate if n not in st.CONTROLS]
        return {"schema": "aegismm.check4.freeze/1", "source": self.code, "config": digest(self.raw), "policies": self.setup.pins, "slate": slate, "limits": st.LIMITS,
                "scales": [list(s) for s in st.SCALES], "draws": self.raw["draws"], "allocation": self.get("preflight.json")["allocation"], "stop_at": self.raw["stop_at"],
                "statistical_seeds": {"develop": self.seeds("statistics")[0], "confirm": self.seeds("statistics")[1],
                                      **{d: st.stream(self.seeds("statistics")[0], d) for d in self.raw["diagnostics"]}},
                "tasks": {"develop": ids(panel(slate, self.seeds("develop"))),
                          "confirm": {c: ids(panel((c, st.INCUMBENT), self.seeds("confirm"), True)) for c in st.SELECTABLE if c in slate},
                          **{d: ids(diagnostic(d, diag, self.seeds(d))) for d in self.raw["diagnostics"]}}}

    def freeze(self) -> dict:
        sm = self.get(f"smoke/{self.code['sha256'][:16]}.json")
        if not sm["pass"]:
            raise StageError("the smoke stage failed")
        b = self.body()
        spe, n, c = sm["worst_seconds_per_episode"], b["tasks"]["develop"]["episodes"], max(x["episodes"] for x in b["tasks"]["confirm"].values())
        need = self.forecast(n + c, spe, 2 * sm["statistics_s"])
        self.put_seal("freeze.json", {**b, "smoke": digest(sm)})
        self.log(stage="freeze", event="done", forecast_s=need, left_s=self.left())
        return {"forecast_s": need, "left_s": self.left(), "develop": n, "confirm": c}

    def frozen(self) -> dict:
        s = self.get_seal("freeze.json")
        if {k: v for k, v in s.items() if k != "smoke"} != self.body():
            raise StageError("the source, the configuration, a policy or the seeds differ from the frozen study")
        return s

    # ---------------------------------------------------------------- one evidence stage
    def evidence(self, stage: str, focals: list, tasks: list[Task], extra) -> tuple[list[dict], list, dict]:
        """Opens the seeds and plays. Interrupted evidence stays spent; only the identical inputs may continue it."""
        s, seeds, cells = self.frozen(), self.seeds(stage), [as_cell(t) for t in tasks]
        want = s["tasks"][stage] if stage != "confirm" else s["tasks"]["confirm"][focals[0]]
        _same(f"task list of {stage}", part_digest(cells), want["sha256"])
        core = {"stage": stage, "seeds": seeds, "focals": list(focals), "stat_seed": s["statistical_seeds"][stage], "draws": s["draws"], "freeze": digest(s),
                "source": self.code["sha256"], "tasks": want["sha256"], "chunk": CHUNK}
        f = self.out / stage / "inputs.json"
        if not f.is_file():
            self.put(f"{stage}/inputs.json", {**core, **extra()})
            write_bytes(self.out / stage / "tasks.json.gz", pack([list(c) for c in cells]))
        inputs = self.get(f"{stage}/inputs.json")
        _same(f"inputs of {stage}", {k: inputs.get(k) for k in core}, core)
        _same(f"stored tasks of {stage}", digest(unpack(self.out / stage / "tasks.json.gz")), core["tasks"])
        stamp = digest(inputs)
        self.claims.open(self.raw["study"], stage, [seeds[0], seeds[-1]], stamp, core["tasks"])
        self.log(stage=stage, event="opened", episodes=len(tasks), stamp=stamp)
        self.say(f"{stage}: {len(tasks)} episodes on seeds {seeds[0]}-{seeds[-1]}")
        t0 = time.time()
        try:
            self.play(self.setup.cfg, self.setup.bots, tasks, self.raw["workers"], self.out / stage / "shards", stamp, stop=time.monotonic() + self.left(), guard=self.guard)
        finally:
            self.log(stage=stage, event="stopped", wall_s=time.time() - t0)
        return read_rows(self.out / stage / "shards", stamp, cells, CHUNK), cells, inputs

    def undecided(self, stage: str) -> None:
        if (self.out / stage / "decision.json").is_file():
            raise StageError(f"{stage} is decided; it is never repeated")

    def smoke_of_freeze(self, s: dict) -> dict:
        sm = self.get(f"smoke/{self.code['sha256'][:16]}.json")
        _same("smoke result of the frozen study", digest(sm), s["smoke"])
        return sm

    def develop(self) -> dict:
        self.undecided("develop")
        s = self.frozen()
        sm, slate = self.smoke_of_freeze(s), self.raw["slate"]
        tasks = panel(slate, self.seeds("develop"))
        self.forecast(len(tasks), sm["worst_seconds_per_episode"], sm["statistics_s"])
        rt = {n: {k: v[k] for k in ("p99_us", "sample_s", "replay")} for n, v in sm["runtime"].items()}
        d = st.decide(*self.evidence("develop", slate, tasks, lambda: {"runtime": rt}))
        self.guard()
        self.put("develop/decision.json", d)
        if d["pass"]:
            self.put_seal("selection.json", {"candidate": d["selected"], "artifact": self.setup.pins[d["selected"]], "development": digest(d), "freeze": digest(s)})
        return d

    def selection(self) -> str:
        d, s = self.get("develop/decision.json"), self.frozen()
        if not d["pass"]:
            raise StageError(f"development selected nothing ({d['reason']}); confirmation stays closed")
        x = self.get_seal("selection.json")
        _same("selection seal", x, {"candidate": d["selected"], "artifact": self.setup.pins[d["selected"]], "development": digest(d), "freeze": digest(s)})
        return d["selected"]

    def confirm(self) -> dict:
        """One candidate, one fixed sample, once."""
        self.undecided("confirm")
        c = self.selection()
        sm = self.smoke_of_freeze(self.frozen())
        tasks = panel((c, st.INCUMBENT), self.seeds("confirm"), True)
        if not (self.out / "confirm" / "shards").is_dir():
            self.forecast(len(tasks), sm["worst_seconds_per_episode"], sm["statistics_s"])
        run = lambda: {"candidate": c, "runtime": {c: {k: v for k, v in self.runtime(self.setup.cfg, self.setup.bots[c], self.seeds("debug")[10:16]).items() if k in ("p99_us", "sample_s", "replay")}}}
        d = st.decide(*self.evidence("confirm", [c, st.INCUMBENT], tasks, run))
        self.guard()
        self.put("confirm/decision.json", d)
        return d

    def diagnose(self) -> dict:
        """D1 and D2, after the verdicts that they must not influence. Only completeness is decided here; tables come from the report."""
        dev = self.get("develop/decision.json")
        if dev["pass"] and not (self.out / "confirm" / "decision.json").is_file():
            raise StageError("the confirmation comes first")
        sm, out = self.smoke_of_freeze(self.frozen()), {}
        focals = [n for n in self.raw["slate"] if n not in st.CONTROLS]
        for name in self.raw["diagnostics"]:
            self.undecided(name)
            tasks = diagnostic(name, focals, self.seeds(name))
            self.forecast(len(tasks), sm["worst_seconds_per_episode"], 60.0)
            rows, cells, _ = self.evidence(name, focals, tasks, dict)
            bad = check_rows(rows, cells, focals)
            out[name] = self.put(f"{name}/decision.json", {"stage": name, "episodes": len(cells), "problems": bad[:50], "problem_count": len(bad), "promotes": False,
                                                           "complete": not bad})
        return {**out, "pass": all(v["complete"] for v in out.values())}


STAGES = ("preflight", "smoke", "freeze", "develop", "confirm", "diagnose")


def run(stage: str, config: Path, out: Path) -> dict:
    """One writer per run directory."""
    out.mkdir(parents=True, exist_ok=True)
    with exclusive(out / ".lock", wait=False):
        return getattr(Study(config, out), stage)()


__all__ = ["EvidenceError", "STAGES", "Study", "diagnostic", "inventory", "load_setup", "panel", "reserve", "run", "sample"]
