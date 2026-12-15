"""The control panel drawing set, one function per A3 sheet.

Sheets are drawn twice: the first pass records where every device, contact
and supply rail sits (sheet and column), the second pass prints the
cross-references from that record. The wire list and terminal plan sheets
are filled from what the schematic sheets recorded in the second pass.
"""

from __future__ import annotations

from cad import drafting as D
from cad.panel import data as P
from cad.panel import symbols as S
from cad.panel.symbols import C_0V, C_AC, C_AN, C_DC, C_DCP, C_N, C_PE, Ctx

DWG = "P9-EL"

SHEETS = [
    (1, "COVER, SHEET INDEX, CONVENTIONS"),
    (2, "AC POWER DISTRIBUTION"),
    (3, "24 VDC POWER DISTRIBUTION"),
    (4, "E-STOP SAFETY RELAY CIRCUIT (CONCEPT)"),
    (5, "REMOTE I/O STATION -A1, NETWORK"),
    (6, "-A2 DIGITAL INPUTS"),
    (7, "-A3 DIGITAL OUTPUTS"),
    (8, "-A4 ANALOG INPUTS"),
    (9, "-A5 ANALOG OUTPUTS"),
    (10, "TERMINAL PLAN"),
    (11, "WIRE LIST"),
    (12, "CABLE LIST"),
    (13, "PANEL LAYOUT"),
    (14, "BILL OF MATERIALS"),
]
N_SHEETS = len(SHEETS)
IO_SHEETS = {"-A2": 6, "-A3": 7, "-A4": 8, "-A5": 9, "-A1": 5}


def io_text(p: P.IOPoint) -> str:
    """The one text per I/O tag that the consistency checker reads (layer IO)."""
    return f"{p.plc_var} {p.address} {p.terminal or '-'}"


def wire_of(p: P.IOPoint) -> str:
    return p.address.lstrip("%").replace("X", "")  # %IX100.6 -> I100.6, %IW100 -> IW100


def page(ctx: Ctx, no: int, subtitle: str = ""):
    title = dict(SHEETS)[no]
    ctx.sheet = no
    ctx.titles[no] = title
    doc = D.new_doc()
    msp = doc.modelspace()
    D.frame(msp, D.Sheet(title=title, subtitle=subtitle or "Checkweigher cell control panel - concept",
                         drawing_no=f"{DWG}-{no:03d}", sheet=no, sheets=N_SHEETS, scale="NTS", rev="A"))
    return doc, msp


def rail(ctx: Ctx, msp, name: str, y: float, x0: float, x1: float, src: bool = False):
    S.wire(msp, [(x0, y), (x1, y)])
    ref = "" if src else f" {ctx.ref(name, 'source')}"
    D.text(msp, f"{name}{ref}", x0, y + 1.0, 1.8, "BOTTOM_LEFT", "TEXT")
    if not src:
        ctx.place(name, "use", "", x0 + 1)


def notes(msp, x, y, lines, h=2.0, gap=1.3):
    for i, s in enumerate(lines):
        D.text(msp, s, x, y - i * (h + gap), h, "TOP_LEFT", "NOTE")


# ====================================================================== 1 cover
def sheet_cover(ctx: Ctx):
    doc, msp = page(ctx, 1)
    D.text(msp, "CHECKWEIGHER CONVEYOR CELL - CONTROL PANEL", 20, 268, 6.0, "TOP_LEFT", "TITLE")
    D.text(msp, "Electrical drawing set for the plc-hmi-plant-sim cell (I/O per docs/io_map.md)", 20, 258, 3.0,
           "TOP_LEFT", "TEXT")
    S.box(msp, 20, 226, 400, 250, layer="FRAME")
    notes(msp, 24, 247, [
        "CONCEPT DESIGN ONLY. DESIGN FILES; NO PANEL EXISTS AND NOTHING WAS WIRED OR POWERED.",
        "THE E-STOP CIRCUIT IS A CONCEPT AND IS NOT SAFETY-RATED: NO RISK ASSESSMENT, NO ISO 13849 CATEGORY / PL CALCULATION.",
        "NOT REVIEWED BY A LICENSED ENGINEER. NOT DESIGNED OR CHECKED TO NFPA 79 OR UL 508A; NO SCCR DETERMINED.",
        "PROTECTIVE DEVICE RATINGS, CONDUCTOR SIZES AND ENCLOSURE / FOOTPRINT SIZES ARE PLACEHOLDERS OR ASSUMPTIONS.",
    ], h=2.5, gap=2.2)
    y = S.table(msp, 20, 218, [("SHEET", 16), ("DWG NO", 26), ("TITLE", 96)],
                [[str(n), f"{DWG}-{n:03d}", t] for n, t in SHEETS], h=4.6, text_h=2.0)
    notes(msp, 170, 218, [
        "CONVENTIONS",
        "Device tags: IEC 81346-2 letter codes. -A module, -B sensor, -F protection,",
        "  -G supply, -K relay / contactor, -M motor, -P signal, -Q switch, -S push button,",
        "  -U converter, -W cable, -X terminal strip, -Y valve / solenoid.",
        "Sheet zones: columns 1-8, rows A-F. Cross-reference /6.3 = sheet 6, column 3.",
        "Coils list their contacts below the symbol (contact mirror); every contact",
        "  shows where its coil or device is drawn.",
        "Wire numbers: I/O wires carry the PLC address without '%' (I100.6, Q100.1, IW100);",
        "  power and control wires carry the sheet number and an index (201, 401 ...);",
        "  supply potentials are named (L1, N, PE, 24V1..24V5, 0V).",
        "Terminals: strip:number, e.g. X3:7. Sensor terminals are 3-level",
        "  (1 signal, 2 +24 V, 3 0 V). One terminal number per field signal;",
        "  terminal number = card channel + 1 so the address can be read off the strip.",
        "Signals from devices inside the panel (VFD, overload relay, safety relay)",
        "  go straight to the card without a terminal.",
        "Wire colours (common NFPA 79 practice): BK AC power, WH AC neutral, GNYE PE,",
        "  BU 24 VDC, WHBU 0 V (white / blue stripe). Sizes are concept defaults.",
        "Field I/O reaches the PLC through the Modbus TCP remote I/O station -A1:",
        "  the OpenPLC soft PLC polls it and maps it from %IX100.0 / %QX100.0 / %IW100 / %QW100.",
        "",
        "SYMBOLS",
    ], h=2.0, gap=1.4)
    lx, ly = 175, 128
    S.contact(msp, lx, ly, "NO", "NO", ("13", "14"))
    S.contact(msp, lx + 22, ly, "NC", "NC", ("11", "12"))
    S.contact(msp, lx + 50, ly, "NO", "PB", ("13", "14"), act="push")
    S.contact(msp, lx + 80, ly, "NC", "E-STOP", ("11", "12"), act="mushroom")
    S.coil(msp, lx + 105, ly, "COIL")
    S.fuse(msp, lx + 125, ly, "FUSE")
    S.fuse(msp, lx + 145, ly, "MCB", breaker=True)
    S.lamp(msp, lx + 165, ly, "LAMP")
    S.terminal(msp, lx + 185, ly - 6, "TERMINAL")
    S.sensor_pnp(msp, lx + 15, ly - 20, "PNP 3-WIRE")
    return doc


# ====================================================================== 2 AC power
def sheet_ac(ctx: Ctx):
    doc, msp = page(ctx, 2)
    L, N, PE = 40.0, 50.0, 60.0
    yt = 262.0
    D.text(msp, "-W1  SUPPLY 1~ AC + PE (VOLTAGE PER SITE)", 30, 272, 2.2, "BOTTOM_LEFT", "TEXT")
    for i, (x, nm) in enumerate(((L, "L"), (N, "N"), (PE, "PE"))):
        S.terminal(msp, x, yt, f"X1:{i + 1}")
        S.wire(msp, [(x, 270), (x, yt + 1.1)])
    ctx.term("X1", "1", "-", "-Q1:1", "-W1:L", "-W1", "L1")
    ctx.term("X1", "2", "-", "-Q1:3", "-W1:N", "-W1", "N")
    ctx.term("X1", "3", "PE", "PE bar", "-W1:PE", "-W1", "PE")
    S.wire(msp, [(L, yt - 1.1), (L, 255)])
    S.wire(msp, [(N, yt - 1.1), (N, 255)])
    ctx.wire("L1", "-X1:1", "-Q1:1", *C_AC)
    ctx.wire("N", "-X1:2", "-Q1:3", *C_N)
    S.contact(msp, L, 255, "NO", "-Q1", ("1", "2"))
    S.contact(msp, N, 255, "NO", "", ("3", "4"))
    msp.add_line((L - 1.6, 249), (N - 1.6, 249), dxfattribs={"layer": "DASH"})
    ctx.place("-Q1", "main", "1-2, 3-4", L)
    yl, yn = 232.0, 226.0
    S.wire(msp, [(L, 243), (L, yl)])
    S.wire(msp, [(N, 243), (N, yn)])
    S.wire(msp, [(L, yl), (310, yl)])
    S.wire(msp, [(N, yn), (310, yn)])
    D.text(msp, "L1", 312, yl, 2.0, "MIDDLE_LEFT")
    D.text(msp, "N", 312, yn, 2.0, "MIDDLE_LEFT")
    ctx.wire("201", "-Q1:2", "-F1:1 / -F2:1 (L1)", *C_AC)
    ctx.wire("202", "-Q1:4", "-F1:3 / -F2:3 (N)", *C_N)
    S.wire_no(msp, "201", L, 236)
    S.wire_no(msp, "202", N, 236)
    # PE bus
    ype = 62.0
    S.wire(msp, [(PE, yt - 1.1), (PE, ype), (330, ype)])
    D.text(msp, "PE", 332, ype, 2.0, "MIDDLE_LEFT")

    # branch 1: power supply
    x1, x2 = 100.0, 108.0
    for x, yb in ((x1, yl), (x2, yn)):
        S.dot(msp, x, yb)
        S.wire(msp, [(x, yb), (x, 218)])
    S.fuse(msp, x1, 218, "-F1", ("1", "2"), breaker=True)
    S.fuse(msp, x2, 218, "", ("3", "4"), breaker=True)
    msp.add_line((x1 - 1.6, 212), (x2 - 1.6, 212), dxfattribs={"layer": "DASH"})
    S.wire(msp, [(x1, 206), (x1, 195)])
    S.wire(msp, [(x2, 206), (x2, 195)])
    S.wire_no(msp, "203", x1, 198)
    S.wire_no(msp, "204", x2, 198)
    ctx.wire("203", "-F1:2", "-G1:L", *C_AC)
    ctx.wire("204", "-F1:4", "-G1:N", *C_N)
    S.box(msp, 90, 170, 130, 195, "-G1", "AC/DC 24 VDC")
    D.text(msp, "L", x1, 193, 1.6, "TOP_CENTER")
    D.text(msp, "N", x2, 193, 1.6, "TOP_CENTER")
    ctx.place("-G1", "main", "", x1)
    S.wire(msp, [(95, 170), (95, ype)])
    S.dot(msp, 95, ype)
    ctx.wire("PE", "-G1:PE", "PE bar", *C_PE)
    for yy, nm in ((185, "+"), (178, "-")):
        S.wire(msp, [(130, yy), (150, yy)])
        D.text(msp, nm, 131, yy + 0.5, 1.8, "BOTTOM_LEFT")
    D.text(msp, f"+24V {ctx.ref('+24V', 'use')}", 152, 185, 1.8, "MIDDLE_LEFT", "XREF")
    D.text(msp, f"0V {ctx.ref('+24V', 'use')}", 152, 178, 1.8, "MIDDLE_LEFT", "XREF")  # 0V bus starts on /3
    ctx.place("+24V", "source", "", 150)
    ctx.place("0V", "source", "", 150)

    # branch 2: VFD and motor
    x1, x2 = 200.0, 208.0
    for x, yb in ((x1, yl), (x2, yn)):
        S.dot(msp, x, yb)
        S.wire(msp, [(x, yb), (x, 218)])
    S.fuse(msp, x1, 218, "-F2", ("1", "2"), breaker=True)
    S.fuse(msp, x2, 218, "", ("3", "4"), breaker=True)
    msp.add_line((x1 - 1.6, 212), (x2 - 1.6, 212), dxfattribs={"layer": "DASH"})
    S.contact(msp, x1, 200, "NO", "-KM1", ("1", "2"), ref=ctx.ref("-KM1", "coil"))
    S.contact(msp, x2, 200, "NO", "", ("3", "4"))
    msp.add_line((x1 - 1.6, 194), (x2 - 1.6, 194), dxfattribs={"layer": "DASH"})
    ctx.place("-KM1", "main", "1-2, 3-4", x1)
    S.wire(msp, [(x1, 206), (x1, 200)])
    S.wire(msp, [(x2, 206), (x2, 200)])
    S.wire_no(msp, "205", x1, 203, h=1.5)
    S.wire_no(msp, "206", x2, 203, h=1.5)
    ctx.wire("205", "-F2:2", "-KM1:1", *C_AC)
    ctx.wire("206", "-F2:4", "-KM1:3", *C_N)
    S.wire(msp, [(x1, 188), (x1, 178)])
    S.wire(msp, [(x2, 188), (x2, 178)])
    S.wire_no(msp, "207", x1, 180)
    S.wire_no(msp, "208", x2, 180)
    ctx.wire("207", "-KM1:2", "-U1:L", *C_AC)
    ctx.wire("208", "-KM1:4", "-U1:N", *C_N)
    S.box(msp, 188, 150, 232, 178, "-U1", "VFD 1~ IN / 3~ OUT")
    D.text(msp, "L", x1, 176, 1.6, "TOP_CENTER")
    D.text(msp, "N", x2, 176, 1.6, "TOP_CENTER")
    ctx.place("-U1", "main", "", x1)
    D.text(msp, "CONTROL TERMINALS:", 236, 174, 1.8, "MIDDLE_LEFT")
    for i, m in enumerate(ctx.mirror("-U1", roles=("ctrl",))):
        D.text(msp, m, 236, 170 - i * 3, 1.7, "MIDDLE_LEFT", "XREF")
    S.wire(msp, [(229, 150), (229, ype)])
    S.dot(msp, 229, ype)
    ctx.wire("PE", "-U1:PE", "PE bar", *C_PE)
    xs = (196.0, 204.0, 212.0)
    for i, (x, ph) in enumerate(zip(xs, "UVW")):
        D.text(msp, ph, x, 152, 1.6, "BOTTOM_CENTER")
        S.wire(msp, [(x, 150), (x, 140)])
        S.box(msp, x - 2, 130, x + 2, 140)
        msp.add_lwpolyline([(x, 140), (x, 137), (x + 1.2, 136.2), (x - 1.2, 134.4), (x, 133.6), (x, 130)],
                           dxfattribs={"layer": "SYMBOL"})
        S.wire(msp, [(x, 130), (x, 119.1)])
        S.terminal(msp, x, 118, f"X1:{4 + i}" if i == 0 else f"{4 + i}")
        S.wire_no(msp, f"2{10 + i}", x, 145, h=1.5)
        S.wire_no(msp, f"2{13 + i}", x, 124.5, h=1.5)
        ctx.wire(f"2{10 + i}", f"-U1:{ph}", f"-F20:{2 * i + 1}", *C_AC)
        ctx.wire(f"2{13 + i}", f"-F20:{2 * i + 2}", f"-X1:{4 + i}", *C_AC)
        ctx.term("X1", str(4 + i), "-", f"-F20:{2 * i + 2}", f"-M1:{ph}", "-W2", f"2{13 + i}")
    D.text(msp, "-F20", 190, 135, 2.0, "MIDDLE_RIGHT")
    D.text(msp, ctx.ref("-F20", "contact"), 190, 131.5, 1.6, "MIDDLE_RIGHT", "XREF")
    ctx.place("-F20", "main", "1-2, 3-4, 5-6", 204)
    S.terminal(msp, 222, 118, "7")
    S.wire(msp, [(222, 116.9), (222, ype)])
    S.dot(msp, 222, ype)
    ctx.term("X1", "7", "PE", "PE bar", "-M1:PE", "-W2", "PE")
    for x in xs + (222.0,):
        S.wire(msp, [(x, 116.9), (x, 104)] if x != 222.0 else [(x, 116.9), (x, 112), (214, 104)])
    D.text(msp, "-W2", 186, 110, 2.0, "MIDDLE_RIGHT")
    msp.add_circle((204, 94), 10, dxfattribs={"layer": "SYMBOL"})
    D.text(msp, "M", 204, 96, 3.0, "MIDDLE_CENTER")
    D.text(msp, "3~", 204, 90.5, 2.2, "MIDDLE_CENTER")
    D.text(msp, "-M1 CONVEYOR", 216, 94, 2.0, "MIDDLE_LEFT")
    ctx.place("-M1", "main", "", 204)

    notes(msp, 250, 140, [
        "1. Ratings of -Q1, -F1, -F2 and -F20, conductor",
        "   sizes and the panel SCCR are not determined in",
        "   this concept: they come from the load and short-",
        "   circuit calculation and the VFD manual.",
        "2. -KM1 removes VFD input power when the safety",
        "   relay -K1 opens (stop category 0 concept), see /4.",
        "3. -F20 thermal overload as in the cell model; its",
        "   95-96 contact is in the -KM1 coil circuit (/4)",
        "   and is read by the PLC on DI12 (/6).",
        "4. Motor cable -W2 shielded, shield to EMC clamp.",
    ])
    return doc


# ====================================================================== 3 24 VDC
def sheet_dc(ctx: Ctx):
    doc, msp = page(ctx, 3)
    yp, y0 = 240.0, 150.0
    S.wire(msp, [(30, yp), (330, yp)])
    S.wire(msp, [(30, y0), (360, y0)])
    D.text(msp, f"+24V FROM -G1 {ctx.ref('-G1', 'main')}", 30, yp + 1.5, 2.0, "BOTTOM_LEFT")
    D.text(msp, f"0V FROM -G1 {ctx.ref('-G1', 'main')}", 30, y0 + 1.5, 2.0, "BOTTOM_LEFT")
    ctx.place("+24V", "use", "", 31)
    ctx.place("0V", "use", "", 31)
    ctx.wire("+24V", "-G1:+", "-F10..-F14:1 (bridged)", *C_DCP)
    ctx.wire("0V", "-G1:-", "0V distribution / -X2:1", *C_0V)
    for i, (pot, fz, use) in enumerate(P.SUPPLIES):
        x = 70.0 + 55.0 * i
        S.dot(msp, x, yp)
        S.fuse(msp, x, yp, fz, ("1", "2"))
        S.wire(msp, [(x, yp - 12), (x, 205)])
        msp.add_lwpolyline([(x - 2, 207), (x, 203), (x + 2, 207)], dxfattribs={"layer": "WIRE"})
        D.text(msp, pot, x, 199, 3.0, "MIDDLE_CENTER")
        ctx.place(pot, "source", "", x)
        for j, m in enumerate(sorted(set(ctx.mirror(pot, roles=("use",))))):
            D.text(msp, m.strip(), x, 194 - j * 2.8, 1.7, "MIDDLE_CENTER", "XREF")
        ctx.wire(pot, f"{fz}:2", f"{pot} distribution", *C_DCP)
    # 0V bond to PE
    xb = 330.0
    S.dot(msp, xb, y0)
    S.wire(msp, [(xb, y0), (xb, 131.1)])
    S.terminal(msp, xb, 130, "X2:1  0V")
    S.wire(msp, [(xb, 128.9), (xb, 124)])
    msp.add_line((xb, 124), (xb + 2.2, 118.5), dxfattribs={"layer": "SYMBOL"})
    D.text(msp, "REMOVABLE LINK", xb + 4, 121, 1.7, "MIDDLE_LEFT")
    S.wire(msp, [(xb, 118), (xb, 111.1)])
    S.terminal(msp, xb, 110, "X2:2  PE")
    S.wire(msp, [(xb, 108.9), (xb, 102)])
    for k, w in enumerate((6, 4, 2)):
        D.line(msp, (xb - w / 2, 102 - k * 1.4), (xb + w / 2, 102 - k * 1.4), "SYMBOL")
    ctx.term("X2", "1", "-", "0V bus", "link to X2:2", "-", "0V")
    ctx.term("X2", "2", "PE", "PE bar", "link from X2:1", "-", "PE")
    ctx.wire("0V", "0V bus", "-X2:1", *C_0V)
    ctx.wire("PE", "-X2:2", "PE bar", *C_PE)

    S.table(msp, 20, 138, [("POTENTIAL", 22), ("PROTECTION", 24), ("SUPPLIES", 150)],
            [[p, f, u] for p, f, u in P.SUPPLIES], h=5.0, text_h=2.0)
    notes(msp, 20, 100, [
        "1. One 24 VDC supply -G1, five protected branches so a short in field wiring",
        "   cannot drop the I/O station logic or the safety relay.",
        "2. 0 V is bonded to PE at one point through the removable link X2:1 / X2:2",
        "   (grounded DC control circuit; open the link to test insulation).",
        "3. Branch ratings, 24 VDC load budget and -G1 size are not calculated in this",
        "   concept: device currents come from the selected parts' datasheets.",
    ])
    return doc


# ====================================================================== 4 safety
def sheet_safety(ctx: Ctx):
    doc, msp = page(ctx, 4)
    # 0 V rail above the concept box, so no wire crosses the notes
    yt, yb = 262.0, 144.0
    rail(ctx, msp, "24V5", yt, 22, 300)
    rail(ctx, msp, "0V", yb, 22, 300)

    # left: overload chain, K1 13-14, KM1 coil
    x = 60.0
    S.dot(msp, x, yt)
    S.wire(msp, [(x, yt), (x, 252)])
    S.wire_no(msp, "401", x, 254)
    S.contact(msp, x, 252, "NC", "-F20", ("95", "96"), ref=ctx.ref("-F20", "main"))
    ctx.place("-F20", "contact", "95-96", x)
    ctx.wire("401", "24V5", "-F20:95", *C_DC)
    S.wire(msp, [(x, 240), (x, 226)])
    S.dot(msp, x, 233)
    S.wire(msp, [(x, 233), (90, 233)])
    msp.add_lwpolyline([(90, 235), (93, 233), (90, 231)], close=True, dxfattribs={"layer": "WIRE"})
    ol = next(p for p in P.IO if p.device == "-F20")
    D.text(msp, f"{wire_of(ol)} TO {ol.card} DI{ol.channel} {ctx.ref(ol.plc_var, 'io')}", 95, 233, 1.8,
           "MIDDLE_LEFT", "XREF")
    S.wire_no(msp, "402", x, 228)
    S.contact(msp, x, 226, "NO", "-K1", ("13", "14"), ref=ctx.ref("-K1", "main"))
    ctx.place("-K1", "contact", "13-14", x)
    ctx.wire("402", "-F20:96", "-K1:13", *C_DC)
    S.wire(msp, [(x, 214), (x, 204)])
    S.wire_no(msp, "403", x, 207)
    ctx.wire("403", "-K1:14", "-KM1:A1", *C_DC)
    S.coil(msp, x, 204, "-KM1", mirror=ctx.mirror("-KM1"))
    ctx.place("-KM1", "coil", "A1-A2", x)
    S.wire(msp, [(x, 192), (x, yb)])
    S.dot(msp, x, yb)
    ctx.wire("0V", "-KM1:A2", "0V", *C_0V)

    # K1 box
    bx0, bx1, by0, by1 = 130.0, 300.0, 150.0, 185.0
    S.box(msp, bx0, by0, bx1, by1)
    D.text(msp, "-K1  SAFETY RELAY (CONCEPT)", (bx0 + bx1) / 2, 170, 2.6, "MIDDLE_CENTER")
    D.text(msp, "DUAL-CHANNEL E-STOP, MONITORED MANUAL RESET", (bx0 + bx1) / 2, 165, 1.8, "MIDDLE_CENTER")
    D.text(msp, "3 NO SAFETY OUTPUTS: 13-14, 23-24, 33-34", (bx0 + bx1) / 2, 161, 1.8, "MIDDLE_CENTER")
    ctx.place("-K1", "main", "", bx0 + 20)
    for i, m in enumerate(ctx.mirror("-K1", roles=("contact",))):
        D.text(msp, m, 305, 182 - i * 3.0, 1.8, "MIDDLE_LEFT", "XREF")
    D.text(msp, "CONTACTS:", 305, 186, 1.8, "MIDDLE_LEFT")
    pins = {"A1": 140.0, "S11": 165.0, "S12": 180.0, "S21": 205.0, "S22": 220.0, "S33": 250.0, "S34": 270.0}
    for nm, px in pins.items():
        D.text(msp, nm, px, by1 - 1.5, 1.6, "TOP_CENTER")
    D.text(msp, "A2", 140, by0 + 1.5, 1.6, "BOTTOM_CENTER")
    S.dot(msp, 140, yt)
    S.wire(msp, [(140, yt), (140, by1)])
    S.wire(msp, [(140, by0), (140, yb)])
    S.dot(msp, 140, yb)
    ctx.wire("24V5", "24V5", "-K1:A1", *C_DC)
    ctx.wire("0V", "-K1:A2", "0V", *C_0V)

    # E-stop channels through X6 to -S0 (operator station -A10, cable -W10)
    def loop(xa, xb_, ta, tb, term_a, term_b, dev, terms, kind, act, wa, wb, tag=True, ref=None):
        S.wire(msp, [(xa, by1), (xa, 198.9)])
        S.terminal(msp, xa, 200, f"X6:{ta}", side="left")
        S.wire(msp, [(xa, 201.1), (xa, 214)])
        S.contact(msp, xa, 226, kind, dev if tag else "", terms, act=act, ref=ref)
        S.wire(msp, [(xa, 226), (xa, 232), (xb_, 232), (xb_, 201.1)])
        S.terminal(msp, xb_, 200, f"X6:{tb}")
        S.wire(msp, [(xb_, 198.9), (xb_, by1)])
        S.wire_no(msp, wa, xa, 190)
        S.wire_no(msp, wb, xb_, 190)
        ctx.wire(wa, f"-K1:{term_a}", f"-X6:{ta}", *C_DC)
        ctx.wire(wb, f"-X6:{tb}", f"-K1:{term_b}", *C_DC)
        ctx.term("X6", str(ta), "-", f"-K1:{term_a}", f"{dev}:{terms[1]}", "-W10", wa)
        ctx.term("X6", str(tb), "-", f"-K1:{term_b}", f"{dev}:{terms[0]}", "-W10", wb)

    loop(165, 180, 1, 2, "S11", "S12", "-S0", ("11", "12"), "NC", "mushroom", "404", "405")
    loop(205, 220, 3, 4, "S21", "S22", "-S0", ("21", "22"), "NC", None, "406", "407", tag=False)
    msp.add_line((166.4, 220.1), (206.4, 220.1), dxfattribs={"layer": "DASH"})
    ctx.place("-S0", "main", "11-12, 21-22", 165)
    D.text(msp, "E-STOP (A10)", 160, 238, 1.8, "MIDDLE_CENTER")
    # reset loop: S33 -> X6:5 -> S4 -> X6:6 -> KM1 21-22 (EDM) -> S34
    xa, xr = 250.0, 270.0
    S.wire(msp, [(xa, by1), (xa, 198.9)])
    S.terminal(msp, xa, 200, "X6:5", side="left")
    S.wire(msp, [(xa, 201.1), (xa, 214)])
    S.contact(msp, xa, 226, "NO", "-S4", ("13", "14"), act="push")
    S.wire(msp, [(xa, 226), (xa, 240), (xr, 240), (xr, 237.1)])
    S.terminal(msp, xr, 236, "X6:6")
    S.wire(msp, [(xr, 234.9), (xr, 230)])
    S.wire_no(msp, "409", xr, 232.4, h=1.4)
    S.contact(msp, xr, 230, "NC", "-KM1", ("21", "22"), ref=ctx.ref("-KM1", "coil"), tag_side="right")
    ctx.place("-KM1", "contact", "21-22", xr)
    S.wire(msp, [(xr, 218), (xr, by1)])
    D.text(msp, "RESET (A10)", 245, 238, 1.8, "MIDDLE_RIGHT")
    D.text(msp, "EDM", xr + 4.5, 215, 1.6, "MIDDLE_LEFT")
    for w, f_, t_ in (("408", "-K1:S33", "-X6:5"), ("409", "-X6:6", "-KM1:21"), ("410", "-KM1:22", "-K1:S34")):
        ctx.wire(w, f_, t_, *C_DC)
    ctx.term("X6", "5", "-", "-K1:S33", "-S4:13", "-W10", "408")
    ctx.term("X6", "6", "-", "-KM1:21", "-S4:14", "-W10", "409")
    S.wire_no(msp, "408", xa, 190)
    S.wire_no(msp, "410", xr, 190)
    ctx.place("-S4", "main", "13-14", xa)

    S.box(msp, 20, 120, 400, 140, layer="FRAME")
    notes(msp, 24, 137, [
        "CONCEPT ONLY - NOT SAFETY-RATED. Safety relay type, category / PL and component selection come from a risk assessment",
        "and an ISO 13849-1 design with ISO 13849-2 validation, none of which exist for this cell. Guard door -B1 would join the safety",
        "function on a real machine; here it is a standard PLC input as in the simulator.",
    ], h=2.0, gap=1.6)
    notes(msp, 20, 112, [
        "1. -S0 opens both channels; -K1 drops 13-14 (-KM1, VFD input power), 23-24 (pusher valve -Y1, /7) and 33-34 (status to PLC, /6).",
        "2. Restart needs -S0 released AND -S4 pressed with -KM1 dropped out (21-22 closed): external device monitoring (EDM).",
        "3. The PLC reset (-S3, HMI) only re-arms the sequence after -K1 is reset; it cannot energise -KM1 by itself.",
        "4. -F20 95-96 is in series with the -KM1 coil, so an overload removes drive power without the PLC (as in the cell model).",
        "5. Terminal designations of -K1 are generic; use those of the selected relay.",
    ])
    return doc


# ====================================================================== 5 coupler
def sheet_coupler(ctx: Ctx):
    doc, msp = page(ctx, 5)
    rail(ctx, msp, "24V1", 262, 22, 200)
    rail(ctx, msp, "0V", 256, 22, 200)
    x0, y0, y1 = 40.0, 190.0, 240.0
    mods = [("-A1", 50, "COUPLER"), ("-A2", 15, "DI16"), ("-A3", 15, "DO8"), ("-A4", 15, "AI4"),
            ("-A5", 15, "AO2"), ("-A1E", 10, "END")]
    xx = x0
    for tag, w, sub in mods:
        S.box(msp, xx, y0, xx + w, y1)
        if w >= 30:
            D.text(msp, tag, xx + w / 2, 222, 2.6, "MIDDLE_CENTER")
            D.text(msp, "MODBUS TCP", xx + w / 2, 216, 1.8, "MIDDLE_CENTER")
            D.text(msp, "BUS COUPLER", xx + w / 2, 212.5, 1.8, "MIDDLE_CENTER")
        else:
            D.text(msp, f"{tag} {sub}", xx + w / 2, 215, 2.0, "MIDDLE_CENTER", rot=90)
            if tag in IO_SHEETS:
                D.text(msp, f"/{IO_SHEETS[tag]}", xx + w / 2, y0 - 3, 1.8, "TOP_CENTER", "XREF")
        if tag != "-A1E":
            ctx.place(tag, "rack", "", xx + 1)
        xx += w
    for xp, pot in ((45.0, "24V1"), (52.0, "0V")):
        S.dot(msp, xp, 262 if pot == "24V1" else 256)
        S.wire(msp, [(xp, 262 if pot == "24V1" else 256), (xp, y1)])
    ctx.wire("24V1", "24V1", "-A1:24V", *C_DC)
    ctx.wire("0V", "-A1:0V", "0V", *C_0V)
    D.text(msp, "24V", 45, y1 - 1.5, 1.5, "TOP_CENTER")
    D.text(msp, "0V", 52, y1 - 1.5, 1.5, "TOP_CENTER")
    # network
    S.wire(msp, [(65, y0), (65, 175), (240, 175)])
    D.text(msp, "X1 ETH", 66, y0 - 2, 1.6, "TOP_LEFT")
    S.box(msp, 240, 165, 290, 185, "-A7", "ETHERNET SWITCH")
    S.dot(msp, 245, 262)
    S.wire(msp, [(245, 262), (245, 185)])
    S.wire(msp, [(200, 262), (245, 262)])
    ctx.wire("24V1", "24V1", "-A7:24V", *C_DC)
    S.wire(msp, [(290, 175), (330, 175), (330, 200)])
    S.box(msp, 305, 200, 400, 225, "PLC HOST (SOFT PLC)", "OpenPLC v3, Modbus TCP master, 10 ms poll")
    S.wire(msp, [(290, 170), (340, 170), (340, 150)])
    S.box(msp, 305, 130, 400, 150, "HMI", "FastAPI web HMI (Modbus TCP to the PLC)")
    D.text(msp, "-W40  CAT 6 / -X0", 300, 177, 1.8, "BOTTOM_LEFT")

    D.text(msp, "PROCESS IMAGE OF THE REMOTE I/O NODE (Modbus TCP server)", 20, 150, 2.4, "BOTTOM_LEFT")
    S.table(msp, 20, 146, [("MODBUS TABLE", 38), ("SIZE", 14), ("PLC ADDRESSES", 50), ("CARD", 30)], [
        ["discrete inputs 0..15", "16", "%IX100.0 .. %IX101.7", "-A2 DI16  /6"],
        ["coils 0..7", "8", "%QX100.0 .. %QX100.7", "-A3 DO8  /7"],
        ["input registers 0..1", "2", "%IW100 .. %IW101", "-A4 AI4 ch 0..1  /8"],
        ["input registers 2..3", "2", "%IW102 .. %IW103", "node words, below"],
        ["holding register 0", "1", "%QW100", "-A5 AO2 ch 0  /9"],
        ["holding register 1", "1", "%QW101", "node word, below"],
    ], h=4.6, text_h=1.9)
    D.text(msp, "NODE PROCESS-DATA WORDS (NOT WIRED, NO TERMINAL)", 20, 106, 2.2, "BOTTOM_LEFT")
    y = 101.0
    for p in P.IO:
        if p.card is None:
            D.text(msp, io_text(p), 24, y, 2.0, "MIDDLE_LEFT", "IO")
            D.text(msp, p.short, 90, y, 1.8, "MIDDLE_LEFT")
            ctx.place(p.plc_var, "io", "", 24)
            y -= 5.0
    notes(msp, 20, 80, [
        "1. -A1 is the remote I/O coupler role that the plant simulator plays in the cell: the PLC polls it every 10 ms",
        "   and maps its tables into the PLC image (cell/iomap.py). The latency test words and the heartbeat are",
        "   words generated inside the node for latency tests and the I/O watchdog; they have no field wiring.",
        "2. Card order on the rail follows the Modbus table order so channel n of each card = table index n.",
    ])
    return doc


# ====================================================================== 6 DI
def sheet_di(ctx: Ctx):
    doc, msp = page(ctx, 6)
    card = P.CARD_BY_TAG["-A2"]
    pts = {p.channel: p for p in P.IO if p.card == card.tag}
    rail(ctx, msp, "24V2", 262, 22, 396)
    rail(ctx, msp, "0V", 256, 22, 396)
    cy0, cy1 = 166.0, 188.0
    S.box(msp, 22, cy0, 396, cy1)
    D.text(msp, f"{card.tag}  {card.desc}  -  L+ 24V1 / M 0V {ctx.ref('-A1', 'rack')}", 24, cy0 + 2.2, 1.8,
           "BOTTOM_LEFT")
    ctx.place("-A2", "card", "", 24)
    for ch in range(card.channels):
        x = 32.0 + ch * 23.4
        D.text(msp, f"DI{ch}", x, cy1 - 1.5, 1.6, "TOP_CENTER")
        p = pts.get(ch)
        tno = f"X3:{ch + 1}"
        if p is None:
            D.text(msp, "SPARE", x, 205, 1.8, "MIDDLE_CENTER", rot=90)
            S.terminal(msp, x, 216)
            D.text(msp, tno, x + 1.6, 213, 1.5, "TOP_LEFT")
            ctx.term("X3", str(ch + 1), "1 signal", f"-A2:DI{ch}", "spare", "-", "-", "")
            continue
        w = wire_of(p)
        if p.location == "field":
            if p.kind == "PNP":
                S.wire(msp, [(x - 2.5, 248), (x - 2.5, 251.9)])
                S.terminal(msp, x - 2.5, 253)
                S.wire(msp, [(x - 2.5, 254.1), (x - 2.5, 262)])
                S.dot(msp, x - 2.5, 262)
                S.wire(msp, [(x + 2.5, 248), (x + 2.5, 251.9)])
                S.terminal(msp, x + 2.5, 253)
                S.wire(msp, [(x + 2.5, 254.1), (x + 2.5, 256)])
                S.dot(msp, x + 2.5, 256)
                S.sensor_pnp(msp, x, 248, p.device)
                ybot = 236.0
                ctx.term("X3", str(ch + 1), "2 +24V", "24V2", f"{p.device}:BN", p.cable, "24V2")
                ctx.term("X3", str(ch + 1), "3 0V", "0V", f"{p.device}:BU", p.cable, "0V")
                ctx.wire("24V2", "24V2", f"-X3:{ch + 1}.2", *C_DC)
                ctx.wire("0V", "0V", f"-X3:{ch + 1}.3", *C_0V)
                sig_out = f"{p.device}:BK"
            else:
                act = {"-S1": "push", "-S2": "push", "-S3": "push", "-B1": "pos", "-B2": "pressure"}[p.device]
                t_in, t_out = p.device_terms.split("-")
                S.dot(msp, x, 262)
                S.wire(msp, [(x, 262), (x, 251.9)])
                S.terminal(msp, x, 250.8)
                S.wire(msp, [(x, 249.7), (x, 248)])
                ybot = S.contact(msp, x, 248, p.kind, p.device, (t_in, t_out), act=act)
                ctx.term("X3", str(ch + 1), "2 +24V", "24V2", f"{p.device}:{t_in}", p.cable, "24V2")
                ctx.wire("24V2", "24V2", f"-X3:{ch + 1}.2", *C_DC)
                sig_out = f"{p.device}:{t_out}"
            S.wire(msp, [(x, ybot), (x, 217.1)])
            S.terminal(msp, x, 216)
            D.text(msp, tno, x + 1.6, 213, 1.5, "TOP_LEFT")
            S.wire(msp, [(x, 214.9), (x, cy1)])
            ctx.term("X3", str(ch + 1), "1 signal", f"-A2:DI{ch}", sig_out, p.cable, w, p.plc_var)
            ctx.wire(w, f"-X3:{ch + 1}.1", f"-A2:DI{ch}", *C_DC)
        else:  # inside the panel
            if p.device == "-F20":
                S.wire(msp, [(x, 236), (x, cy1)])
                msp.add_lwpolyline([(x - 1.5, 239), (x, 236), (x + 1.5, 239)], close=True, dxfattribs={"layer": "WIRE"})
                D.text(msp, "-F20:96", x, 241, 1.6, "BOTTOM_CENTER", rot=0)
                D.text(msp, ctx.ref("-F20", "contact"), x, 245, 1.6, "BOTTOM_CENTER", "XREF")
                ctx.wire(w, "-F20:96", f"-A2:DI{ch}", *C_DC)
            else:
                t_in, t_out = ("33", "34") if p.device == "-K1" else ("RO1C", "RO1A")
                S.dot(msp, x, 262)
                S.wire(msp, [(x, 262), (x, 248)])
                role = "contact" if p.device == "-K1" else "ctrl"
                ybot = S.contact(msp, x, 248, "NO", p.device, (t_in, t_out),
                                 ref=ctx.ref(p.device, "main"))
                ctx.place(p.device, role, f"{t_in}-{t_out}", x)
                S.wire(msp, [(x, ybot), (x, cy1)])
                ctx.wire(w, f"{p.device}:{t_out}", f"-A2:DI{ch}", *C_DC)
                ctx.wire("24V2", "24V2", f"{p.device}:{t_in}", *C_DC)
            D.text(msp, "INTERNAL", x + 1.6, 213, 1.5, "TOP_LEFT")
        S.wire_no(msp, w, x, 197)
        D.text(msp, io_text(p), x - 1.0, cy0 - 2.0, 1.8, "MIDDLE_RIGHT", "IO", 90)
        D.text(msp, p.short, x + 2.6, cy0 - 2.0, 1.6, "MIDDLE_RIGHT", "TEXT", 90)
        ctx.place(p.plc_var, "io", "", x)
    notes(msp, 20, 112, [
        "1. Field signals land on 3-level sensor terminals X3: level 1 signal, level 2 +24 V (24V2), level 3 0 V.",
        "   PNP sensors: BN = +24 V, BK = switching output, BU = 0 V. Contacts use levels 1 and 2.",
        "2. NC contacts for stop, guard and overload: a broken wire reads as the safe state (FALSE).",
        "3. DI2 is the safety relay status (-K1 33-34), DI11 the VFD run relay, DI12 the overload chain /4:",
        "   inside the panel, no terminal. DI15 spare (X3:16).",
        "4. Photo-eyes are through-beam pairs on bracket P9-MECH-001; emitters are powered from X7 (/12).",
    ])
    # emitter supply terminals (X7) recorded here, drawn in the cable list
    for i, dev in enumerate(("-B10E", "-B11E", "-B12E", "-B13E")):
        ctx.term("X7", str(i + 1), "1 +24V", "24V2", f"{dev}:BN", "-W24", "24V2")
        ctx.term("X7", str(i + 1), "2 0V", "0V", f"{dev}:BU", "-W24", "0V")
        ctx.wire("24V2", "24V2", f"-X7:{i + 1}.1", *C_DC)
        ctx.wire("0V", "0V", f"-X7:{i + 1}.2", *C_0V)
    return doc


# ====================================================================== 7 DO
def sheet_do(ctx: Ctx):
    doc, msp = page(ctx, 7)
    card = P.CARD_BY_TAG["-A3"]
    pts = {p.channel: p for p in P.IO if p.card == card.tag}
    rail(ctx, msp, "24V3", 266, 22, 60)
    S.wire(msp, [(40, 266), (40, 258)])
    S.dot(msp, 40, 266)
    D.text(msp, "L+", 41.5, 256, 1.6, "TOP_LEFT")
    ctx.wire("24V3", "24V3", "-A3:L+", *C_DC)
    rail(ctx, msp, "0V", 120, 22, 396)
    cy0, cy1 = 238.0, 258.0
    S.box(msp, 22, cy0, 396, cy1)
    D.text(msp, f"{card.tag}  {card.desc}  -  output supply L+ 24V3, M 0V {ctx.ref('-A1', 'rack')}", 60, cy1 - 2.5,
           1.8, "TOP_LEFT")
    ctx.place("-A3", "card", "", 60)
    for ch in range(card.channels):
        x = 50.0 + ch * 45.0
        D.text(msp, f"DO{ch}", x, cy0 + 1.5, 1.6, "BOTTOM_CENTER")
        p = pts.get(ch)
        if p is None:
            D.text(msp, "SPARE", x, 215, 1.8, "MIDDLE_CENTER", rot=90)
            S.terminal(msp, x, 195, f"X4:{ch + 1}")
            ctx.term("X4", str(ch + 1), "1 output", f"-A3:DO{ch}", "spare", "-", "-", "")
            continue
        w = wire_of(p)
        D.text(msp, io_text(p), x + 1.5, cy0 - 3.0, 1.8, "MIDDLE_LEFT", "IO")
        D.text(msp, f"{p.device} {p.short}", x + 1.5, cy0 - 6.0, 1.6, "MIDDLE_LEFT")
        ctx.place(p.plc_var, "io", "", x)
        # above the -K1 23-24 contact on the pusher valve channel, mid-wire elsewhere
        S.wire_no(msp, w, x, 233 if p.device == "-Y1" else 222)
        if p.location == "panel":  # VFD run input
            S.wire(msp, [(x, cy0), (x, 205)])
            S.box(msp, x - 8, 190, x + 8, 205, "-U1", "DI1 RUN")
            D.text(msp, ctx.ref("-U1", "main"), x, 187, 1.6, "TOP_CENTER", "XREF")
            ctx.place("-U1", "ctrl", "DI1 (run)", x)
            ctx.wire(w, f"-A3:DO{ch}", "-U1:DI1", *C_DC)
            D.text(msp, "INTERNAL", x + 1.6, 210, 1.5, "MIDDLE_LEFT")
            continue
        top = cy0
        if p.device == "-Y1":  # pusher valve through the safety relay
            S.wire(msp, [(x, cy0), (x, 228)])
            S.contact(msp, x, 228, "NO", "-K1", ("23", "24"), ref=ctx.ref("-K1", "main"))
            ctx.place("-K1", "contact", "23-24", x)
            ctx.wire(w, f"-A3:DO{ch}", "-K1:23", *C_DC)
            ctx.wire("701", "-K1:24", f"-X4:{ch + 1}.1", *C_DC)
            S.wire_no(msp, "701", x, 205)
            top = 216.0
            inside = "-K1:24"
            wt = "701"
        else:
            ctx.wire(w, f"-A3:DO{ch}", f"-X4:{ch + 1}.1", *C_DC)
            inside, wt = f"-A3:DO{ch}", w
        S.wire(msp, [(x, top), (x, 196.1)])
        S.terminal(msp, x, 195, f"X4:{ch + 1}")
        S.wire(msp, [(x, 193.9), (x, 186)])
        if p.kind == "coil":
            S.coil(msp, x, 186, p.device)
        else:
            S.lamp(msp, x, 186, p.device, horn=(p.device == "-P2"))
        load_term = "A1" if p.kind == "coil" else p.device_terms
        ctx.term("X4", str(ch + 1), "1 output", inside, f"{p.device}:{load_term}", p.cable, wt, p.plc_var)
        S.wire(msp, [(x, 174), (x, 161.1)])
        S.terminal(msp, x, 160, f"X4:{ch + 1}.2")
        S.wire(msp, [(x, 158.9), (x, 120)])
        S.dot(msp, x, 120)
        ret = "A2" if p.kind == "coil" else "COM"
        ctx.term("X4", str(ch + 1), "2 0V", "0V", f"{p.device}:{ret}", p.cable, "0V")
        ctx.wire("0V", f"-X4:{ch + 1}.2", "0V", *C_0V)
    notes(msp, 20, 110, [
        "1. Sourcing outputs; each load returns to 0 V on level 2 of its own X4 terminal (stack light -P1: one",
        "   return core per segment in -W22).",
        "2. DO1 (pusher valve) passes through safety contact -K1 23-24: E-stop removes valve power whatever",
        "   the PLC commands (as in the cell model). DO0 drives the VFD run input inside the panel; VFD input",
        "   power itself is switched by -KM1 (/2, /4).",
        "3. Coil loads (-Y1, -Y2) need a suppression diode if the selected output card has no internal clamp.",
        "4. DO7 spare (X4:8). X4:1 is not used: DO0 is internal.",
    ])
    return doc


# ====================================================================== 8 AI
def sheet_ai(ctx: Ctx):
    doc, msp = page(ctx, 8)
    card = P.CARD_BY_TAG["-A4"]
    pts = {p.channel: p for p in P.IO if p.card == card.tag}
    rail(ctx, msp, "24V4", 262, 22, 396)
    rail(ctx, msp, "0V", 256, 22, 396)
    cy0, cy1 = 150.0, 172.0
    S.box(msp, 22, cy0, 396, cy1)
    D.text(msp, f"{card.tag}  {card.desc}  -  L+ 24V1 / M 0V {ctx.ref('-A1', 'rack')}", 24, cy0 + 2.2, 1.8,
           "BOTTOM_LEFT")
    ctx.place("-A4", "card", "", 24)
    for ch in range(card.channels):
        x = 60.0 + ch * 85.0
        D.text(msp, f"AI{ch}+", x, cy1 - 1.5, 1.6, "TOP_CENTER")
        D.text(msp, f"M{ch}", x + 12, cy1 - 1.5, 1.6, "TOP_CENTER")
        p = pts.get(ch)
        tno = ch + 1
        if p is None:
            D.text(msp, "SPARE", x, 200, 1.8, "MIDDLE_CENTER", rot=90)
            ctx.term("X5", str(tno), "1 signal", f"-A4:AI{ch}+", "spare", "-", "-", "")
            continue
        w = wire_of(p)
        # transmitter, 4-wire, supplied from 24V4
        S.box(msp, x - 6, 222, x + 18, 242, p.device, "4-20 mA TX")
        for xx, yr, lv, nm in ((x - 3, 262, "2 +24V", "+24V"), (x + 15, 256, "3 0V", "0V")):
            S.wire(msp, [(xx, 242), (xx, 246.9)])
            S.terminal(msp, xx, 248)
            S.wire(msp, [(xx, 249.1), (xx, yr)])
            S.dot(msp, xx, yr)
            D.text(msp, nm, xx + 1, 243.5, 1.4, "BOTTOM_LEFT")
            pot = "24V4" if nm == "+24V" else "0V"
            ctx.term("X5", str(tno), lv, pot, f"{p.device}:{'L+' if nm == '+24V' else 'M'}", p.cable, pot)
            ctx.wire(pot, pot, f"-X5:{tno}.{lv[0]}", *(C_DC if pot == "24V4" else C_0V))
        D.text(msp, "OUT+", x + 1, 223.5, 1.4, "BOTTOM_LEFT")
        D.text(msp, "OUT-", x + 13, 223.5, 1.4, "BOTTOM_LEFT")
        S.wire(msp, [(x, 222), (x, 206.1)])
        S.terminal(msp, x, 205)
        D.text(msp, f"X5:{tno}", x + 1.6, 202, 1.5, "TOP_LEFT")
        S.wire(msp, [(x, 203.9), (x, cy1)])
        S.wire(msp, [(x + 12, 222), (x + 12, 206.1)])
        S.terminal(msp, x + 12, 205)
        D.text(msp, f"X5:{tno}.3", x + 13.6, 202, 1.5, "TOP_LEFT")
        S.wire(msp, [(x + 12, 203.9), (x + 12, cy1)])
        msp.add_ellipse((x + 6, 214), (10, 0), ratio=0.3, dxfattribs={"layer": "DASH"})
        D.text(msp, f"{p.cable} SHIELD", x + 18, 214, 1.5, "MIDDLE_LEFT")
        S.wire_no(msp, w, x, 188)
        S.wire_no(msp, f"{w}M", x + 12, 188)
        ctx.term("X5", str(tno), "1 signal", f"-A4:AI{ch}+", f"{p.device}:OUT+", p.cable, w, p.plc_var)
        ctx.wire(w, f"-X5:{tno}.1", f"-A4:AI{ch}+", *C_AN)
        ctx.wire(f"{w}M", f"-X5:{tno}.3", f"-A4:M{ch}", *C_AN)
        D.text(msp, io_text(p), x, cy0 - 3.0, 1.9, "MIDDLE_LEFT", "IO")
        D.text(msp, p.short, x, cy0 - 6.5, 1.6, "MIDDLE_LEFT")
        ctx.place(p.plc_var, "io", "", x)
    notes(msp, 20, 125, [
        "1. 4-wire transmitters powered from 24V4 through the 3-level terminal X5 (level 2 +24 V, level 3 0 V);",
        "   OUT- returns to the card's channel reference M. Shield of -W30 / -W31 to the EMC clamp at panel entry.",
        "2. 4000..20000 uA = 0..2000 g (weight) and 0..1000 mm/s (speed); below 3.6 mA or above 21 mA the PLC",
        "   flags a signal fault (NAMUR NE43 limits in FB_ScaleAI).",
        "3. AI2 and AI3 spare (X5:3, X5:4).",
    ])
    return doc


# ====================================================================== 9 AO
def sheet_ao(ctx: Ctx):
    doc, msp = page(ctx, 9)
    card = P.CARD_BY_TAG["-A5"]
    pts = {p.channel: p for p in P.IO if p.card == card.tag}
    cy0, cy1 = 220.0, 242.0
    S.box(msp, 22, cy0, 300, cy1)
    D.text(msp, f"{card.tag}  {card.desc}  -  L+ 24V1 / M 0V {ctx.ref('-A1', 'rack')}", 24, cy1 - 2.2, 1.8, "TOP_LEFT")
    ctx.place("-A5", "card", "", 24)
    for ch in range(card.channels):
        x = 80.0 + ch * 120.0
        D.text(msp, f"AO{ch}", x, cy0 + 1.5, 1.6, "BOTTOM_CENTER")
        D.text(msp, f"M{ch}", x + 12, cy0 + 1.5, 1.6, "BOTTOM_CENTER")
        p = pts.get(ch)
        if p is None:
            D.text(msp, "SPARE", x, 195, 1.8, "MIDDLE_CENTER", rot=90)
            continue
        w = wire_of(p)
        S.wire(msp, [(x, cy0), (x, 170)])
        S.wire(msp, [(x + 12, cy0), (x + 12, 170)])
        msp.add_ellipse((x + 6, 195), (10, 0), ratio=0.3, dxfattribs={"layer": "DASH"})
        D.text(msp, "SHIELDED PAIR, SHIELD TO 0 V AT THE CARD END", x + 18, 195, 1.6, "MIDDLE_LEFT")
        S.box(msp, x - 8, 150, x + 20, 170, "-U1", "AI1 0-10 V / GND")
        D.text(msp, ctx.ref("-U1", "main"), x + 6, 147, 1.6, "TOP_CENTER", "XREF")
        ctx.place("-U1", "ctrl", "AI1 (speed ref)", x)
        S.wire_no(msp, w, x, 205)
        S.wire_no(msp, f"{w}M", x + 12, 205)
        ctx.wire(w, f"-A5:AO{ch}", "-U1:AI1", *C_AN)
        ctx.wire(f"{w}M", f"-A5:M{ch}", "-U1:GND", *C_AN)
        D.text(msp, io_text(p), x + 25, 165, 1.9, "MIDDLE_LEFT", "IO")
        D.text(msp, f"{p.short}, INTERNAL", x + 25, 161, 1.6, "MIDDLE_LEFT")
        ctx.place(p.plc_var, "io", "", x)
    notes(msp, 20, 125, [
        "1. 0..10000 mV = 0..100 % drive speed reference. The VFD's own ramp and min / max frequency apply on top.",
        "2. AO1 spare. Both ends inside the panel: no terminal, short shielded pair in the duct away from motor leads.",
    ])
    return doc


# ====================================================================== 10 terminal plan
def sheet_terminals(ctx: Ctx):
    doc, msp = page(ctx, 10)
    order = {"X1": 1, "X2": 2, "X3": 3, "X4": 4, "X5": 5, "X6": 6, "X7": 7}
    rows = sorted(ctx.terminals, key=lambda t: (order[t["strip"]], int(t["no"]), t["level"]))
    cols = [("TERM", 13), ("LEVEL", 13), ("INSIDE", 25), ("WIRE", 13), ("OUTSIDE", 25), ("CABLE", 11),
            ("TAG", 22), ("SH", 6)]
    data = [[f"{t['strip']}:{t['no']}", t["level"], t["inside"], t["wire"], t["outside"], t["cable"], t["tag"],
             str(t["sheet"])] for t in rows]
    per = 62
    for k in range(0, len(data), per):
        x = 12 + (k // per) * 136
        if x > 300:
            raise ValueError("terminal plan does not fit on one sheet")
        S.table(msp, x, 284, cols, data[k:k + per], h=3.6, text_h=1.5)
    return doc


# ====================================================================== 11 wire list
def sheet_wires(ctx: Ctx):
    doc, msp = page(ctx, 11)
    cols = [("WIRE", 15), ("FROM", 36), ("TO", 38), ("COL", 11), ("SIZE", 27), ("SH", 6)]
    data = [[w["wire"], w["frm"], w["to"], w["colour"], w["size"], str(w["sheet"])] for w in ctx.wires]
    per = 62
    for k in range(0, len(data), per):
        x = 12 + (k // per) * 137
        if x > 300:
            raise ValueError(f"wire list does not fit on one sheet ({len(data)} rows)")
        S.table(msp, x, 284, cols, data[k:k + per], h=3.6, text_h=1.5)
    return doc


# ====================================================================== 12 cable list
def sheet_cables(ctx: Ctx):
    doc, msp = page(ctx, 12)
    S.table(msp, 15, 280, [("CABLE", 14), ("FROM", 24), ("TO", 46), ("DESCRIPTION", 82), ("CORES", 52)],
            [[c.tag, c.frm, c.to, c.desc, c.cores] for c in P.CABLES], h=4.4, text_h=1.8)
    D.text(msp, "-W10 CORE ASSIGNMENT (OPERATOR STATION -A10)", 15, 180, 2.2, "BOTTOM_LEFT")
    w10 = [t for t in ctx.terminals if t["cable"] == "-W10"]
    S.table(msp, 15, 176, [("CORE", 12), ("TERMINAL", 22), ("LEVEL", 18), ("DEVICE", 26), ("WIRE", 16)],
            [[str(i + 1), f"{t['strip']}:{t['no']}", t["level"], t["outside"], t["wire"]] for i, t in enumerate(w10)],
            h=4.0, text_h=1.7)
    D.text(msp, "-X7 EMITTER SUPPLY (THROUGH-BEAM PAIRS)", 140, 180, 2.2, "BOTTOM_LEFT")
    x7 = [t for t in ctx.terminals if t["strip"] == "X7"]
    S.table(msp, 140, 176, [("TERMINAL", 22), ("LEVEL", 18), ("DEVICE", 26), ("POTENTIAL", 20)],
            [[f"X7:{t['no']}", t["level"], t["outside"], t["wire"]] for t in x7], h=4.0, text_h=1.7)
    return doc


# ====================================================================== 13 layout
def sheet_layout(ctx: Ctx):
    from cad.panel import layout as LY
    doc, msp = page(ctx, 13)
    res = LY.place()
    sc = 1 / LY.SCALE_DEN
    ox, oy = 35.0, 62.0

    def T(x, y):
        return (ox + x * sc, oy + y * sc)

    ew, eh = LY.ENCL_W, LY.ENCL_H
    bw, bh = LY.PLATE_W, LY.PLATE_H
    D.rect(msp, *T(-(ew - bw) / 2, -(eh - bh) / 2), *T(bw + (ew - bw) / 2, bh + (eh - bh) / 2), "FRAME")
    D.rect(msp, *T(0, 0), *T(bw, bh), "OUTLINE")
    for d in res["ducts"]:
        D.rect(msp, *T(d[0], d[1]), *T(d[2], d[3]), "THIN")
        msp.add_line(T(d[0], d[1]), T(d[2], d[3]), dxfattribs={"layer": "DASH"})
    for r in res["rails"]:
        D.line(msp, T(r["x0"], r["y"]), T(r["x1"], r["y"]), "OUTLINE")
    for it in res["items"]:
        x0, y0, x1, y1 = it["box"]
        D.rect(msp, *T(x0, y0), *T(x1, y1), "SYMBOL")
        cx, cy = T((x0 + x1) / 2, (y0 + y1) / 2)
        if (x1 - x0) * sc >= 8:
            D.text(msp, it["tag"], cx, cy, 1.8, "MIDDLE_CENTER")
        else:
            D.text(msp, it["tag"], cx, cy, 1.5, "MIDDLE_CENTER", rot=90)
    # dimensions (overall)
    from cad.mech.drawing import dim_lin
    dim_lin(msp, T(0, -(eh - bh) / 2 - 40), T(-(ew - bw) / 2, 0), T(bw + (ew - bw) / 2, 0), text=f"{ew:g} ENCLOSURE")
    dim_lin(msp, T(-(ew - bw) / 2 - 22, 0), T(0, -(eh - bh) / 2), T(0, bh + (eh - bh) / 2), angle=90,
            text=f"{eh:g} ENCLOSURE")
    dim_lin(msp, T(0, -(eh - bh) / 2 - 12), T(0, 0), T(bw, 0), text=f"{bw:g} BACKPLATE")
    D.text(msp, f"BACKPLATE LAYOUT, SCALE 1:{LY.SCALE_DEN} (INDICATIVE)", ox, 272, 2.6, "BOTTOM_LEFT")
    S.table(msp, 210, 270, [("RAIL / ZONE", 30), ("USED mm", 18), ("USABLE mm", 20), ("FILL %", 14), ("ITEMS", 108)],
            [[r["name"], f"{r['used']:.0f}", f"{r['usable']:.0f}", f"{r['fill_pct']:.0f}", ", ".join(r["tags"])]
             for r in res["rails"]], h=5.0, text_h=1.7)
    notes(msp, 210, 238, [
        f"1. Enclosure {LY.ENCL_W:.0f} W x {LY.ENCL_H:.0f} H mm, backplate {LY.PLATE_W:.0f} x {LY.PLATE_H:.0f} mm: ASSUMED sizes.",
        "2. Device footprints are ASSUMED placeholders from the BOM (sheet 14); replace them with",
        "   datasheet dimensions after part selection and re-run cad/panel/build.py.",
        f"3. Rails 35 mm DIN; slotted duct {LY.DUCT_V:.0f} mm wide (vertical) and {LY.DUCT_H:.0f} mm high (horizontal).",
        f"4. Target: rail fill <= {LY.MAX_FILL_PCT:.0f} % to leave spare space (practice, not a code requirement).",
        "5. Power (rail 1, VFD) is kept above the I/O and analog wiring; motor cable -W2 and the",
        "   analog cables -W30 / -W31 enter through separate glands with EMC shield clamps.",
        "6. Field cables enter at the bottom and land on the terminal rail (rail 4).",
        f"7. Layout check: {'PASS' if res['ok'] else 'FAIL'} (fit in zone, no overlap, fill limit) - cad/panel/out/panel_check.json",
    ])
    return doc


# ====================================================================== 14 BOM
def sheet_bom(ctx: Ctx):
    doc, msp = page(ctx, 14)
    rows = [[str(i + 1), it.tag, str(it.qty), it.category, it.desc, it.location] for i, it in enumerate(P.BOM)]
    S.table(msp, 12, 284, [("POS", 9), ("TAG", 22), ("QTY", 9), ("CATEGORY", 26), ("DESCRIPTION", 170), ("LOCATION", 22)],
            rows, h=4.3, text_h=1.75)
    notes(msp, 12, 64, [
        "Generic descriptions only. No manufacturer part numbers are given: selection follows the load, short-circuit and",
        "safety calculations, which are not part of this concept. Quantities are from the drawing set.",
    ])
    return doc


ALL = [sheet_cover, sheet_ac, sheet_dc, sheet_safety, sheet_coupler, sheet_di, sheet_do, sheet_ai, sheet_ao,
       sheet_terminals, sheet_wires, sheet_cables, sheet_layout, sheet_bom]


def draw_all(prev: dict | None = None) -> tuple[Ctx, list]:
    ctx = Ctx(prev=prev or {})
    docs = [(fn.__name__.replace("sheet_", ""), fn(ctx)) for fn in ALL]
    return ctx, docs
