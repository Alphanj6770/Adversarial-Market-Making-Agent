"""A pinned file that describes M or MP: the rule, the two child bundles by hash, the instrument and the shared engine settings.

It is not a StrategyBundle: `bundle.load_bundle` refuses it and this loader refuses everything else. Any difference from what was pinned
raises BundleError before a policy exists. There is no fallback to one of the children."""
from __future__ import annotations

import dataclasses
import hashlib
import json
from dataclasses import dataclass
from functools import partial
from pathlib import Path, PurePosixPath

from ..config import AgentCfg, build, to_jsonable
from ..domain import Instrument
from .bundle import Bundle, BundleError, _unique, load_bundle, sha
from .handoff import C, H, HandoffPolicy, HandoffRule

SCHEMA = "aegismm.composite/1"
KEYS = {"schema", "policy_id", "rule", "children", "instrument", "agent", "eligibility", "sha256"}
RULES = {"handoff_m": HandoffRule(False), "handoff_mp": HandoffRule(True)}              # the only two policies there are
ELIGIBILITY = "unconfirmed: both children use fitted fill counts"


@dataclass(frozen=True)
class Composite:
    policy_id: str
    rule: HandoffRule
    agent: AgentCfg
    children: dict                  # {"H": Bundle, "C": Bundle}
    raw: dict

    @property
    def sha256(self) -> str:
        return self.raw["sha256"]

    def factory(self):
        """Picklable constructor of a fresh policy: one per session."""
        return partial(HandoffPolicy, self.rule, self.children[H].rl, self.children[C].rl)


def build_composite(policy_id: str, root: Path, paths: dict[str, str]) -> dict:
    kids = {n: load_bundle(root / paths[n]) for n in (H, C)}
    body = {"schema": SCHEMA, "policy_id": policy_id, "rule": dataclasses.asdict(RULES[policy_id]),
            "children": {n: {"path": paths[n], "bundle_sha256": b.sha256, "file_sha256": file_sha(root / paths[n])} for n, b in kids.items()},
            "instrument": kids[H].raw["instrument"], "agent": to_jsonable(kids[H].agent), "eligibility": ELIGIBILITY}
    return {**body, "sha256": sha(body)}


def file_sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_composite(path: str | Path, root: str | Path, instrument: Instrument | None = None, capabilities=None, expect: str | None = None) -> Composite:
    """`expect`: the pinned hash. Child paths are relative to `root`."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique)
    except BundleError:
        raise
    except (OSError, ValueError, RecursionError) as e:
        raise BundleError(f"composite cannot be read: {e}") from e
    if not isinstance(raw, dict) or set(raw) != KEYS:
        raise BundleError("composite keys differ from the schema")
    if raw["schema"] != SCHEMA:
        raise BundleError(f"unsupported composite schema {raw['schema']!r}")
    if sha({k: v for k, v in raw.items() if k != "sha256"}) != raw["sha256"]:
        raise BundleError("composite hash mismatch (file was modified)")
    if expect is not None and raw["sha256"] != expect:
        raise BundleError(f"composite is {raw['sha256'][:12]}, not the pinned {expect[:12]}")
    pid, kids = raw["policy_id"], raw["children"]
    if not isinstance(pid, str) or pid not in RULES or raw["rule"] != dataclasses.asdict(RULES[pid]):
        raise BundleError("unknown policy or a rule that is not its own")
    if raw["eligibility"] != ELIGIBILITY:
        raise BundleError("the eligibility statement was changed")
    if not isinstance(kids, dict) or set(kids) != {H, C}:
        raise BundleError("a composite has exactly the children H and C")
    out: dict[str, Bundle] = {}
    for n, d in kids.items():
        if not isinstance(d, dict) or set(d) != {"path", "bundle_sha256", "file_sha256"} or not all(isinstance(x, str) for x in d.values()):
            raise BundleError(f"malformed child {n}")
        p = PurePosixPath(d["path"])
        if p.is_absolute() or ".." in p.parts:
            raise BundleError(f"child {n} must lie inside the repository")
        f = Path(root) / p
        if not f.is_file():
            raise BundleError(f"child {n} not found: {f}")
        if file_sha(f) != d["file_sha256"]:
            raise BundleError(f"child {n} is not the pinned file")
        b = out[n] = load_bundle(f, instrument, capabilities)
        if b.sha256 != d["bundle_sha256"]:
            raise BundleError(f"child {n} is not the pinned bundle")
        if b.rl is None or b.raw["instrument"] != raw["instrument"] or to_jsonable(b.agent) != raw["agent"]:
            raise BundleError(f"child {n} does not share the instrument and the engine settings")
    try:
        agent = build(AgentCfg, raw["agent"])
        x = Composite(pid, RULES[pid], agent, out, raw)
        x.factory()().check(agent)                                       # builds both children once: schemas, shapes, menus
    except (TypeError, ValueError, KeyError) as e:
        raise BundleError(f"invalid composite: {e}") from e
    if out[H].sha256 == out[C].sha256:
        raise BundleError("both children are the same policy")
    return x
