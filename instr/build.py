"""Build every instrumentation document from instr/plant.yaml and the PLC program.

    python -m instr.build            # drawings, lists, narrative, then the consistency check

Outputs (docs/pid/):
    drawings/CW-PID-00x.{dxf,pdf,svg}   P&IDs
    loops/CW-LD-xxx.{dxf,pdf}           loop sheets
    lists/*.csv, *.md                    instrument index, I/O list, alarms, C&E, lines, cables
    CONTROL_NARRATIVE.md
    qa/consistency_report.{md,json}
"""

from __future__ import annotations

import sys

from . import cad, lists, loops, narrative, pid, qa
from .model import OUT, ROOT, load
from .stsrc import load as load_st


def main(argv=None) -> int:
    argv = argv or []
    sys.path.insert(0, str(ROOT))
    from cell import tags  # noqa: E402

    d = load()
    st = load_st(ROOT / "plc" / "st")
    ctx = {"st": st, "tags": tags}

    for no, fn in pid.SHEETS.items():
        doc = fn(d, ctx)
        cad.save(doc, OUT / "drawings" / f"{no}.dxf")
        cad.render(doc, cad.SHEET_D, pdf_path=OUT / "drawings" / f"{no}.pdf",
                   svg_path=OUT / "drawings" / f"{no}.svg")
        print("P&ID", no)
    for no, doc in loops.build(d, ctx).items():
        cad.save(doc, OUT / "loops" / f"{no}.dxf")
        cad.render(doc, cad.SHEET_B, pdf_path=OUT / "loops" / f"{no}.pdf")
        print("loop sheet", no)
    if "--preview" in argv:
        doc = loops.build(d, ctx)["CW-LD-101"]
        cad.render(doc, cad.SHEET_B, png_path=OUT / "img" / "CW-LD-101.png", png_width_px=1800)

    (OUT / "lists").mkdir(parents=True, exist_ok=True)
    for name, text in lists.render_all(d, st, tags).items():
        (OUT / "lists" / name).write_text(text, encoding="utf-8")
    (OUT / "CONTROL_NARRATIVE.md").write_text(narrative.render(d, st, tags), encoding="utf-8")
    print("lists and narrative written")
    return qa.main([])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
