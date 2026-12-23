"""The instrumentation tests need the documentation toolchain (requirements-pid.txt) and the
instr/ package. The Python service image used for the system tests has neither, so in that
image this folder is skipped instead of failing at import."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_missing = [m for m in ("yaml", "ezdxf", "instr") if importlib.util.find_spec(m) is None]
collect_ignore_glob = ["test_*.py"] if _missing else []
