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

from ..config import AgentCfg, build, is_number, to_jsonable
from ..domain import Instrument
from .fillmodel import FillModel

SCHEMA_VERSION = 1
POLICY_IDS = {"s0", "s1", "s2", "s2_fee", "s3", "s3_alpha", "s3_loss", "s3_guarded", "s4", "s4_joint"}
NEEDS_MODEL = {"s4", "s4_joint"}
CAPABILITY_KEYS = {"depth_levels", "public_trades", "private_fills", "snapshots"}
REQUIRED = ("schema_version", "policy_id", "policy_version", "instrument", "agent", "alpha", "training_split_hash",
            "validation", "capabilities_required", "hashes", "bundle_sha256")


SCHEMA_RL = 2
RL_POLICY_IDS = {"s5_hybrid": "hybrid", "s5_direct": "direct"}
RL_KEYS = {"schema_version", "policy_id", "policy_version", "instrument", "agent", "observation_schema", "action_schema",
           "selector", "children", "fill_model", "fill_model_sha256", "training_split_hash", "split", "training",
           "validation", "capabilities_required", "fallback", "hashes", "bundle_sha256"}
SELECTOR_KEYS = {"mode", "action", "params", "nets", "mean", "scale", "gate", "banned", "zeroed"}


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


def _contract(pid: str, agent: AgentCfg) -> None:
    """Engine settings the policy is defined for. Same rule when a bundle is built and when it is loaded."""
    from .catalog import Catalog
    try:
        if pid in RL_POLICY_IDS:
            Catalog.check(agent)
        elif pid in NEEDS_MODEL and agent.size != 1:
            raise ValueError(f"S4 scores one-lot quotes only, not size {agent.size}")
    except ValueError as e:
        raise BundleError(f"unsupported agent configuration: {e}") from e


def _capabilities(need, agent: AgentCfg, depth: int) -> None:
    """The declaration must be well formed and cover what the policy reads; a venue is compared with it later."""
    if not isinstance(need, dict) or set(need) != CAPABILITY_KEYS:
        raise BundleError("malformed capability declaration")
    if type(need["depth_levels"]) is not int or need["depth_levels"] < depth or need["public_trades"] is not True or need["private_fills"] is not True:
        raise BundleError("capability declaration does not cover what the policy reads")
    if need["snapshots"] is not agent.snapshots_available:
        raise BundleError("capability declaration and agent configuration disagree about snapshots")


@dataclass
class Bundle:
    policy_id: str
    agent: AgentCfg
    fill_model: FillModel | None
    raw: dict
    rl: object | None = None            # SelectorSpec for schema v2

    @property
    def sha256(self) -> str:
        return self.raw["bundle_sha256"]


def build_bundle(policy_id: str, agent: AgentCfg, inst: Instrument, fill_model: FillModel | None, alpha: dict,
                 split: dict, validation: dict, hashes: dict, policy_version: str = "2") -> dict:
    if policy_id not in POLICY_IDS:
        raise BundleError(f"unknown policy {policy_id}")
    if policy_id in NEEDS_MODEL and fill_model is None:
        raise BundleError(f"{policy_id} requires a fill model")
    _contract(policy_id, agent)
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


def build_rl_bundle(spec, agent: AgentCfg, inst: Instrument, split: dict, training: dict, validation: dict, hashes: dict,
                    policy_version: str = "3") -> dict:
    """Schema v2: a catalogue policy. Everything the decision needs is embedded; nothing is looked up at run time."""
    from .catalog import action_schema
    from .observation import observation_schema
    pid = next(k for k, v in RL_POLICY_IDS.items() if v == spec.kind)
    if agent.policy != pid:
        raise BundleError(f"agent policy {agent.policy} does not match {pid}")
    _contract(pid, agent)
    fm = json.loads(spec.fill_model.to_json())
    body = to_jsonable({
        "schema_version": SCHEMA_RL, "policy_id": pid, "policy_version": policy_version, "instrument": inst, "agent": agent,
        "observation_schema": observation_schema(spec.obs_version, spec.history), "action_schema": action_schema(spec.kind),
        "selector": {k: getattr(spec, k) for k in sorted(SELECTOR_KEYS)},
        "children": spec.children, "fill_model": fm, "fill_model_sha256": sha(fm),
        "training_split_hash": sha(to_jsonable(split)), "split": split, "training": training, "validation": validation,
        "capabilities_required": {"depth_levels": 3, "public_trades": True, "private_fills": True,
                                  "snapshots": bool(agent.snapshots_available)},
        "fallback": {"mode": "abort"}, "hashes": hashes})
    _finite(body)
    body["bundle_sha256"] = sha(body)
    return body


def _weight(v) -> float:
    if not is_number(v):
        raise ValueError(f"network weight {str(v)[:40]!r} is not a finite number")
    return float(v)


def _unique(pairs: list) -> dict:
    d = dict(pairs)
    if len(d) != len(pairs):
        raise BundleError("bundle holds one JSON key twice")
    return d


def _observation(schema) -> tuple[int, int]:
    """(version, history) of a schema this build can produce; anything else is refused."""
    from .observation import observation_schema
    try:
        v, h = schema["version"], schema.get("history", 1)
        if type(v) is int and type(h) is int and schema == observation_schema(v, h):
            return v, h
    except (TypeError, KeyError, ValueError, AttributeError):
        pass
    raise BundleError("observation schema differs from this build")


def _load_rl(raw: dict) -> Bundle:
    from .catalog import action_schema
    from .selector import SelectorSpec
    if set(raw) != RL_KEYS:
        raise BundleError(f"schema v2 keys differ: {sorted(set(raw) ^ RL_KEYS)}")
    pid = raw["policy_id"]
    if not isinstance(pid, str) or pid not in RL_POLICY_IDS:
        raise BundleError(f"unknown policy {pid}")
    kind = RL_POLICY_IDS[pid]
    version, history = _observation(raw["observation_schema"])
    if raw["action_schema"] != action_schema(kind):
        raise BundleError("action schema differs from this build")
    if raw["fallback"] != {"mode": "abort"}:
        raise BundleError("unsupported fallback mode")
    if not isinstance(raw["selector"], dict) or set(raw["selector"]) != SELECTOR_KEYS:
        raise BundleError("selector keys differ from the schema")
    if raw["fill_model"] is None or sha(raw["fill_model"]) != raw["fill_model_sha256"]:
        raise BundleError("fill model missing or hash mismatch")
    if sha(raw["split"]) != raw["training_split_hash"]:
        raise BundleError("training split hash mismatch")
    try:
        agent = build(AgentCfg, raw["agent"])
        if agent.policy != pid:
            raise ValueError("agent policy does not match the bundle policy")
        _contract(pid, agent)
        _capabilities(raw["capabilities_required"], agent, 3)
        children = {k: build(AgentCfg, v) for k, v in raw["children"].items()}
        fm = FillModel.from_json(json.dumps(raw["fill_model"]))
        if fm.meta.get("window_ms") != agent.decision_ms:
            raise ValueError("fill model horizon differs from the decision interval")
        if any(c.decision_ms != agent.decision_ms or c.Q != agent.Q for c in children.values()):
            raise ValueError("child configuration does not match the engine contract")
        s = raw["selector"]
        nets = tuple(tuple((tuple(tuple(map(_weight, r)) for r in W), tuple(map(_weight, b))) for W, b in net)
                     for net in s["nets"])
        if not isinstance(s["banned"], list) or not isinstance(s["zeroed"], list):
            raise ValueError("ablations must be lists")
        spec = SelectorSpec(kind, children, fm, s["mode"], s["action"], s["params"], nets, tuple(s["mean"]),
                            tuple(s["scale"]), s["gate"], tuple(s["banned"]), tuple(s["zeroed"]), raw["bundle_sha256"], version, history)
        from .catalog import Catalog
        Catalog(kind, children, fm)
    except BundleError:
        raise
    except (TypeError, ValueError, KeyError, AttributeError) as e:
        raise BundleError(f"invalid policy bundle: {e}") from e
    return Bundle(pid, agent, None, raw, spec)


def save_bundle(raw: dict, path: str | Path) -> None:
    Path(path).write_text(json.dumps(raw, indent=2, sort_keys=True))


def load_bundle(path: str | Path, expect_instrument: Instrument | None = None, capabilities=None) -> Bundle:
    p = Path(path)
    if not p.is_file():
        raise BundleError(f"bundle not found: {p}")
    try:
        raw = json.loads(p.read_text(encoding="utf-8"), object_pairs_hook=_unique)
    except BundleError:
        raise
    except OSError as e:
        raise BundleError(f"bundle cannot be read: {e}") from e
    except (ValueError, RecursionError) as e:                 # JSONDecodeError and UnicodeDecodeError are ValueErrors
        raise BundleError(f"bundle is not valid JSON: {e}") from e
    if not isinstance(raw, dict):
        raise BundleError("bundle must be a JSON object")
    rl = raw.get("schema_version") == SCHEMA_RL
    missing = [k for k in REQUIRED if k not in raw and not rl]
    if missing:
        raise BundleError(f"bundle missing keys: {missing}")
    if not rl and raw["schema_version"] != SCHEMA_VERSION:
        raise BundleError(f"unsupported bundle schema {raw['schema_version']}")
    _finite(raw)
    body = {k: v for k, v in raw.items() if k != "bundle_sha256"}
    if sha(body) != raw.get("bundle_sha256"):
        raise BundleError("bundle hash mismatch (file was modified)")
    try:
        build(Instrument, raw["instrument"])
    except (TypeError, ValueError, KeyError, OverflowError) as e:
        raise BundleError(f"invalid instrument: {e}") from e
    if rl:
        b = _load_rl(raw)
        _check_venue(raw, expect_instrument, capabilities)
        return b
    pid = raw["policy_id"]
    if not isinstance(pid, str) or pid not in POLICY_IDS:
        raise BundleError(f"unknown policy {pid}")
    try:
        agent = build(AgentCfg, {**raw["agent"], "policy": _policy_name(pid)})
    except (TypeError, ValueError) as e:
        raise BundleError(f"invalid agent configuration: {e}") from e
    _contract(pid, agent)
    _capabilities(raw["capabilities_required"], agent, 1)
    if "split" not in raw or sha(raw["split"]) != raw["training_split_hash"]:
        raise BundleError("training split hash mismatch")
    fm = None
    if raw.get("fill_model") is not None:
        if sha(raw["fill_model"]) != raw.get("fill_model_sha256"):
            raise BundleError("fill model hash mismatch")
        try:
            fm = FillModel.from_json(json.dumps(raw["fill_model"]))
        except ValueError as e:
            raise BundleError(str(e)) from e
        win = fm.meta.get("window_ms")
        if win != agent.decision_ms:
            raise BundleError(f"fill model horizon {win} ms differs from decision interval {agent.decision_ms} ms")
    if pid in NEEDS_MODEL and fm is None:
        raise BundleError(f"{pid} bundle has no fill model")
    _check_venue(raw, expect_instrument, capabilities)
    return Bundle(pid, agent, fm, raw)


def _check_venue(raw: dict, expect_instrument, capabilities) -> None:
    if expect_instrument is not None and raw["instrument"] != to_jsonable(expect_instrument):
        raise BundleError("bundle instrument does not match the venue instrument")
    if capabilities is not None:
        need = raw["capabilities_required"]
        have = capabilities.predictors_available()
        if need["public_trades"] and not capabilities.public_trades:
            raise BundleError("bundle requires public trades the venue does not provide")
        if need["private_fills"] and not capabilities.private_fills:
            raise BundleError("bundle requires private fills the venue does not provide")
        if need["depth_levels"] > capabilities.depth_levels or not have["wmid"]:
            raise BundleError("bundle requires book depth the venue does not provide")
        if need["snapshots"] and not capabilities.snapshots:
            raise BundleError("bundle requires account snapshots the venue does not provide")


def _policy_name(pid: str) -> str:
    return pid
