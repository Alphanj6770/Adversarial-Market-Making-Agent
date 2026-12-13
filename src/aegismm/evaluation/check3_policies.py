"""CHECK 3 configuration and policy manifests. A manifest names every input of a research policy by hash and can rebuild it. It is not
a deployment bundle: `agent.bundle.load_bundle` refuses it, and no manifest is ever marked deployable."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import tomllib
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from ..agent.bundle import load_bundle
from ..agent.check3 import Check3Policy, RuleSpec, TouchHolder
from ..config import Config, load_config
from . import check3_stats as st
from .check3_rows import digest
from .p4_config import ROOT, StageError, load as load_p4, spec_digest
from .phase4 import rule_bots
from .runner import BotSpec

SCHEMA, MANIFEST = "check3.v1", "aegismm.check3.policy/1"
ELIGIBILITY = {"s4_tuned": "unconfirmed: binned fill counts", "s5h": "unconfirmed: binned fill counts inside a learned policy",
               "c4_quantile": "unconfirmed: binned fill counts inside a learned policy", "retain_v1": "unconfirmed: binned fill counts of the parent",
               "step_v1": "unconfirmed: binned fill counts of the parent"}
KEYS = {"schema", "study", "workers", "wall_hours", "debug_episodes", "draws", "reference", "bundles", "rules", "transfer", "seeds", "limits", "gaps"}
BLOCKS = ("debug", "develop", "pilot", "validate", "final", "statistics", "future_fit", "future_calibration", "future_optimizer")
STREAM = {"develop": 0, "pilot": 1, "validate": 2, "final": 3}           # offset in the statistics block


def file_sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _same(what: str, got, want) -> None:
    if got != want:
        raise StageError(f"{what}: {got} is not {want}")


@dataclass(frozen=True)
class Setup:
    raw: dict
    cfg: Config                     # market, score and agent defaults of the reference study
    manifests: dict                 # name -> manifest
    bots: dict                      # name -> BotSpec
    files: tuple                    # everything on disk that determines a policy or a number, besides the package


def load_setup(path: Path) -> Setup:
    path = Path(path).resolve()
    raw = tomllib.loads(path.read_text())
    _same("keys of the study configuration", sorted(raw), sorted(KEYS))
    _same("schema", raw["schema"], SCHEMA)
    _same("seed blocks", sorted(raw["seeds"]), sorted(BLOCKS))
    _same("limits", raw["limits"], st.LIMITS)
    _same("gaps", raw["gaps"], st.GAPS)
    _same("bundles", sorted(raw["bundles"]), ["c4_quantile", "s4_tuned", "s5h"])
    _same("rules", sorted(raw["rules"]), sorted(st.ARMS))
    if type(raw["workers"]) is not int or not 1 <= raw["workers"] <= 9 or raw["draws"] != st.DRAWS:
        raise StageError("1 to 9 workers and the fixed number of draws")
    ref = ROOT / raw["reference"]["config"]
    _same("hash of the reference configuration", file_sha(ref), raw["reference"]["sha256"])
    cfg = load_config(str(ref))
    p = load_p4(cfg)
    rivals = rule_bots(p)
    man = {n: _bundle_manifest(n, b) for n, b in raw["bundles"].items()}
    man |= {n: {"kind": "rule", "name": n, "parent": raw["bundles"]["s4_tuned"], "rule": dataclasses.asdict(RuleSpec(**r))} for n, r in raw["rules"].items()}
    man |= {n: {"kind": "phase4_rule", "name": n} for n in st.CORE_RIVALS}
    man["touch_holder"] = {"kind": "touch_holder", "name": "touch_holder", **raw["transfer"]}
    bots = {}
    for n, m in man.items():
        bots[n] = build(m, cfg, rivals)
        m |= {"schema": MANIFEST, "spec_sha256": spec_digest(bots[n]), "eligibility": ELIGIBILITY.get(n, "opponent"), "deployable": False}
        m["sha256"] = digest(m)
    files = (path, ref, *(ROOT / b["path"] for b in raw["bundles"].values()), ROOT / "scripts" / "check3_sample.sh")
    return Setup(raw, cfg, man, bots, files)


def _bundle_manifest(name: str, b: dict) -> dict:
    return {"kind": "bundle", "name": name, "bundle": dict(b)}


def _load(b: dict, cfg: Config):
    _same("keys of a bundle entry", sorted(b), ["bundle_sha256", "file_sha256", "path"])
    path = ROOT / b["path"]
    _same(f"file hash of {b['path']}", file_sha(path), b["file_sha256"])
    x = load_bundle(path, cfg.instrument)
    _same(f"bundle hash of {b['path']}", x.sha256, b["bundle_sha256"])
    return x


def build(m: dict, cfg: Config, rivals: dict | None = None) -> BotSpec:
    n, kind = m["name"], m["kind"]
    if kind == "bundle":
        x = _load(m["bundle"], cfg)
        return BotSpec(n, x.agent, x.fill_model, rl=x.rl)
    if kind == "rule":
        x = _load(m["parent"], cfg)
        return BotSpec(n, x.agent, x.fill_model, factory=partial(Check3Policy, x.agent, x.fill_model, RuleSpec(**m["rule"])))
    if kind == "phase4_rule":
        return (rivals or rule_bots(load_p4(cfg)))[n]
    if kind == "touch_holder":
        return BotSpec(n, dataclasses.replace(cfg.agent, policy="s0"), factory=partial(TouchHolder, m["hold_s"], m["q_stop"]))
    raise StageError(f"unknown kind of policy {kind!r}")


def parse_manifest(data: bytes, cfg: Config) -> BotSpec:
    """Rebuilds the policy of a saved manifest, or says what is wrong with it."""
    try:
        m = json.loads(data)
        if not isinstance(m, dict):
            raise ValueError("not an object")
        body = {k: v for k, v in m.items() if k != "sha256"}
        _same("hash of the manifest", digest(body), m["sha256"])
        _same("schema of the manifest", m["schema"], MANIFEST)
        want = {"bundle": {"bundle"}, "rule": {"parent", "rule"}, "phase4_rule": set(), "touch_holder": {"hold_s", "q_stop"}}[m["kind"]]
        _same("keys of the manifest", sorted(m), sorted(want | {"kind", "name", "schema", "spec_sha256", "eligibility", "deployable", "sha256"}))
        _same("deployable", m["deployable"], False)
        b = build(m, cfg)
        _same("content of the policy", spec_digest(b), m["spec_sha256"])
        return b
    except (ValueError, KeyError, TypeError, OSError) as e:
        raise StageError(f"invalid policy manifest: {e!r}") from e
