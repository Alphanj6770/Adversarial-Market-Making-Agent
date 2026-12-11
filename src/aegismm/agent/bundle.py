"""Versioned StrategyBundle: everything a policy needs, validated, hashed, loadable offline.

A bundle is a JSON file with a schema version, the policy id, the instrument it was trained for, the
full agent configuration, alpha coefficients, an embedded fill model (S4 variants), the training
split hash, the validation criteria that selected it and the capabilities it requires. Loading
validates schema, finiteness, hashes and compatibility and FAILS CLOSED (BundleError); there is no
silent fallback. An S4 bundle without a usable fill model is an error, never an S3 relabelled as S4.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path

from ..config import AgentCfg, build, to_jsonable
from ..domain import Instrument
from .fillmodel import FillModel

SCHEMA_VERSION = 1
POLICY_IDS = {"s0", "s1", "s2", "s2_fee", "s3", "s3_alpha", "s3_loss", "s3_guarded", "s4", "s4_joint"}
NEEDS_MODEL = {"s4", "s4_joint"}
REQUIRED = ("schema_version", "policy_id", "policy_version", "instrument", "agent", "alpha", "training_split_hash",
            "validation", "capabilities_required", "hashes", "bundle_sha256")


class BundleError(ValueError):
    pass


def _canon(d: dict) -> str:
    return json.dumps(d, sort_keys=True, separators=(",", ":"))


def sha(d: dict) -> str:
    return hashlib.sha256(_canon(d).encode()).hexdigest()


def _finite(x, path: str = "") -> None:
    if isinstance(x, float):
        if not math.isfinite(x):
            raise BundleError(f"non-finite number at {path}")
    elif isinstance(x, dict):
        for k, v in x.items():
            _finite(v, f"{path}.{k}")
    elif isinstance(x, (list, tuple)):
        for i, v in enumerate(x):
            _finite(v, f"{path}[{i}]")


@dataclass
class Bundle:
    policy_id: str
    agent: AgentCfg
    fill_model: FillModel | None
    raw: dict

    @property
    def sha256(self) -> str:
        return self.raw["bundle_sha256"]


def build_bundle(policy_id: str, agent: AgentCfg, inst: Instrument, fill_model: FillModel | None, alpha: dict,
                 split: dict, validation: dict, hashes: dict, policy_version: str = "2") -> dict:
    if policy_id not in POLICY_IDS:
        raise BundleError(f"unknown policy {policy_id}")
    if policy_id in NEEDS_MODEL and fill_model is None:
        raise BundleError(f"{policy_id} requires a fill model")
    fm_json = json.loads(fill_model.to_json()) if fill_model is not None else None
    body = {
        "schema_version": SCHEMA_VERSION, "policy_id": policy_id, "policy_version": policy_version,
        "instrument": to_jsonable(inst), "agent": to_jsonable(agent), "alpha": alpha,
        "fill_model": fm_json, "fill_model_sha256": sha(fm_json) if fm_json else None,
        "training_split_hash": sha(split), "split": split, "validation": validation,
        "capabilities_required": {"depth_levels": 1, "public_trades": True, "private_fills": True,
                                  "snapshots": bool(agent.snapshots_available)},
        "hashes": hashes,
    }
    body["bundle_sha256"] = sha(body)
    _finite(body)
    return body


def save_bundle(raw: dict, path: str | Path) -> None:
    Path(path).write_text(json.dumps(raw, indent=2, sort_keys=True))


def load_bundle(path: str | Path, expect_instrument: Instrument | None = None, capabilities=None) -> Bundle:
    p = Path(path)
    if not p.is_file():
        raise BundleError(f"bundle not found: {p}")
    try:
        raw = json.loads(p.read_text())
    except json.JSONDecodeError as e:
        raise BundleError(f"bundle is not valid JSON: {e}") from e
    if not isinstance(raw, dict):
        raise BundleError("bundle must be a JSON object")
    missing = [k for k in REQUIRED if k not in raw]
    if missing:
        raise BundleError(f"bundle missing keys: {missing}")
    if raw["schema_version"] != SCHEMA_VERSION:
        raise BundleError(f"unsupported bundle schema {raw['schema_version']}")
    _finite(raw)
    body = {k: v for k, v in raw.items() if k != "bundle_sha256"}
    if sha(body) != raw["bundle_sha256"]:
        raise BundleError("bundle hash mismatch (file was modified)")
    pid = raw["policy_id"]
    if pid not in POLICY_IDS:
        raise BundleError(f"unknown policy {pid}")
    try:
        agent = build(AgentCfg, {**raw["agent"], "policy": _policy_name(pid)})
    except (TypeError, ValueError) as e:
        raise BundleError(f"invalid agent configuration: {e}") from e
    fm = None
    if raw.get("fill_model") is not None:
        if sha(raw["fill_model"]) != raw.get("fill_model_sha256"):
            raise BundleError("fill model hash mismatch")
        fm = FillModel.from_json(json.dumps(raw["fill_model"]))
        win = fm.meta.get("window_ms")
        if win is not None and win != agent.decision_ms:
            raise BundleError(f"fill model horizon {win} ms differs from decision interval {agent.decision_ms} ms")
    if pid in NEEDS_MODEL and fm is None:
        raise BundleError(f"{pid} bundle has no fill model")
    if expect_instrument is not None and raw["instrument"] != to_jsonable(expect_instrument):
        raise BundleError("bundle instrument does not match the venue instrument")
    if capabilities is not None:
        need = raw["capabilities_required"]
        have = capabilities.predictors_available()
        if need.get("public_trades") and not capabilities.public_trades:
            raise BundleError("bundle requires public trades the venue does not provide")
        if need.get("private_fills") and not capabilities.private_fills:
            raise BundleError("bundle requires private fills the venue does not provide")
        if need.get("depth_levels", 0) > capabilities.depth_levels or not have["wmid"]:
            raise BundleError("bundle requires book depth the venue does not provide")
    return Bundle(pid, agent, fm, raw)


def _policy_name(pid: str) -> str:
    return pid
