"""docs/io_map.md must be regenerated whenever the I/O or tag map changes."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_io_map_doc_is_current():
    spec = importlib.util.spec_from_file_location("gen_io_doc", ROOT / "tools" / "gen_io_doc.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert (ROOT / "docs" / "io_map.md").read_text() == mod.render(), "run: python tools/gen_io_doc.py"
