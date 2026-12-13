import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ["AEGISMM_STATE"] = tempfile.mkdtemp(prefix="aegismm-test-state-")        # tests never touch the real seed registry
