"""Generate the control panel drawing set and its lists.

    python -m cad.panel.build      # writes cad/panel/out/

Outputs: one DXF per sheet (sheets/NN_name.dxf), the whole set as one PDF
(panel_drawings.pdf), and CSV lists generated from the drawings:
terminal_plan.csv, wire_list.csv, cable_list.csv, bom.csv, io_assignment.csv.
Then it runs the consistency checker (cad/panel/check.py).
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

from cad import drafting as D
from cad.panel import check, data as P, sheets

OUT = Path(__file__).resolve().parent / "out"


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def build(out: Path = OUT, pdf: bool = True) -> sheets.Ctx:
    # pass 1 collects positions, pass 2 prints the cross-references
    ctx1, _ = sheets.draw_all()
    ctx, docs = sheets.draw_all(prev=ctx1.xref)
    if ctx.xref != ctx1.xref:
        raise RuntimeError("cross-references did not settle after two passes")
    (out / "sheets").mkdir(parents=True, exist_ok=True)
    for f in (out / "sheets").glob("*.dxf"):
        f.unlink()
    pages = PdfPages(out / "panel_drawings.pdf", metadata={"CreationDate": None, "Title": "P9 control panel"}) \
        if pdf else None
    try:
        for i, (name, doc) in enumerate(docs, start=1):
            doc.saveas(out / "sheets" / f"{i:02d}_{name}.dxf")
            if pages is not None:
                fig = D.figure(doc)
                pages.savefig(fig)
                plt.close(fig)
    finally:
        if pages is not None:
            pages.close()

    order = {f"X{i}": i for i in range(1, 10)}
    terms = sorted(ctx.terminals, key=lambda t: (order[t["strip"]], int(t["no"]), t["level"]))
    write_csv(out / "terminal_plan.csv", ["strip", "terminal", "level", "inside", "wire", "outside", "cable", "tag", "sheet"],
              [[t["strip"], t["no"], t["level"], t["inside"], t["wire"], t["outside"], t["cable"], t["tag"], t["sheet"]]
               for t in terms])
    write_csv(out / "wire_list.csv", ["wire", "from", "to", "colour", "size", "sheet"],
              [[w["wire"], w["frm"], w["to"], w["colour"], w["size"], w["sheet"]] for w in ctx.wires])
    write_csv(out / "cable_list.csv", ["cable", "from", "to", "description", "cores"],
              [[c.tag, c.frm, c.to, c.desc, c.cores] for c in P.CABLES])
    write_csv(out / "bom.csv", ["pos", "tag", "qty", "category", "description", "location", "manufacturer_pn"],
              [[i + 1, b.tag, b.qty, b.category, b.desc, b.location, "not selected"] for i, b in enumerate(P.BOM)])
    write_csv(out / "io_assignment.csv",
              ["plc_var", "address", "card", "channel", "device", "device_terms", "location", "terminal", "cable", "sheet"],
              [[p.plc_var, p.address, p.card or "-", "-" if p.channel is None else p.channel, p.device, p.device_terms,
                p.location, p.terminal or "-", p.cable or "-", sheets.IO_SHEETS[p.card or "-A1"]] for p in P.IO])
    return ctx


def main() -> int:
    build()
    rep = check.run()
    print(check.format_report(rep))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
