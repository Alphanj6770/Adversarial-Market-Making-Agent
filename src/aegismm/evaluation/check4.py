"""Command line of the CHECK 4 study (docs/CHECK4_PROTOCOL.md).

    python -m aegismm.evaluation.check4 STAGE [--config configs/research-check4.toml] [--out runs/check4/v1]

Stages: preflight, smoke, freeze, develop, confirm, diagnose. `report` and `reproduce` work from stored files and never import the simulator.
`sample --policy M` plays one policy on a debug seed and replays it. Exit status: 0 done, 2 refused or damaged evidence, 3 finished with a closed gate."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .check3_rows import EvidenceError
from .check3_stats import Incomplete

PLAY = ("preflight", "smoke", "freeze", "develop", "confirm", "diagnose")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="check4", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=(*PLAY, "report", "reproduce", "sample"))
    ap.add_argument("--config", default="configs/research-check4.toml", type=Path)
    ap.add_argument("--out", default="runs/check4/v1", type=Path)
    ap.add_argument("--policy", default="H", choices=("H", "C", "A", "B", "M", "MP"))
    a = ap.parse_args(argv)
    try:
        if a.stage in ("report", "reproduce"):
            from . import check4_report
            return getattr(check4_report, a.stage)(a.out)
        from . import check4_stages as s
        if a.stage == "sample":
            setup = s.load_setup(a.config)
            d = s.sample(setup, a.policy, setup.raw["seeds"]["debug"][0])
            print(json.dumps(d))
            return 0 if d["pass"] else 3
        d = s.run(a.stage, a.config, a.out)
        closed = d.get("pass") is False
        print(f"{a.stage}: {'closed' if closed else 'done'}. {d.get('reason', '')}".rstrip())
        return 3 if closed else 0
    except (EvidenceError, Incomplete, RuntimeError, ValueError, OSError) as e:
        print(f"{a.stage} refused: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
