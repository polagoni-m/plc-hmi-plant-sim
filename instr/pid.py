"""P&ID sheets CW-PID-000 .. 003 for the checkweigher / reject conveyor cell.

Sheet geometry is placed here; tags, services, locations, line numbers and the values
written beside the bubbles come from instr/plant.yaml and the PLC program.
"""

from __future__ import annotations

import math
import textwrap

from . import cad, symbols as sy
from .cad import MID, ML, MR, SHEET_D

NOTE_X = 612.0
NOTE_W = 118  # characters per note line


def _wrap(lines, width=NOTE_W):
    out = []
    for ln in lines:
        if not ln:
            out.append("")
            continue
        sub = textwrap.wrap(ln, width, subsequent_indent="    ")
        out.extend(sub)
    return out


def _bub(msp, d, tag, x, y):
    ins = d["by_tag"][tag]
    sy.bubble(msp, tag, x, y, ins["loc"])


def _side(msp, s, x, y, h=2.3, align=ML):
    cad.text(msp, s, x, y, h, "TEXT", align)


def _frame(d, no, idx):
    doc = cad.new_doc()
    sy.make_blocks(doc)
    msp = doc.modelspace()
    sheet = next(s for s in d["sheets"] if s["dwg"] == no)
    cad.border(msp, {"dwg_no": no, "title": sheet["title"], "title2": "PIPING AND INSTRUMENTATION DIAGRAM",
                     "sheet_of": f"{idx + 1} OF {len(d['sheets'])}"}, d["project"], SHEET_D)
    return doc, msp


def _eq(d, tag):
    return next(e for e in d["equipment"] if e["tag"] == tag)


# ------------------------------------------------------------------ sheet 000

LETTERS = [
    ("A", "-", "Alarm"),
    ("C", "-", "Control"),
    ("E", "-", "Primary element (sensor)"),
    ("H", "Hand (manual)", "High"),
    ("I", "Current (electrical)", "Indicate"),
    ("L", "-", "Low / light (lamp)"),
    ("P", "Pressure", "-"),
    ("Q", "-", "Integrate, totalize (count)"),
    ("S", "Speed", "Switch"),
    ("T", "-", "Transmit"),
    ("V", "-", "Valve"),
    ("W", "Weight", "-"),
    ("X", "Unclassified (defined at the tag)", "Unclassified"),
    ("Y", "Event, state or presence", "Relay, compute, convert"),
    ("Z", "Position", "-"),
    ("CV", "-", "Self-actuated control valve (PCV)"),
]


def sheet000(d, ctx):
    doc, msp = _frame(d, "CW-PID-000", 0)
    L = "LEGEND"
    doc.layers.add(L, color=5)

    cad.text(msp, "IDENTIFICATION LETTERS USED IN THIS SET", 24, 528, 3.6, "TEXT", ML)
    cad.table(msp, 24, 522, ["LETTER", "FIRST LETTER (VARIABLE)", "SUCCEEDING LETTER (FUNCTION)"],
              [list(r) for r in LETTERS], [18, 78, 84], h=2.5, rh=6.0)
    y = 522 - 6.0 * (len(LETTERS) + 1) - 10
    cad.text(msp, "TAG FORMAT", 24, y, 3.6, "TEXT", ML)
    y = cad.notes(msp, _wrap([
        "FUNCTION LETTERS - LOOP NUMBER [SUFFIX], e.g. ST-101 = speed transmitter in loop 101;",
        "YL-506G = green lamp of loop 506. One loop number per measured or controlled point.",
        "Loop blocks: 1xx belt drive and speed, 2xx weighing, 3xx product detection,",
        "4xx reject pusher and instrument air, 5xx operator station and safety, 6xx feeder,",
        "9xx control system (PLC-901, RIO-901, HMI-901).",
        "X is defined where it is used: XS-501 safety relay status, XA-507 horn,",
        "XY = solenoid / interposing output, XV = on-off valve.",
    ], 90), 24, y - 8, h=2.6)
    cad.text(msp, "LINE NUMBER FORMAT", 24, y - 6, 3.6, "TEXT", ML)
    y = cad.notes(msp, _wrap([
        'SIZE - SERVICE - NUMBER - SPEC, e.g. 1/2"-IA-1001-A1.',
        "Service IA = instrument air. Spec " + ", ".join(f"{k} = {v}" for k, v in d["line_specs"].items()) + ".",
        "Product route lines carry items on the belt, not a fluid, and have no line number.",
    ], 90), 24, y - 14, h=2.6)
    cad.text(msp, "FAIL POSITION (ON LOSS OF SIGNAL OR POWER)", 24, y - 6, 3.6, "TEXT", ML)
    cad.notes(msp, ["FO  fail open      FC  fail closed", "FL  fail last     FI  fail indeterminate",
                    "XV-401 is FC: de-energised, port P closed, cylinder vented, spring retracts."],
              24, y - 14, h=2.6)

    # symbols column
    x0 = 300
    cad.text(msp, "INSTRUMENT SYMBOLS", x0, 528, 3.6, "TEXT", ML)
    rows = [
        ("local", "TT", "Discrete instrument, plant mounted"),
        ("primary", "TI", "Discrete, central panel, operator accessible"),
        ("aux", "HS", "Discrete, local panel / station, operator accessible"),
        ("panel", "YS", "Discrete, inside a panel, not operator accessible"),
        ("dcs", "TIC", "Shared display / shared control (DCS)"),
        ("computer", "TY", "Computer function"),
        ("plc", "SIC", "PLC function, displayed and operated on the HMI"),
    ]
    yy = 512
    for loc, fn, txt in rows:
        sy.bubble(msp, f"{fn}-100", x0 + 10, yy, loc, layer=L)
        cad.text(msp, txt, x0 + 22, yy, 2.6, "TEXT", ML)
        yy -= 17
    sy.interlock(msp, "I-0", x0 + 10, yy, layer=L)
    cad.text(msp, "Interlock logic, number below the I (see cause-and-effect)", x0 + 22, yy, 2.6, "TEXT", ML)
    yy -= 22

    cad.text(msp, "LINE SYMBOLS", x0, yy, 3.6, "TEXT", ML)
    yy -= 10
    sy.process(msp, [(x0, yy), (x0 + 40, yy)])
    cad.text(msp, "Process / product route, air line (with line number)", x0 + 48, yy, 2.6, "TEXT", ML)
    for kind, txt in [("conn", "Instrument connection to process, mechanical link"),
                      ("elec", "Electrical signal (4-20 mA, 0-10 V, 24 VDC)"),
                      ("hard", "Hardwired safety circuit, independent of the PLC"),
                      ("pneu", "Pneumatic signal"),
                      ("data", "Software or data link (PLC internal, Modbus TCP)")]:
        yy -= 11
        sy.signal(msp, [(x0, yy), (x0 + 40, yy)], kind)
        cad.text(msp, txt, x0 + 48, yy, 2.6, "TEXT", ML)
    yy -= 18

    cad.text(msp, "VALVES AND ACTUATORS", x0, yy, 3.6, "TEXT", ML)
    yy -= 14
    sy.valve_2way(msp, x0 + 10, yy)
    cad.text(msp, "Valve, two-way", x0 + 22, yy, 2.6, "TEXT", ML)
    sy.ball_valve(msp, x0 + 150, yy)
    cad.text(msp, "Ball valve, manual isolation", x0 + 162, yy, 2.6, "TEXT", ML)
    yy -= 20
    sy.valve_3way(msp, x0 + 10, yy)
    sy.solenoid_actuator(msp, x0 + 10, yy)
    sy.spring_return(msp, x0 + 15, yy + 9)
    cad.text(msp, "3/2 solenoid valve, spring return", x0 + 28, yy, 2.6, "TEXT", ML)
    sy.regulator(msp, x0 + 150, yy)
    cad.text(msp, "Self-acting regulator (PCV)", x0 + 168, yy, 2.6, "TEXT", ML)
    yy -= 22
    sy.silencer(msp, x0 + 10, yy + 4)
    cad.text(msp, "Exhaust silencer", x0 + 22, yy, 2.6, "TEXT", ML)
    sy.cylinder(msp, x0 + 150, yy - 12, length=22, dia=9, ext=8)
    cad.text(msp, "Cylinder, single-acting, spring return", x0 + 162, yy, 2.6, "TEXT", ML)

    # equipment column
    x1 = 300
    yy -= 30
    cad.text(msp, "EQUIPMENT", x1, yy, 3.6, "TEXT", ML)
    yy -= 16
    sy.conveyor(msp, x1 + 4, x1 + 44, yy)
    cad.text(msp, "Belt conveyor", x1 + 52, yy, 2.6, "TEXT", ML)
    sy.motor(msp, x1 + 160, yy)
    cad.text(msp, "Motor", x1 + 172, yy, 2.6, "TEXT", ML)
    yy -= 24
    sy.hopper(msp, x1 + 20, yy)
    cad.text(msp, "Feeder hopper", x1 + 40, yy, 2.6, "TEXT", ML)
    sy.bin_(msp, x1 + 160, yy)
    cad.text(msp, "Bin", x1 + 180, yy, 2.6, "TEXT", ML)
    yy -= 30
    sy.pump(msp, x1 + 20, yy)
    cad.text(msp, "Pump (legend only, none in this cell)", x1 + 40, yy, 2.6, "TEXT", ML)
    sy.tank(msp, x1 + 160, yy - 4, w=14, h=18)
    cad.text(msp, "Tank (legend only)", x1 + 172, yy, 2.6, "TEXT", ML)
    yy -= 30
    sy.offpage(msp, x1, yy, "TO / FROM", "CW-PID-00X")
    cad.text(msp, "Off-page connector, continuation drawing below", x1 + 42, yy, 2.6, "TEXT", ML)

    # right column: drawing list
    lines = ["DRAWING LIST", ""]
    for s in d["sheets"]:
        lines.append(f"{s['dwg']}  {s['title']}")
    lines.append("")
    from .model import loop_sheet_no
    for ls in d["loop_sheets"]:
        lines.append(f"{loop_sheet_no(ls['loop'])}  LOOP {ls['loop']}: {ls['title']}")
    lines += ["", "LISTS (docs/pid/lists): instrument index, I/O list, alarm list, cause and effect,",
              "line list, cable schedule. Control narrative: docs/pid/CONTROL_NARRATIVE.md", "",
              "NOTES",
              "1. Identification letters, bubbles and line symbols follow the ISA-5.1 conventions.",
              "   The symbols on these sheets were drawn for this set.",
              "2. The plant is the simulated cell of this repository (Python plant model, OpenPLC",
              "   soft PLC). Ranges, setpoints and logic are those of the simulation and the PLC",
              "   program; values marked (ST) are read from plc/st at build time.",
              "3. All sheets, lists and the narrative are produced by `python -m instr.build`",
              "   from instr/plant.yaml; `python -m instr.qa` cross-checks them."]
    cad.notes(msp, lines, NOTE_X, 528, h=2.5, step=1.7)
    return doc


# ------------------------------------------------------------------ sheet 001

def x_belt(m):
    return 100.0 + 262.5 * m


def pe_mark(msp, x, y):
    cad.solid(msp, [(x - 2, y), (x + 2, y), (x, y + 3)], "EQUIP")


def sheet001(d, ctx):
    st = ctx["st"]
    doc, msp = _frame(d, "CW-PID-001", 1)
    yb = 330.0
    xt, xh = x_belt(0.0), x_belt(1.6)
    sy.conveyor(msp, xt, xh, yb)
    sy.eq_tag(msp, "C-101", (xt + xh) / 2 + 60, yb - 14, "BELT CONVEYOR, 1.60 m")
    sy.arrow(msp, (300, yb + 9), (330, yb + 9), "PROCESS", 3.0)
    _side(msp, "ITEM FLOW", 334, yb + 9)

    # sequence block
    cad.rect(msp, xt, 455, xh - xt, 25, "INSTR")
    cad.text(msp, "PLC-901  SEQUENCE AND ITEM TRACKING  (PRG_SortCell, CASE steps 0-100, see control narrative)",
             (xt + xh) / 2, 467.5, 3.0, "INSTR", MID)

    # feeder
    xf = x_belt(0.05)
    sy.hopper(msp, xf, 372)
    sy.eq_tag(msp, "FD-601", xf - 40, 400, "ITEM FEEDER")
    sy.process(msp, [(xf, 425), (xf, 383)])
    _side(msp, "ITEMS FROM UPSTREAM", xf + 3, 428)
    sy.process(msp, [(xf, 361), (xf, yb + 6)])
    _bub(msp, d, "XY-601", 62, 372)
    sy.signal(msp, [(68, 372), (xf - 14, 372)], "elec", arrow_end=True)
    sy.signal(msp, [(62, 378), (62, 467), (xt, 467)], "elec")
    _side(msp, "(I-1)", 40, 372)

    # photo-eyes
    for tag, m in [("YS-301", 0.15), ("YS-302", 0.55), ("YS-303", 1.05), ("YS-304", 1.50)]:
        x = x_belt(m)
        pe_mark(msp, x, yb + 5)
        sy.signal(msp, [(x, yb + 8), (x, 399)], "conn")
        _bub(msp, d, tag, x, 405)
        sy.signal(msp, [(x, 411), (x, 455)], "elec", arrow_end=True)

    # reject route to sheet 002
    xp = x_belt(1.08)
    sy.process(msp, [(xp, yb - 6), (xp, 300), (xp + 14, 300)], arrow_end=False)
    sy.offpage(msp, xp + 14, 300, "REJECTS TO CH-401", "CW-PID-002")
    _side(msp, "PUSHER CY-401 (CW-PID-002)", xp + 4, yb - 12, 2.2)

    # accept route
    sy.process(msp, [(xh + 5, yb + 3), (553, yb + 3), (553, 313)])
    sy.bin_(msp, 553, 300)
    sy.eq_tag(msp, "BN-101", 553, 283, "ACCEPT BIN")

    # weighing
    xs = x_belt(0.55)
    cad.rect(msp, x_belt(0.45), 318, x_belt(0.65) - x_belt(0.45), 5, "EQUIP")
    sy.eq_tag(msp, "WP-201", x_belt(0.45) - 4, 314, None, 2.6, MR)
    _bub(msp, d, "WE-201", xs, 295)
    sy.signal(msp, [(xs, 301), (xs, 318)], "conn")
    _bub(msp, d, "WT-201", xs, 262)
    sy.signal(msp, [(xs, 289), (xs, 268)], "elec", arrow_end=True)
    _bub(msp, d, "WI-201", xs, 225)
    sy.signal(msp, [(xs, 256), (xs, 231)], "elec", arrow_end=True)
    _side(msp, f"{d['by_tag']['WT-201']['range'][0]}-{d['by_tag']['WT-201']['range'][1]} g, 4-20 mA",
          xs - 8, 262, 2.2, MR)
    _bub(msp, d, "WY-201", xs + 46, 225)
    sy.signal(msp, [(xs + 6, 225), (xs + 40, 225)], "data", arrow_end=True)
    _bub(msp, d, "YQI-201", xs + 92, 225)
    sy.signal(msp, [(xs + 52, 225), (xs + 86, 225)], "data", arrow_end=True)
    lo, hi = st.defaults["H_WeightMin"], st.defaults["H_WeightMax"]
    _side(msp, f"ACCEPT WINDOW {lo}-{hi} g (ST default, HMI adjustable)", xs + 30, 212, 2.2)
    _side(msp, "OUTSIDE WINDOW, NO SAMPLE OR SIGNAL FAULT = REJECT", xs + 30, 207, 2.2)
    sy.signal(msp, [(xs + 46, 219), (xs + 46, 190), (xp + 14, 190)], "data")
    sy.offpage(msp, xp + 14, 190, "REJECT REQUEST", "CW-PID-002")

    # speed loop
    sy.signal(msp, [(xt - 5, yb), (xt - 34, yb)], "conn")
    _bub(msp, d, "SE-101", xt - 40, yb)
    _bub(msp, d, "ST-101", xt - 40, 290)
    sy.signal(msp, [(xt - 40, yb - 6), (xt - 40, 296)], "elec", arrow_end=True)
    sy.signal(msp, [(xt - 40, 284), (xt - 40, 150), (414, 150)], "elec", arrow_end=True)
    r = d["by_tag"]["ST-101"]["range"]
    _side(msp, f"{r[0]}-{r[1]} mm/s, 4-20 mA", xt - 34, 280, 2.2)
    _bub(msp, d, "SIC-101", 420, 150)
    kp = st.calls["pidSpeed"].args["Kp"]
    ti = st.calls["pidSpeed"].args["Ti"]
    lo_sp, hi_sp = st.speed_sp_limits
    _side(msp, f"SP {lo_sp:.0f}-{hi_sp:.0f} mm/s (HMI)  PI Kp {kp}  Ti {ti} s (ST)", 395, 137, 2.2)
    _side(msp, f"FF = SP/{st.extra['ff_div']:.0f} %   SDA: |SP-PV| > {st.speed_dev_frac * 100:.0f} % SP "
               f"for {cad_time(st.speed_dev_delay)}", 395, 132, 2.2)
    _bub(msp, d, "SY-101", 470, 150)
    sy.signal(msp, [(426, 150), (464, 150)], "data", arrow_end=True)

    # drive
    sy.box(msp, xh, 230, 28, 14, "VFD-101", 2.6)
    sy.signal(msp, [(476, 150), (xh, 150), (xh, 223)], "elec", arrow_end=True)
    _side(msp, "0-10 V", xh + 2, 180, 2.2)
    sy.motor(msp, xh, 285)
    sy.eq_tag(msp, "M-101", xh - 12, 285, None, 2.8, MR)
    cad.line(msp, (xh, 237), (xh, 278), "EQUIP")
    sy.signal(msp, [(xh, 292), (xh, yb - 5)], "conn")
    xr = 588.0
    _bub(msp, d, "XY-102", xr, 205)
    sy.signal(msp, [(xr - 6, 205), (560, 205), (560, 227), (xh + 14, 227)], "elec", arrow_end=True)
    _bub(msp, d, "YS-102", xr, 245)
    sy.signal(msp, [(xh + 14, 234), (548, 234), (548, 245), (xr - 6, 245)], "elec", arrow_end=True)
    _bub(msp, d, "ISH-102", xr, 268)
    sy.signal(msp, [(xh + 7, 285), (535, 285), (535, 268), (xr - 6, 268)], "elec", arrow_end=True)
    sy.signal(msp, [(xr + 6, 245), (601, 245), (601, 472), (xh, 472)], "elec", arrow_end=True)
    sy.signal(msp, [(xr + 6, 268), (601, 268)], "elec")
    ilk = next(i for i in d["interlocks"] if i["id"] == "I-1")
    sy.interlock(msp, ilk["id"], xr, 172)
    sy.signal(msp, [(xr, 179), (xr, 199)], "data", arrow_end=True)
    _side(msp, "I-1 RUN PERMISSIVE:", 545, 155, 2.2)
    _side(msp, "XS-501, ZS-502, RIO OK, NO TRIP", 545, 150, 2.2)
    _side(msp, "ALSO INHIBITS XY-601", 545, 145, 2.2)

    notes = [
        "NOTES",
        "1. Belt positions to scale along C-101 (plant model): feed 0.05 m, YS-301 0.15 m, YS-302 and WP-201 centre 0.55 m,",
        "   YS-303 1.05 m, pusher 1.08 m, YS-304 1.50 m, head pulley 1.60 m.",
        "2. Single-item tracking: the next item is released only when YS-301..304 are all clear (step 30).",
        f"3. SIC-101 adds a PI trim to a feed-forward of SP/{st.extra['ff_div']:.0f} % of drive reference. With ST-101 faulty "
        "(< {:.1f} mA or > {:.1f} mA)".format(st.scale_bad_lo_ma, st.scale_bad_hi_ma) +
        " the loop runs on feed-forward only (SPEED_SIGNAL warning).",
        "4. WY-201 samples WT-201 while YS-302 is blocked, after a settle time of "
        f"{cad_time(st.constants['T_WEIGH_SETTLE'])}, and classifies on the falling edge of YS-302.",
        f"5. Jam: any photo-eye blocked > {cad_time(st.constants['T_JAM_BLOCKED'])} with the belt running, or no "
        f"arrival within {cad_time(st.constants['T_TRAVEL'])}.",
        "6. VFD-101 power is removed by SR-501 when the E-stop chain opens (I-4, CW-PID-003).",
        "7. YS-102 and ISH-102 feed the drive device block drvM1 (run feedback timeout "
        f"{st.calls['drvM1'].args['FbTimeout'].replace('T#', '')}).",
    ]
    cad.notes(msp, _wrap(notes), NOTE_X, 528, h=2.5, step=1.7)
    _legend_ref(msp)
    return doc


def cad_time(sec):
    from .stsrc import fmt_time
    return fmt_time(sec)


def _legend_ref(msp):
    cad.text(msp, "FOR SYMBOLS AND IDENTIFICATION LETTERS SEE CW-PID-000", NOTE_X, 140, 2.6, "NOTES", ML)


# ------------------------------------------------------------------ sheet 002

def sheet002(d, ctx):
    st = ctx["st"]
    doc, msp = _frame(d, "CW-PID-002", 2)
    yb = 400.0
    # belt part with break marks
    cad.line(msp, (120, yb - 5), (460, yb - 5), "EQUIP", lineweight=50)
    cad.line(msp, (120, yb + 5), (460, yb + 5), "EQUIP", lineweight=50)
    for x in (120, 460):
        cad.pline(msp, [(x, yb - 7), (x - 2, yb - 2), (x + 2, yb + 2), (x, yb + 7)], "EQUIP")
    sy.eq_tag(msp, "C-101", 200, yb - 12, "(PART, AT THE PUSHER, SEE CW-PID-001)", 2.8)
    sy.offpage(msp, 115, 420, "FROM C-101", "CW-PID-001", out=False)
    sy.process(msp, [(115, 420), (465, 420)])
    sy.offpage(msp, 465, 420, "TO BN-101", "CW-PID-001")

    # pusher cylinder and chute
    xc = 300.0
    sy.cylinder(msp, xc, 290, length=46, dia=14, ext=18)
    sy.eq_tag(msp, "CY-401", xc - 12, 318, "PUSHER", 2.8, MR)
    sy.chute(msp, xc, 455, w=14, h=40, lean=10)
    sy.eq_tag(msp, "CH-401", xc - 12, 470, "REJECT CHUTE", 2.8, MR)
    sy.process(msp, [(xc, 420), (xc + 6, 470)], arrow_end=True)
    _side(msp, "TO REJECT BIN", xc + 10, 480)

    _bub(msp, d, "ZSH-401", 345, 345)
    sy.signal(msp, [(339, 345), (xc + 7, 345)], "conn")
    _bub(msp, d, "ZSL-401", 345, 305)
    sy.signal(msp, [(339, 305), (xc + 7, 305)], "conn")
    _bub(msp, d, "YS-305", 345, 445)
    sy.signal(msp, [(339, 445), (xc + 14, 445)], "conn")
    for y in (345, 305, 445):
        sy.signal(msp, [(351, y), (540, y)], "elec", arrow_end=True)

    # PLC block
    cad.rect(msp, 540, 130, 30, 340, "INSTR")
    cad.text(msp, "PLC-901   PUSHER DEVICE BLOCK divPusher   AND SEQUENCE STEPS 20, 70, 72", 555, 300, 3.0,
             "INSTR", MID, rot=90)

    # instrument air
    ya = 200.0
    sy.offpage(msp, 75, ya, "INSTR. AIR", "SUPPLY", out=False)
    sy.process(msp, [(75, ya), (255, ya)], arrow_end=False)
    sy.ball_valve(msp, 90, ya)
    sy.regulator(msp, 150, ya)
    _bub(msp, d, "PCV-402", 150, 232)
    sy.signal(msp, [(150, 226), (150, 211)], "conn")
    _bub(msp, d, "PI-402", 185, 160)
    sy.signal(msp, [(185, ya), (185, 166)], "conn")
    _bub(msp, d, "PSL-403", 222, 160)
    sy.signal(msp, [(222, ya), (222, 166)], "conn")
    sy.signal(msp, [(222, 154), (222, 140), (540, 140)], "elec", arrow_end=True)
    a = st.calls["almAirLow"].args
    _side(msp, f"PAL: AIR_LOW trip, on-delay {a['OnDelay'].replace('T#', '')} (ST)", 230, 145, 2.2)

    xv = 262.0
    sy.valve_3way(msp, xv, ya)
    sy.solenoid_actuator(msp, xv, ya)
    sy.spring_return(msp, xv + 5, ya + 9)
    sy.fail_mark(msp, xv + 7, ya - 7, d["by_tag"]["XV-401"]["fail"])
    _side(msp, "P", xv - 9, ya + 4, 2.0)
    _side(msp, "A", xv + 6, ya + 4, 2.0)
    _side(msp, "R", xv + 3, ya - 9, 2.0)
    sy.process(msp, [(xv + 5, ya), (xc, ya), (xc, 290)], arrow_end=True)
    sy.process(msp, [(xv, ya - 5), (xv, 177)], arrow_end=False)
    sy.silencer(msp, xv, 177)
    _bub(msp, d, "XV-401", 232, 240)
    sy.signal(msp, [(238, 240), (xv, 240), (xv, 214)], "elec", arrow_end=True)
    sy.interlock(msp, "I-3", 195, 240)
    sy.signal(msp, [(202, 240), (226, 240)], "elec", arrow_end=True)
    sy.signal(msp, [(540, 262), (195, 262), (195, 247)], "data", arrow_end=True)
    _side(msp, "EXTEND REQUEST (STEP 70, PURGE) AND REJECT REQUEST FROM WY-201 (CW-PID-001)", 330, 266, 2.2)
    _side(msp, "I-3 PUSHER PERMISSIVE: PSL-403, XS-501,", 120, 250, 2.2, MR)
    _side(msp, "RIO OK, NO TRIP", 120, 245, 2.2, MR)

    # line numbers
    ln = {l_["line"] for l_ in d["lines"] if l_["sheet"] == "CW-PID-002"}
    labels = [
        ('1/2"-IA-1001-A1', 120, ya + 4, 0.0, MID),
        ('1/2"-IA-1002-A1', 205, ya + 4, 0.0, MID),
        ('1/4"-IA-1003-A1', xc - 5, 236, 90.0, MID),
        ('1/4"-IA-1004-A1', xv - 3, 186, 0.0, MR),
    ]
    for s, x, y, rot, al in labels:
        assert s in ln, s
        cad.text(msp, s, x, y, 2.2, "LINENO", al if rot == 0 else MID, rot=rot)

    stroke = st.calls["divPusher"].args["StrokeTimeout"].replace("T#", "")
    notes = [
        "NOTES",
        "1. XV-401 is a 3/2 solenoid valve with spring return. Energised: P to A, CY-401 extends. De-energised (FC): P closed,",
        "   A vented to R, the spring retracts CY-401. Loss of air also retracts the pusher.",
        "2. SR-501 removes the 24 V supply of XV-401 when the E-stop chain opens (I-4, CW-PID-003).",
        f"3. divPusher stroke supervision: extended or retracted switch not made within {stroke}, or both made",
        "   together, latches the DIVERTER alarm (trip).",
        "4. YS-305 must see the rejected item before the pusher has retracted, within "
        f"{cad_time(st.constants['T_REJECT_CONF'])} of step 72, else REJECT_NOT_CONFIRMED (trip).",
        "5. PCV-402 is set to the cylinder working pressure; PSL-403 opens on low pressure (contact healthy = 1).",
        "6. During the purge after every start, any item reaching YS-303 is pushed off (step 20).",
    ]
    cad.notes(msp, _wrap(notes), NOTE_X, 528, h=2.5, step=1.7)
    _legend_ref(msp)
    return doc


# ------------------------------------------------------------------ sheet 003

def sheet003(d, ctx):
    st = ctx["st"]
    tags = ctx["tags"]
    doc, msp = _frame(d, "CW-PID-003", 3)

    # LCS-501 boundary (dashed)
    cad.rect(msp, 30, 340, 220, 165, "EQUIP")
    sy.eq_tag(msp, "LCS-501", 140, 512, None, 3.0)
    _side(msp, "LOCAL CONTROL STATION", 175, 512, 2.4)

    _bub(msp, d, "HS-501", 55, 475)
    _side(msp, "E-STOP", 55, 465, 2.2, MID)
    for tag, x, lbl in [("HS-503", 105, "START"), ("HS-504", 150, "STOP"), ("HS-505", 195, "RESET")]:
        _bub(msp, d, tag, x, 475)
        _side(msp, lbl, x, 465, 2.2, MID)
    for tag, x, lbl in [("YL-506G", 70, "GREEN"), ("YL-506A", 115, "AMBER"), ("YL-506R", 160, "RED"),
                        ("XA-507", 210, "HORN")]:
        _bub(msp, d, tag, x, 380)
        _side(msp, lbl, x, 370, 2.2, MID)

    # safety relay and hardwired E-stop
    sy.box(msp, 330, 475, 44, 16, "SR-501", 3.0)
    _side(msp, "SAFETY RELAY", 330, 462, 2.2, MID)
    sy.signal(msp, [(61, 475), (75, 475), (75, 492), (300, 492), (300, 478), (308, 478)], "hard", arrow_end=True)
    _side(msp, "E-STOP CHAIN (2 NC, HARDWIRED)", 160, 495, 2.2, MID)
    sy.interlock(msp, "I-4", 400, 475)
    sy.signal(msp, [(352, 475), (393, 475)], "hard", arrow_end=True)
    sy.signal(msp, [(407, 475), (440, 475), (440, 492), (470, 492)], "hard")
    sy.offpage(msp, 470, 492, "VFD-101 POWER", "CW-PID-001")
    sy.signal(msp, [(440, 475), (440, 458), (470, 458)], "hard")
    sy.offpage(msp, 470, 458, "XV-401 SUPPLY", "CW-PID-002")
    _side(msp, "I-4 REMOVES POWER WHATEVER THE PLC COMMANDS", 400, 445, 2.2, MID)

    _bub(msp, d, "XS-501", 330, 425)
    sy.signal(msp, [(330, 467), (330, 431)], "elec", arrow_end=True)
    _bub(msp, d, "ZS-502", 380, 400)
    _side(msp, "GUARD DOOR", 388, 400, 2.2)

    # control system
    sy.box(msp, 140, 250, 70, 22, "RIO-901", 3.2)
    _side(msp, "REMOTE I/O NODE, MODBUS TCP", 140, 235, 2.2, MID)
    sy.box(msp, 330, 250, 70, 22, "PLC-901", 3.2)
    _side(msp, "SOFT PLC, PRG_SortCell, 10 ms TASK", 330, 235, 2.2, MID)
    sy.box(msp, 500, 250, 60, 22, "HMI-901", 3.2)
    _side(msp, "WEB HMI", 500, 235, 2.2, MID)
    sy.signal(msp, [(175, 250), (295, 250)], "data")
    _side(msp, "MODBUS TCP, POLLED EVERY 10 ms", 235, 255, 2.2, MID)
    sy.signal(msp, [(365, 250), (470, 250)], "data")
    _side(msp, f"MODBUS TCP %MW0-%MW{tags.MW_BLOCK_LEN - 1}", 418, 255, 2.2, MID)
    wd = st.constants["T_IO_WATCHDOG"]
    _side(msp, f"HEARTBEAT WATCHDOG {cad_time(wd)} -> IO_COMM", 235, 244, 2.2, MID)

    # hardwired signals to RIO
    for x in (105, 150, 195):
        sy.signal(msp, [(x, 469), (x, 450)], "elec")
    for x in (70, 115, 160, 210):
        sy.signal(msp, [(x, 374), (x, 355)], "elec")
    sy.signal(msp, [(95, 450), (230, 450)], "elec")
    # HS-503 drop to RIO-901 with a line jump over the lamp bus at y = 355
    sy.signal(msp, [(105, 450), (105, 358)], "elec")
    cad.pline(msp, [(105 + 3 * math.cos(math.radians(a)), 355 + 3 * math.sin(math.radians(a)))
                    for a in range(90, -91, -15)], "SIG_ELEC", lineweight=25)
    sy.signal(msp, [(105, 352), (105, 330), (120, 330), (120, 261)], "elec", arrow_end=True)
    sy.signal(msp, [(60, 355), (215, 355)], "elec")
    sy.signal(msp, [(140, 261), (140, 355)], "elec")
    _side(msp, "DI", 108, 300, 2.2)
    _side(msp, "DO", 143, 300, 2.2)
    sy.signal(msp, [(330, 419), (330, 300), (160, 300), (160, 261)], "elec", arrow_end=True)
    sy.signal(msp, [(380, 394), (380, 290), (165, 290), (165, 261)], "elec", arrow_end=True)

    # HMI commands and start permissive
    _bub(msp, d, "HS-510", 500, 195)
    sy.signal(msp, [(500, 201), (500, 239)], "data", arrow_end=True)
    sy.interlock(msp, "I-2", 400, 195)
    sy.signal(msp, [(494, 195), (407, 195)], "data", arrow_end=True)
    sy.signal(msp, [(393, 195), (330, 195), (330, 239)], "data", arrow_end=True)
    ilk = next(i for i in d["interlocks"] if i["id"] == "I-2")
    terms = " AND ".join(desc.upper() for desc in ilk["terms"].values())
    _side(msp, "I-2 AUTO START PERMISSIVE (START FROM HS-503 OR HS-510):", 360, 180, 2.2)
    for k, ln in enumerate(textwrap.wrap(terms, 60)):
        _side(msp, ln, 360, 175 - 5 * k, 2.2)

    # alarm table (from cell/tags.py and the YAML priorities)
    rows = []
    for a in tags.ALARMS:
        meta = d["alarms"][a.name]
        tg = meta["tag"] if isinstance(meta["tag"], str) else f"{meta['tag'][0]}..{meta['tag'][-1][-3:]}"
        rows.append([str(a.bit), a.name, tg, "TRIP" if a.trip else "WARN", meta["priority"]])
    cad.text(msp, "PLC ALARMS (see alarm list and cause-and-effect matrix)", NOTE_X, 528, 2.8, "NOTES", ML)
    cad.table(msp, NOTE_X, 522, ["BIT", "ALARM", "TAG", "CLASS", "PRIORITY"], rows, [10, 66, 40, 18, 22],
              h=2.3, rh=5.0)
    notes = [
        "NOTES",
        "1. SR-501 and the E-stop chain are hardwired and independent of the PLC (I-4). The PLC only reads XS-501.",
        "   ESTOP is latched in the PLC until the chain is healthy AND reset is pressed; no automatic restart.",
        f"2. Start needs I-2 and a {cad_time(st.constants['T_PRESTART'])} horn warning (step 5) before the belt moves.",
        "3. Stack light: green running (flashing while starting or cycle-stopping), amber alarm (flashing",
        "   unacknowledged), red trip. Horn: start-up warning and unacknowledged trip.",
        "4. The guard switch ZS-502 and the E-stop status are 24 VDC discrete inputs on RIO-901.",
    ]
    cad.notes(msp, _wrap(notes), NOTE_X, 522 - 5.0 * 15 - 10, h=2.5, step=1.7)
    _legend_ref(msp)
    return doc


SHEETS = {"CW-PID-000": sheet000, "CW-PID-001": sheet001, "CW-PID-002": sheet002, "CW-PID-003": sheet003}
