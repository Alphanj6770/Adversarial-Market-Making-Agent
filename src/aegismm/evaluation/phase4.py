"""Phase 4 pipeline. Each stage reads only what earlier stages froze and refuses to overwrite its own output."""
from __future__ import annotations

import sys
from pathlib import Path

from ..config import Config
from .p4_config import P4, StageError, load, write


def stage_prepare(p: P4, out: Path, ctx: dict) -> None:
    """Manifest first, then the shared feature normalizer (training seeds only)."""
    from ..rl.p4_train import stage_normalizer
    write(out / "manifest.json", {**ctx["manifest"], "declared_before_training": True})
    stage_normalizer(p, out)


def stage_train(p: P4, out: Path, ctx: dict) -> None:
    from ..rl.p4_train import ARMS, stage_train as run
    run(p, out, ctx["code"], tuple(ctx["arms"] or ARMS))


STAGES = {"prepare": stage_prepare, "train": stage_train}


def run_stage(cfg: Config, stage: str, out: Path, code: str, git: dict, manifest: dict, arms=None) -> int:
    try:
        STAGES[stage](load(cfg), out, {"code": code, "git": git, "manifest": manifest, "arms": arms})
    except StageError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    return 0
