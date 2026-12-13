"""CHECK 3 stages that play episodes. Order: preflight, smoke, develop, pilot, freeze, validate, final. Every stage checks what it needs,
spends its seeds before the first episode and decides from the rows it reads back from disk. A closed stage closes the study."""
from __future__ import annotations

import dataclasses
import json
import os
import platform
import resource
import shutil
import subprocess
import sys
import time
import tracemalloc
from functools import partial
from pathlib import Path

from ..agent.check3 import Check3Policy, RuleSpec
from ..config import with_sim
from ..sim.scenarios import TUNE_REGIMES
from . import bench, check3_evidence as ev, check3_stats as st, check3_trace as tr
from .check3_policies import STREAM, Setup, load_setup, parse_manifest
from .check3_rows import EvidenceError, as_cell, canonical, clean, digest, pack, read_rows, unpack, unsafe
from .p4_config import ROOT, StageError, exclusive, write_bytes
from .p4_run import Task, run_task

REVIEWED = "7ccddba7c3f3c7bd3810c2bd9f7e4b22be838bd2"
REGIMES = ("balanced", "trend", "thin", "queue_pressure")
FOCALS = ("s4_tuned", "s5h", "c4_quantile", "retain_v1", "step_v1", "improver")
LAT = (("jump_reversal", "slow_feed"), ("queue_pressure", "slow_cancel"))
CHUNK = 24


# ====================================================================== panels
def seats(panel, regime, seed, focal, rival, lat=()) -> list[Task]:
    return [Task(panel, regime, seed, o, lat=lat) for o in ((focal, rival), (rival, focal))]


def panel(focals, seeds, transfer: bool = False) -> list[Task]:
    """The complete panel of check3.md section 3. Seeds vary slowest, so an interrupted run has finished whole seeds."""
    P, out = st.PANELS, []
    for s in seeds:
        for f in focals:
            out += [t for r in st.CORE_RIVALS if r != f for g in REGIMES for t in seats(P["core"], g, s, f, r)]
            out += [Task(P["nominal"], g, s, (f,)) for g in TUNE_REGIMES]
            out += [Task(P["stress"], g, s, (f,), perturb="stress") for g in TUNE_REGIMES]
            out += [t for g, x in LAT for t in seats(P["latency"], g, s, f, "tight", ((f, x),))]
            if transfer:
                out += [t for g in REGIMES for t in seats(P["transfer"], g, s, f, "touch_holder")]
    return out


# ====================================================================== runtime
def decision_times(cfg, spec, seeds) -> dict:
    """check3.md section 5: warm-up on the first debug seed, five separate runs, the worst p99 counts."""
    warm, *rest = seeds
    bench._run(cfg, "mixed", [warm], spec, True)
    runs = [{"seed": s, **bench._run(cfg, "mixed", [s], spec, True)} for s in rest]
    if len(runs) != 5 or any(r["decision_us"]["n"] < 1 for r in runs):
        raise StageError("the benchmark needs five runs with decisions")
    return {"p99_us": max(r["decision_us"]["p99"] for r in runs), "runs": runs}


def profile(cfg, spec, seed: int) -> dict:
    """Reported only: 10x load and the memory of one episode."""
    heavy = bench._run(with_sim(cfg, load_factor=10.0), "mixed", [seed], spec, True)
    tracemalloc.start()
    bench._run(cfg, "mixed", [seed], spec, True)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"load_10x": heavy, "peak_traced_mb": peak / 1e6, "process_peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1e6 if sys.platform == "darwin" else 1e3)}


def sample_run(name: str) -> dict:
    """The one-command sample from an empty environment, timed from outside."""
    t = time.perf_counter()
    r = subprocess.run(["sh", str(ROOT / "scripts" / "check3_sample.sh"), name], capture_output=True, text=True, timeout=600, cwd=ROOT,
                       env={k: v for k, v in os.environ.items() if k not in ("UV_PROJECT_ENVIRONMENT", "PYTHONPATH", "VIRTUAL_ENV")})
    wall = time.perf_counter() - t
    if r.returncode != 0:
        raise StageError(f"the sample of {name} failed: {r.stderr.strip()[-400:]}")
    d = json.loads(r.stdout.strip().splitlines()[-1])
    return {"sample_s": wall, "replay": d["replay"] is True and d["safe"] is True, "inside": d}


def runtime_of(cfg, spec, seeds) -> dict:
    return {**decision_times(cfg, spec, seeds[:6]), **sample_run(spec.name)}


def sample(setup: Setup, name: str, seed: int) -> dict:
    """What scripts/check3_sample.sh runs: one match in both seats and one solo episode on a debug seed, everything twice."""
    ts = [*seats("c3_sample", "queue_pressure", seed, name, "tight"), Task("c3_sample", "mixed", seed, (name,))]
    t = time.perf_counter()
    a, b = ([clean(r) for x in ts for r in tr.play(setup.cfg, setup.bots, x)] for _ in range(2))
    return {"policy": name, "seed": seed, "replay": canonical(a) == canonical(b), "safe": not any(unsafe(a).values()), "episodes": 2 * len(ts),
            "seconds": time.perf_counter() - t, "eligibility": setup.manifests[name]["eligibility"],
            "episodes_played": [{"market": r["regime"], "seat": r["seat"], "bot": r["bot"], "pnl_ticks": r["pnl_sub"] / 100, "lots": r["lots"], "digest": r["digest"]}
                                for r in a]}


# ====================================================================== the study
class Study:
    """One run directory. `play`, `runtime` and `claims` can be replaced, which the pipeline test uses to pass every gate without
    a simulator and without a real seed."""

    def __init__(self, config: Path, out: Path, play=ev.run_tasks, runtime=runtime_of, claims: ev.Claims | None = None, setup: Setup | None = None, say=print) -> None:
        self.setup, self.out, self.play, self.runtime, self.say = setup or load_setup(config), Path(out), play, runtime, say
        self.claims = claims or ev.Claims()
        self.raw = self.setup.raw
        self.code = self.snapshot()

    # ---------------------------------------------------------------- files
    def snapshot(self) -> dict:
        return ev.snapshot(list(self.setup.files))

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

    def log(self, **kw) -> None:
        with exclusive(self.out / "status.jsonl", wait=True) as f:
            f.seek(0, 2)
            f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **kw}, sort_keys=True) + "\n")

    def status(self) -> list[dict]:
        p = self.out / "status.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.is_file() else []

    def remaining(self) -> float:
        return 3600 * self.raw["wall_hours"] - sum(e.get("wall_s", 0.0) for e in self.status())

    # ---------------------------------------------------------------- preflight
    def preflight(self) -> dict:
        inv = ev.inventory()
        meta = {"run": str(self.out), "source": self.code["sha256"]}
        at = self.claims.reserve(self.raw["study"], self.raw["seeds"], [*ev.HISTORY, *((x, x) for _, x in inv["conflicts"])], meta)
        git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout
        c = self.setup.cfg
        for n, m in self.setup.manifests.items():
            f = self.out / "policies" / f"{n}.json"
            if f.is_file() and f.read_bytes() != canonical(m):
                raise StageError(f"{f} describes another policy")
            if not f.is_file():
                self.put(f"policies/{n}.json", m)
            parse_manifest(f.read_bytes(), c)
        for p in self.setup.files[:2]:
            dst = self.out / "config" / p.name
            if not dst.is_file():
                write_bytes(dst, p.read_bytes())
        d = {"allocation": at, "inventory": inv, "git": {"head": git("rev-parse", "HEAD").strip(), "status": git("status", "--short").splitlines(), "reviewed": REVIEWED,
                                                        "tracked_changes_since_review": git("diff", "--stat", REVIEWED).splitlines()},
             "contract": {"instrument": dataclasses.asdict(c.instrument), "latency": dataclasses.asdict(c.latency), "sim": dataclasses.asdict(c.sim),
                          "agents": {n: dataclasses.asdict(self.setup.bots[n].cfg) for n in ("s5h", "s4_tuned", "c4_quantile")}},
             "python": sys.version, "platform": platform.platform(), "cpus": os.cpu_count()}
        if c.sim.episode_s != 150.0 or any(self.setup.bots[n].cfg.size != 1 for n in self.setup.bots):
            raise StageError("the study is defined for 150 s sessions and one-lot quotes")
        old = self.out / "preflight.json"
        if old.is_file():
            if self.get("preflight.json")["allocation"] != at:
                raise StageError("the run directory belongs to another allocation")
        else:
            self.put("preflight.json", d)
        self.log(stage="preflight", event="done", source=self.code["sha256"])
        return d

    def seeds(self, block: str, n: int | None = None) -> list[int]:
        lo, hi = self.get("preflight.json")["allocation"][block]
        s = list(range(lo, hi + 1))
        return s if n is None else s[:n]

    # ---------------------------------------------------------------- smoke
    def smoke(self) -> dict:
        """Debug seeds only. Parity, observer neutrality, worker equality, one-change replays, speed, and a timed batch for the forecast."""
        self.need_open("smoke")
        name = f"smoke/{self.code['sha256'][:16]}.json"
        if (self.out / name).is_file():
            raise StageError("this source already passed its smoke stage")
        dbg, cfg, bots = self.seeds("debug"), self.setup.cfg, self.setup.bots
        used, t0 = 0, time.time()
        cap = self.raw["debug_episodes"] - sum(e.get("debug_episodes", 0) for e in self.status())
        s4 = bots["s4_tuned"]
        off = dataclasses.replace(s4, factory=partial(Check3Policy, s4.cfg, s4.fill_model, RuleSpec()))
        if cap < 300:
            raise StageError("the cap on debug episodes leaves no room for another smoke stage")
        try:
            # 1. parity, with the bot name and hence the random stream held fixed
            ts = [t for g in REGIMES for t in seats("c3_debug", g, dbg[6], "s4_tuned", "tight")]
            keep = ("digest", "pnl_sub", "fills", "orders", "cancels", "rms")
            view = lambda rows: [[r[k] for k in keep] for r in rows]
            native = view(r for t in ts for r in run_task(cfg, bots, t))
            wrapped = view(r for t in ts for r in tr.play(cfg, {**bots, "s4_tuned": off}, t))
            again = view(r for t in ts for r in tr.play(cfg, bots, t))
            tmp = self.out / "smoke" / "worker-check"
            shutil.rmtree(tmp, ignore_errors=True)
            try:
                pooled = view(self.play(cfg, bots, ts, 2, tmp, "debug", chunk=4))
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            used += 4 * len(ts)
            parity = {"disabled_rule_is_parent": wrapped == native, "observer_is_neutral": again == native, "workers_equal_script": pooled == native, "episodes": 4 * len(ts)}
            # 2. one forced change per episode, the parent everywhere else
            pairs = []
            for a in st.ARMS:
                rule = RuleSpec(**self.setup.manifests[a]["rule"])
                for s in dbg[10:13]:
                    for g in REGIMES:
                        for seat in (0, 1):
                            pairs.append({"arm": a, **tr.paired_replay(cfg, s4, rule, bots["tight"], g, s, seat)})
                            used += 2
            # 3. a timed piece of the real panel
            batch = panel(("s5h", "retain_v1"), dbg[7:8])
            t = time.time()
            rows = self.play(cfg, bots, batch, self.raw["workers"], self.out / "smoke" / f"batch-{int(t0)}", "debug")
            spe = (time.time() - t) / len(batch)
            used += len(batch)
            bad = unsafe(rows)
            # 4. speed on an otherwise idle pool
            speed = {}
            for n in (*st.ARMS, st.INCUMBENT, st.PARENT):
                speed[n] = {**self.runtime(cfg, bots[n], dbg[:6]), "profile": profile(cfg, bots[n], dbg[0])}
                used += 6 + 1 + 1 + 6
        finally:
            self.log(stage="smoke", event="finished", wall_s=time.time() - t0, debug_episodes=used)
        ok = all(v for k, v in parity.items() if k != "episodes") and not any(bad.values())
        d = {"source": self.code["sha256"], "parity": parity, "replays": pairs, "batch": {"episodes": len(batch), "seconds_per_episode": spe, "unsafe": bad},
             "runtime": speed, "debug_episodes": used, "pass": ok}
        self.put(name if ok else f"smoke/failed-{int(t0)}.json", d)
        return d

    def smoke_result(self) -> dict:
        return self.get(f"smoke/{self.code['sha256'][:16]}.json")

    # ---------------------------------------------------------------- seals
    def need_open(self, stage: str) -> None:
        """Nothing runs after a closed gate, and nothing runs twice."""
        for s in ("develop", "pilot", "validate", "final"):
            f = self.out / s / "decision.json"
            if f.is_file() and (s == stage or not self.get(f"{s}/decision.json")["pass"]):
                raise StageError(f"{s} is decided; " + ("it is never repeated" if s == stage else "the study is closed"))

    def base_seal(self, candidate: str) -> dict:
        """Everything that must not change from the selection on."""
        names = (candidate, st.INCUMBENT, *st.CORE_RIVALS, "touch_holder")
        return {"schema": "aegismm.check3.seal/1", "source": self.code, "config": digest(self.raw), "candidate": candidate,
                "policies": {n: self.setup.manifests[n]["sha256"] for n in names}, "limits": st.LIMITS, "gaps": st.GAPS, "draws": st.DRAWS,
                "stat_seeds": {k: self.seeds("statistics")[v] for k, v in STREAM.items()}, "allocation": self.get("preflight.json")["allocation"],
                "eligibility": self.setup.manifests[candidate]["eligibility"]}

    def put_seal(self, name: str, body: dict) -> dict:
        return self.put(name, {"body": body, "sha256": digest(body)})["body"]

    def get_seal(self, name: str) -> dict:
        d = self.get(name)
        if set(d) != {"body", "sha256"} or digest(d["body"]) != d["sha256"]:
            raise StageError(f"the seal {name} is broken")
        return d["body"]

    def selection(self) -> dict:
        if not self.get("develop/decision.json")["pass"]:
            raise StageError("development selected nothing; the study is closed")
        s = self.get_seal("selection.json")
        if s != self.base_seal(s["candidate"]):
            raise StageError("the source, the configuration or a policy differs from the selection seal")
        if s["candidate"] != self.get("develop/decision.json")["selected"]:
            raise StageError("the seal names another arm than the decision")
        return s

    # ---------------------------------------------------------------- one evidence stage
    def evidence(self, stage: str, focals, seeds: list[int], extra: dict, seal: str, after=None) -> dict:
        tasks = panel(focals, seeds, transfer=stage == "final")
        ids = [list(as_cell(t)) for t in tasks]
        core = {"stage": stage, "seeds": seeds, "focals": list(focals), "stat_seed": self.seeds("statistics")[STREAM[stage]], "draws": st.DRAWS, "seal": seal,
                "source": self.code["sha256"], "tasks": digest(ids), "chunk": CHUNK}
        if self.remaining() <= 0:
            raise StageError("the time budget of the study is used up")
        f = self.out / stage / "inputs.json"
        inputs = self.get(f"{stage}/inputs.json") if f.is_file() else None
        if inputs is None:
            inputs = {**core, **(extra() if callable(extra) else extra)}
            write_bytes(self.out / stage / "tasks.json.gz", pack(ids)) if not (self.out / stage / "tasks.json.gz").is_file() else None
            self.put(f"{stage}/inputs.json", inputs)
        if {k: inputs.get(k) for k in core} != core or digest(unpack(self.out / stage / "tasks.json.gz")) != core["tasks"]:
            raise StageError(f"{f} describes another run")
        stamp = digest(inputs)
        self.claims.open(self.raw["study"], stage, [seeds[0], seeds[-1]], stamp, core["tasks"])
        self.log(stage=stage, event="opened", episodes=len(tasks), stamp=stamp)
        self.say(f"{stage}: {len(tasks)} episodes on seeds {seeds[0]}-{seeds[-1]}")
        t0 = time.time()
        try:
            self.play(self.setup.cfg, self.setup.bots, tasks, self.raw["workers"], self.out / stage / "shards", stamp, guard=self.guard, deadline=t0 + self.remaining(), chunk=CHUNK)
            wall = time.time() - t0
            total = wall + sum(e.get("wall_s", 0.0) for e in self.status() if e.get("stage") == stage)         # with interrupted attempts
            if not (self.out / stage / "cost.json").is_file():
                self.put(f"{stage}/cost.json", {"seconds": total, **(after(total / len(tasks), self.remaining() - wall) if after else {})})
            cells = [as_cell(t) for t in tasks]
            rows = read_rows(self.out / stage / "shards", stamp, cells, CHUNK)
            d = st.decide(rows, cells, {**inputs, **self.get(f"{stage}/cost.json")})
            self.guard()
            self.put(f"{stage}/decision.json", d)
        finally:
            self.log(stage=stage, event="finished", wall_s=time.time() - t0)
        return d

    def forecast(self, episodes: int, spe: float) -> None:
        if episodes * spe > self.remaining():
            raise StageError(f"insufficient budget: {episodes} episodes need {episodes * spe:.0f} s, {self.remaining():.0f} s are left")

    # ---------------------------------------------------------------- stages
    def develop(self) -> dict:
        self.need_open("develop")
        sm = self.smoke_result()
        if not sm["pass"]:
            raise StageError("the smoke stage failed")
        seeds = self.seeds("develop")
        self.forecast(len(panel(FOCALS, seeds[:1])) * len(seeds), sm["batch"]["seconds_per_episode"])
        d = self.evidence("develop", FOCALS, seeds, {"runtime": {a: {k: sm["runtime"][a][k] for k in ("p99_us", "sample_s", "replay")} for a in st.ARMS}}, "development")
        if d["pass"]:
            self.put_seal("selection.json", self.base_seal(d["selected"]))
        return d

    def pilot(self) -> dict:
        self.need_open("pilot")
        s = self.selection()
        return self.evidence("pilot", (s["candidate"], st.INCUMBENT), self.seeds("pilot"), {"candidate": s["candidate"]}, digest(s),
                             after=lambda spe, left: {"seconds_per_episode": spe, "remaining_s": left})

    def freeze(self) -> dict:
        if (self.out / "judge.json").is_file():
            raise StageError("the judges are already sealed")
        self.need_open("freeze")
        s, p = self.selection(), self.get("pilot/decision.json")
        if not p["pass"]:
            raise StageError(f"the pilot closed the study: {p['reason']}")
        ids = {k: digest([list(as_cell(t)) for t in panel((s["candidate"], st.INCUMBENT), self.seeds(k, p["n"]), k == "final")]) for k in ("validate", "final")}
        d = self.put_seal("judge.json", {"selection": digest(s), "n": p["n"], "tasks": ids})
        self.log(stage="freeze", event="done", n=p["n"])
        return d

    def judge(self, stage: str) -> dict:
        self.need_open(stage)
        s, j = self.selection(), self.get_seal("judge.json")
        if j["selection"] != digest(s) or j["n"] != self.get("pilot/decision.json")["n"]:
            raise StageError("the judge seal belongs to another selection or pilot")
        if stage == "final" and not self.get("validate/decision.json")["pass"]:
            raise StageError("validation did not pass")
        seeds, two = self.seeds(stage, j["n"]), (s["candidate"], st.INCUMBENT)
        tasks = panel(two, seeds, stage == "final")
        if digest([list(as_cell(t)) for t in tasks]) != j["tasks"][stage]:
            raise StageError("the task list differs from the sealed one")
        left = {"validate": 184, "final": 100}[stage] * j["n"]
        self.forecast(left, self.get("pilot/cost.json")["seconds_per_episode"])
        spec = self.setup.bots[s["candidate"]]
        return self.evidence(stage, two, seeds, lambda: {"candidate": s["candidate"], "runtime": self.runtime(self.setup.cfg, spec, self.seeds("debug")[:6])}, digest(j))

    def validate(self) -> dict:
        return self.judge("validate")

    def final(self) -> dict:
        return self.judge("final")


STAGES = ("preflight", "smoke", "develop", "pilot", "freeze", "validate", "final")


def run(stage: str, config: Path, out: Path) -> dict:
    """One writer per run directory."""
    out.mkdir(parents=True, exist_ok=True)
    with exclusive(out / ".lock", wait=False):
        return getattr(Study(config, out), stage)()


__all__ = ["EvidenceError", "Study", "STAGES", "panel", "run", "sample"]
