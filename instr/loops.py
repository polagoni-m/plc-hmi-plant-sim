"""Loop sheets CW-LD-<loop>: device -> junction box -> marshalling -> RIO card -> PLC tag.

Every wired point of the loop gets a drawn row with terminal and cable numbers and a
row in the connection table at the bottom. The table cells sit on their own layers
(LS_TAG, LS_ADDR, ...) so the consistency check can read the sheet back.
"""

from __future__ import annotations

import textwrap

from . import cad, symbols as sy
from .cad import MID, ML, MR, SHEET_B
from .model import loop_sheet_no, loops as group_loops

COLS = [(10, 95, "PLANT AREA"), (95, 175, "JUNCTION BOX / PANEL"), (175, 255, "MARSHALLING"),
        (255, 335, "REMOTE I/O RIO-901"), (335, 424, "PLC-901 / HMI-901")]
TABLE_HDR = ["TAG", "DEVICE TERM", "BRANCH CABLE", "JB TERM", "MULTICORE / PAIR", "MARSH TERM",
             "RIO SLOT / CH / TERM", "SIGNAL", "PLC TAG", "ADDRESS"]
TABLE_W = [24, 38, 26, 36, 36, 28, 44, 34, 40, 24]
TABLE_LAYERS = ["LS_TAG", "LS_DEV", "LS_CABLE", "LS_JB", "LS_MC", "LS_MARSH", "LS_CARD", "LS_SIGNAL",
                "LS_ST", "LS_ADDR"]


def table_row(w, ins):
    return [
        w.tag,
        f"{w.device} {w.device_terms[0]}/{w.device_terms[1]}",
        w.branch_cable,
        f"{w.jb_strip}:{w.jb_terms[0]}/{w.jb_terms[1]}",
        f"{w.multicore} PR{w.pair}",
        f"{w.marsh_strip.split(':')[1]}:{w.marsh_terms[0]}/{w.marsh_terms[1]}",
        f"S{w.slot} {w.io_type} CH{w.ch} T{w.card_terms[0]}/{w.card_terms[1]}",
        w.signal,
        w.st,
        w.address,
    ]


def _terms(msp, x, yc, a, b, w=10.0):
    for y, t in ((yc + 3, a), (yc - 3, b)):
        cad.rect(msp, x, y - 2, w, 4, "TEXT")
        cad.text(msp, t, x + w / 2, y, 1.7, "TEXT", MID)


def _wires(msp, x0, x1, yc):
    for y in (yc + 3, yc - 3):
        cad.line(msp, (x0, y), (x1, y), "SIG_ELEC")


def _row(msp, d, ctx, w, ins, yc):
    io = ins["io"]
    # plant column: the instrument, or the device it lives in
    if ins["loc"] == "plc":
        sy.box(msp, 40, yc, 26, 12, w.device, 2.4)
    else:
        sy.bubble(msp, ins["tag"], 40, yc, ins["loc"])
        if w.device != ins["tag"]:
            cad.text(msp, f"IN {w.device}", 40, yc - 9, 1.9, "TEXT", MID)
    cad.text(msp, ins["service"][:44], 52, yc + 11, 1.8, "TEXT", ML)
    _terms(msp, 56, yc, *w.device_terms, w=8)
    _wires(msp, 64, 120, yc)
    cad.text(msp, w.branch_cable, 92, yc + 5.5, 1.9, "TEXT", MID)
    cad.text(msp, w.branch_cores, 92, yc - 7.5, 1.6, "TEXT", MID)
    # JB
    _terms(msp, 120, yc, *w.jb_terms)
    cad.text(msp, w.jb_strip, 125, yc + 8, 1.9, "TEXT", MID)
    _wires(msp, 130, 200, yc)
    cad.text(msp, f"{w.multicore} PR{w.pair}", 165, yc + 5.5, 1.9, "TEXT", MID)
    if w.io_type in ("AI", "AO"):
        cad.text(msp, "SHIELD EARTHED AT MC-901 ONLY", 165, yc - 7.5, 1.6, "TEXT", MID)
    # marshalling
    _terms(msp, 200, yc, *w.marsh_terms)
    cad.text(msp, w.marsh_strip, 205, yc + 8, 1.9, "TEXT", MID)
    _wires(msp, 210, 280, yc)
    if w.io_type == "DI":
        cad.text(msp, "+24V DI FUSED AT MC-901", 245, yc - 7.5, 1.6, "TEXT", MID)
    elif w.io_type == "AI":
        cad.text(msp, "LOOP POWERED FROM CARD", 245, yc - 7.5, 1.6, "TEXT", MID)
    # card
    _terms(msp, 280, yc, *w.card_terms, w=12)
    cad.text(msp, f"SLOT {w.slot} {w.io_type} CH{w.ch}", 286, yc + 8, 1.9, "TEXT", MID)
    cad.text(msp, w.card, 286, yc - 9, 1.6, "TEXT", MID)
    # PLC
    # signal direction: inputs towards the PLC, outputs (AO / DO) towards the plant
    if io["type"] in ("AI", "DI"):
        sy.signal(msp, [(292, yc), (338, yc)], "data", arrow_end=True)
    else:
        sy.signal(msp, [(338, yc), (292, yc)], "data", arrow_end=True)
        sy.arrow(msp, (70, yc + 3), (64, yc + 3), "SIG_ELEC", 2.2)
    cad.text(msp, w.st, 341, yc + 3, 2.2, "TEXT", ML)
    cad.text(msp, w.address, 341, yc - 3, 2.2, "TEXT", ML)
    if ins["loc"] == "plc":
        sy.bubble(msp, ins["tag"], 395, yc, "plc")
    if io.get("scale_fb"):
        st = ctx["st"]
        call = st.calls[io["scale_fb"]].args
        cad.text(msp, f"{io['scale_fb']}: FB_ScaleAI {call['EuMin']}-{call['EuMax']} {ins['units']}",
                 341, yc - 9, 1.8, "TEXT", ML)
    hmi = [h for h in ins.get("hmi", [])]
    if hmi:
        cad.text(msp, "HMI: " + ", ".join(hmi)[:48], 341, yc - 13, 1.7, "TEXT", ML)
    if ins.get("states"):
        for k, part in enumerate(textwrap.wrap(ins["states"], 62)[:2]):
            cad.text(msp, part, 52, yc - 13 - 2.6 * k, 1.7, "TEXT", ML)
    if ins.get("fail"):
        cad.text(msp, f"FAIL {ins['fail']}", 40, yc - 9, 1.9, "TEXT", MID)


def sheet(d, ctx, ls, idx, total):
    loop = ls["loop"]
    members = group_loops(d)[loop]
    wired = [i for i in members if i.get("io")]
    extras_local = [i for i in members if not i.get("io") and i["loc"] != "plc"]
    extras_plc = [i for i in members if not i.get("io") and i["loc"] == "plc"]

    doc = cad.new_doc()
    sy.make_blocks(doc)
    msp = doc.modelspace()
    no = loop_sheet_no(loop)
    cad.border(msp, {"dwg_no": no, "title": f"LOOP {loop}: {ls['title']}", "title2": "LOOP DIAGRAM",
                     "sheet_of": f"{idx + 1} OF {total}"}, d["project"], SHEET_B)
    top = 268.0
    for x0, x1, t in COLS:
        cad.rect(msp, x0, 252, x1 - x0, top - 252, "TEXT")
        cad.text(msp, t, (x0 + x1) / 2, 260, 2.6, "TEXT", MID)
        cad.line(msp, (x0, 128), (x0, 252), "TEXT")
    cad.line(msp, (424, 128), (424, 252), "TEXT")
    cad.line(msp, (10, 128), (424, 128), "TEXT")

    n = len(wired)
    step = min(38.0, 118.0 / max(n, 1))
    ys = [240 - 16 - i * step for i in range(n)]
    if n == 1:
        ys = [195.0]
    for w_ins, yc in zip(wired, ys):
        w = d["wiring_by_tag"][w_ins["tag"]]
        _row(msp, d, ctx, w, w_ins, yc)
    # instruments of the loop without wiring of their own
    for k, ins in enumerate(extras_local):
        x, y = 18, ys[0] - 16 * k
        sy.bubble(msp, ins["tag"], x, y, ins["loc"])
        kind = "hard" if ins["tag"] == "HS-501" else "conn"
        sy.signal(msp, [(x + 6, y), (34, ys[0])], kind)
    for k, ins in enumerate(extras_plc):
        x, y = 395 + (14 if k % 2 else 0), 240 - k * 15
        sy.bubble(msp, ins["tag"], x, y, "plc")

    rows = [table_row(d["wiring_by_tag"][i["tag"]], i) for i in wired]
    cad.text(msp, "CONNECTION TABLE", 10, 124, 2.6, "TEXT", ML)
    ybot = cad.table(msp, 10, 121, TABLE_HDR, rows, TABLE_W, h=1.9, rh=4.6, col_layers=TABLE_LAYERS)

    sig = sorted({w.signal for w in (d["wiring_by_tag"][i["tag"]] for i in wired)})
    notes = [
        "NOTES",
        f"- Members of loop {loop}: " + ", ".join(i["tag"] for i in members) + ".",
        "- Signal: " + "; ".join(sig) + ". Card channel = remote I/O Modbus table address.",
    ]
    kinds = {i["io"]["type"] for i in wired}
    if kinds & {"AI", "AO"}:
        notes.append("- Analogue pairs: individually shielded, shield earthed at MC-901 only.")
    if "AI" in kinds:
        notes.append("- 2-wire transmitters are loop powered from the AI card.")
    if "DI" in kinds:
        notes.append("- Discrete inputs: sensor supply +24V DI from the MC-901 fuses, signal back to the card.")
    if "DO" in kinds:
        notes.append("- Discrete outputs: card switches 24 VDC, return to 0V DO.")
    notes.append("- P&ID: " + ", ".join(sorted({i["sheet"] for i in members}))
                 + ". I/O list: docs/pid/lists/io_list.csv.")
    cad.notes(msp, notes, 10, ybot - 5, h=2.1, step=1.65)
    return doc


def build(d, ctx):
    out = {}
    total = len(d["loop_sheets"])
    for idx, ls in enumerate(d["loop_sheets"]):
        out[loop_sheet_no(ls["loop"])] = sheet(d, ctx, ls, idx, total)
    return out
