"""Command line of the CHECK 3 study (check3.md section 6).

    python -m aegismm.evaluation.check3 STAGE --config configs/research-check3.toml --out runs/check3/v1

`report` and `reproduce` work from stored files and never import the simulator. `sample` plays a research policy on one debug seed.
Exit status: 0 done, 2 refused or damaged evidence, 3 finished with a closed gate."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .check3_rows import EvidenceError
from .check3_stats import Incomplete

PLAY = ("preflight", "smoke", "develop", "pilot", "freeze", "validate", "final")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="check3", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=(*PLAY, "report", "reproduce", "sample"))
    ap.add_argument("--config", default="configs/research-check3.toml", type=Path)
    ap.add_argument("--out", default="runs/check3/v1", type=Path)
    ap.add_argument("--policy", default="retain_v1")
    a = ap.parse_args(argv)
    try:
        if a.stage in ("report", "reproduce"):
            from . import check3_report
            return getattr(check3_report, a.stage)(a.out)
        from . import check3_stages as s
        if a.stage == "sample":
            setup = s.load_setup(a.config)
            d = s.sample(setup, a.policy, setup.raw["seeds"]["debug"][0])
            print(json.dumps(d))
            return 0 if d["replay"] and d["safe"] else 3
        d = s.run(a.stage, a.config, a.out)
        closed = d.get("pass") is False
        print(f"{a.stage}: {'closed' if closed else 'done'}")
        return 3 if closed else 0
    except (EvidenceError, Incomplete, RuntimeError, ValueError, OSError) as e:
        print(f"{a.stage} refused: {type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
