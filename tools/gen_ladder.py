"""Write the ladder program plc/ld/takeaway.py as PLCopen XML (plc/ld/plc.xml).

    python tools/gen_ladder.py            # rewrite plc/ld/plc.xml
    python tools/gen_ladder.py --check    # exit 1 if the file is stale

The output is deterministic (fixed timestamp), so tests/unit/test_ladder.py
can check that the committed XML matches the rung list.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from ladder import project_xml  # noqa: E402

SRC = ROOT / "plc" / "ld" / "takeaway.py"
OUT = ROOT / "plc" / "ld" / "plc.xml"  # xml2st expects this name
TIMESTAMP = "2026-12-17T00:00:00"


def load():
    spec = importlib.util.spec_from_file_location("takeaway_ld", SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def render() -> str:
    m = load()
    return project_xml(m.POU, m.VARS, m.RUNGS, m.GLOBALS, m.TASK, m.INSTANCE, m.DESCRIPTION, TIMESTAMP)


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        if OUT.read_text() != text:
            print(f"{OUT} is stale: run python tools/gen_ladder.py")
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
