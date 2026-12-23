"""ISA-5.1-style P&ID symbols drawn for this drawing set.

Instrument bubbles and the interlock diamond are DXF blocks with attributes
(FUNC = function letters, LOOP = loop number + suffix, ID = interlock number), so
the consistency check can read every tag back out of the finished drawing.
"""

from __future__ import annotations

import math

from . import cad
from .cad import MID, ML

R = 6.0  # bubble radius, mm
TXT = 2.7

# location -> block name. Meaning (see the legend sheet):
#   local : discrete instrument, plant mounted (plain circle)
#   aux   : discrete instrument, local panel / station, operator accessible (double line)
#   panel : discrete instrument inside a panel, not operator accessible (double dashed line)
#   plc   : PLC function, displayed and operated on the HMI (square, diamond, single line)
BLOCKS = {"local": "BUB_LOCAL", "aux": "BUB_AUX", "panel": "BUB_PANEL", "plc": "BUB_PLC",
          "primary": "BUB_PRIMARY", "dcs": "BUB_DCS", "computer": "BUB_COMP"}


def _attdefs(blk, y_func=2.5, y_loop=-2.6):
    a = blk.add_attdef("FUNC", (0, y_func), dxfattribs={"height": TXT, "style": "CW", "layer": "INSTR"})
    a.set_placement((0, y_func), align=MID)
    b = blk.add_attdef("LOOP", (0, y_loop), dxfattribs={"height": TXT * 0.92, "style": "CW", "layer": "INSTR"})
    b.set_placement((0, y_loop), align=MID)


def make_blocks(doc):
    L = {"layer": "INSTR"}
    # plant mounted
    b = doc.blocks.new("BUB_LOCAL")
    b.add_circle((0, 0), R, dxfattribs=L)
    _attdefs(b)
    # primary location, accessible (central control room panel) - legend only
    b = doc.blocks.new("BUB_PRIMARY")
    b.add_circle((0, 0), R, dxfattribs=L)
    b.add_line((-R, 0), (R, 0), dxfattribs=L)
    _attdefs(b)
    # auxiliary location, accessible (local control station)
    b = doc.blocks.new("BUB_AUX")
    b.add_circle((0, 0), R, dxfattribs=L)
    for dy in (0.6, -0.6):
        hx = math.sqrt(R * R - dy * dy)
        b.add_line((-hx, dy), (hx, dy), dxfattribs=L)
    _attdefs(b)
    # auxiliary location, not accessible (inside a panel)
    b = doc.blocks.new("BUB_PANEL")
    b.add_circle((0, 0), R, dxfattribs=L)
    for dy in (0.6, -0.6):
        hx = math.sqrt(R * R - dy * dy)
        n = 6
        for i in range(n):
            if i % 2 == 0:
                x0 = -hx + 2 * hx * i / n
                b.add_line((x0, dy), (x0 + 2 * hx / n, dy), dxfattribs=L)
    _attdefs(b)
    # shared display / shared control (DCS) - legend only
    b = doc.blocks.new("BUB_DCS")
    b.add_lwpolyline([(-R, -R), (R, -R), (R, R), (-R, R)], close=True, dxfattribs=L)
    b.add_circle((0, 0), R, dxfattribs=L)
    b.add_line((-R, 0), (R, 0), dxfattribs=L)
    _attdefs(b)
    # computer function - legend only
    b = doc.blocks.new("BUB_COMP")
    b.add_lwpolyline([(R * math.cos(math.radians(a)), R * math.sin(math.radians(a)))
                      for a in range(0, 360, 60)], close=True, dxfattribs=L)
    b.add_line((-R, 0), (R, 0), dxfattribs=L)
    _attdefs(b)
    # PLC function, operator accessible on the HMI
    b = doc.blocks.new("BUB_PLC")
    b.add_lwpolyline([(-R, -R), (R, -R), (R, R), (-R, R)], close=True, dxfattribs=L)
    b.add_lwpolyline([(0, -R), (R, 0), (0, R), (-R, 0)], close=True, dxfattribs=L)
    b.add_line((-R, 0), (R, 0), dxfattribs=L)
    _attdefs(b, y_func=2.1, y_loop=-2.3)
    # interlock diamond
    b = doc.blocks.new("ILK")
    d = 7.0
    b.add_lwpolyline([(0, -d), (d, 0), (0, d), (-d, 0)], close=True, dxfattribs={"layer": "ILK"})
    t = b.add_text("I", height=3.4, dxfattribs={"layer": "ILK", "style": "CW"})
    t.set_placement((0, 1.3), align=MID)
    a = b.add_attdef("ID", (0, -2.4), dxfattribs={"height": 2.4, "style": "CW", "layer": "ILK"})
    a.set_placement((0, -2.4), align=MID)


def bubble(msp, tag: str, x: float, y: float, loc: str, layer: str = "INSTR"):
    """Instrument bubble. The legend sheet draws its examples on layer LEGEND, which
    the consistency check ignores."""
    from .model import split_tag
    func, loop, suf = split_tag(tag)
    ref = msp.add_blockref(BLOCKS[loc], (x, y), dxfattribs={"layer": layer})
    ref.add_auto_attribs({"FUNC": func, "LOOP": loop + suf})
    return ref


def interlock(msp, iid: str, x: float, y: float, layer: str = "ILK"):
    ref = msp.add_blockref("ILK", (x, y), dxfattribs={"layer": layer})
    ref.add_auto_attribs({"ID": iid.split("-")[1]})
    return ref


# ------------------------------------------------------------------ lines

def _segments(pts):
    for a, b in zip(pts[:-1], pts[1:]):
        yield a, b


def _along(a, b, step, start=None):
    dx, dy = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(dx, dy)
    if ln < 1e-9:
        return
    ux, uy = dx / ln, dy / ln
    s = start if start is not None else step / 2
    while s < ln - 1.0:
        yield a[0] + ux * s, a[1] + uy * s, ux, uy
        s += step


def arrow(msp, a, b, layer, size=3.0):
    """Arrow head at b, pointing from a to b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(dx, dy) or 1.0
    ux, uy = dx / ln, dy / ln
    px, py = -uy, ux
    base = (b[0] - ux * size, b[1] - uy * size)
    cad.solid(msp, [b, (base[0] + px * size * 0.35, base[1] + py * size * 0.35),
                    (base[0] - px * size * 0.35, base[1] - py * size * 0.35)], layer)


def process(msp, pts, arrow_end=True, layer="PROCESS"):
    cad.pline(msp, pts, layer, lineweight=70)
    if arrow_end:
        arrow(msp, pts[-2], pts[-1], layer, 4.0)


def signal(msp, pts, kind: str, arrow_end=False):
    """kind: elec (electrical, dashed), hard (hardwired safety, dashed), pneu
    (pneumatic, double slashes), data (software / data link, small circles),
    conn (instrument connection to process or mechanical link, thin solid)."""
    if kind in ("elec", "hard"):
        lay = "SIG_ELEC" if kind == "elec" else "SIG_HARD"
        # dashes drawn as segments so every DXF viewer and the renderer agree;
        # electrical = dashed, hardwired safety = long dash and dot
        pattern = [(0.0, 3.0), (4.6, 0.0)] if kind == "elec" else [(0.0, 6.0), (7.6, 8.0), (9.6, 0.0)]
        period = pattern[-1][0]
        for a, b in _segments(pts):
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy)
            if ln < 1e-9:
                continue
            ux, uy = dx / ln, dy / ln
            base = 0.0
            while base < ln:
                for s0, s1 in pattern[:-1]:
                    s, e = base + s0, min(base + s1, ln)
                    if s < ln:
                        cad.line(msp, (a[0] + ux * s, a[1] + uy * s), (a[0] + ux * e, a[1] + uy * e), lay,
                                 lineweight=25)
                base += period
        layer = lay
    elif kind == "pneu":
        layer = "SIG_PNEU"
        cad.pline(msp, pts, layer, lineweight=25)
        for a, b in _segments(pts):
            for x, y, ux, uy in _along(a, b, 16.0):
                for off in (-0.9, 0.9):
                    cx, cy = x + ux * off, y + uy * off
                    # slash at 45 degrees to the line
                    vx, vy = (ux - uy) * 0.7071, (uy + ux) * 0.7071
                    cad.line(msp, (cx - vx * 1.6, cy - vy * 1.6), (cx + vx * 1.6, cy + vy * 1.6), layer)
    elif kind == "data":
        layer = "SIG_DATA"
        cad.pline(msp, pts, layer, lineweight=25)
        for a, b in _segments(pts):
            for x, y, _ux, _uy in _along(a, b, 8.0):
                cad.circle(msp, (x, y), 0.8, layer)
    elif kind == "conn":
        layer = "PROCESS_CONN"
        cad.pline(msp, pts, layer)
    else:
        raise ValueError(kind)
    if arrow_end:
        arrow(msp, pts[-2], pts[-1], layer, 2.5)


# -------------------------------------------------------------- equipment

def eq_tag(msp, tag, x, y, desc=None, h=3.0, align=MID):
    cad.text(msp, tag, x, y, h, "EQUIP_TAG", align)
    if desc:
        cad.text(msp, desc, x, y - h * 1.5, h * 0.75, "TEXT", align)


def conveyor(msp, x0, x1, y, r=5.0):
    cad.circle(msp, (x0, y), r, "EQUIP")
    cad.circle(msp, (x1, y), r, "EQUIP")
    cad.circle(msp, (x0, y), 0.8, "EQUIP")
    cad.circle(msp, (x1, y), 0.8, "EQUIP")
    cad.line(msp, (x0, y + r), (x1, y + r), "EQUIP", lineweight=50)
    cad.line(msp, (x0, y - r), (x1, y - r), "EQUIP", lineweight=50)


def motor(msp, x, y, r=7.0):
    cad.circle(msp, (x, y), r, "EQUIP")
    cad.text(msp, "M", x, y, 4.5, "EQUIP", MID)


def box(msp, x, y, w, h, label, th=3.0, layer="EQUIP"):
    """Equipment box; the label is the equipment tag (layer EQUIP_TAG)."""
    cad.rect(msp, x - w / 2, y - h / 2, w, h, layer)
    if label:
        cad.text(msp, label, x, y, th, "EQUIP_TAG", MID)


def hopper(msp, x, y, w=30.0, h=22.0):
    cad.pline(msp, [(x - w / 2, y + h / 2), (x - w / 5, y - h / 2), (x + w / 5, y - h / 2),
                    (x + w / 2, y + h / 2)], "EQUIP")


def bin_(msp, x, y, w=30.0, h=22.0):
    cad.pline(msp, [(x - w / 2, y + h / 2), (x - w / 2, y - h / 2), (x + w / 2, y - h / 2),
                    (x + w / 2, y + h / 2)], "EQUIP")


def chute(msp, x, y, w=14.0, h=40.0, lean=10.0):
    cad.line(msp, (x - w / 2, y + h / 2), (x - w / 2 + lean, y - h / 2), "EQUIP")
    cad.line(msp, (x + w / 2, y + h / 2), (x + w / 2 + lean, y - h / 2), "EQUIP")


def cylinder(msp, x, y, length=46.0, dia=14.0, ext=18.0):
    """Vertical single-acting cylinder: cap end at (x, y) (bottom), rod and pusher
    plate upwards, return spring on the rod side."""
    cad.rect(msp, x - dia / 2, y, dia, length, "EQUIP")
    py = y + 12.0
    cad.line(msp, (x - dia / 2, py), (x + dia / 2, py), "EQUIP", lineweight=50)  # piston
    cad.line(msp, (x, py), (x, y + length + ext), "EQUIP", lineweight=50)  # rod
    cad.line(msp, (x - 7, y + length + ext), (x + 7, y + length + ext), "EQUIP", lineweight=70)
    pts = []
    n = 10
    for i in range(n + 1):
        sy = py + 2 + (length - 16) * i / n
        pts.append((x + (4.5 if i % 2 else -4.5) if 0 < i < n else x, sy))
    cad.pline(msp, pts, "EQUIP")


def _bowtie(msp, x, y, s=5.0, layer="VALVE"):
    cad.pline(msp, [(x - s, y - s * 0.7), (x - s, y + s * 0.7), (x + s, y - s * 0.7),
                    (x + s, y + s * 0.7)], layer, close=True)


def valve_2way(msp, x, y, s=5.0):
    _bowtie(msp, x, y, s)


def ball_valve(msp, x, y, s=5.0):
    _bowtie(msp, x, y, s)
    cad.circle(msp, (x, y), s * 0.42, "VALVE")


def valve_3way(msp, x, y, s=5.0):
    """Three-way valve body: ports left (P), right (A) and down (R)."""
    L = "VALVE"
    cad.pline(msp, [(x, y), (x - s, y + s * 0.7), (x - s, y - s * 0.7)], L, close=True)
    cad.pline(msp, [(x, y), (x + s, y + s * 0.7), (x + s, y - s * 0.7)], L, close=True)
    cad.pline(msp, [(x, y), (x - s * 0.7, y - s), (x + s * 0.7, y - s)], L, close=True)


def solenoid_actuator(msp, x, y, s=5.0):
    """Solenoid actuator box with S on a stem above the valve at (x, y)."""
    cad.line(msp, (x, y), (x, y + 6), "VALVE")
    cad.rect(msp, x - 4, y + 6, 8, 7, "VALVE")
    cad.text(msp, "S", x, y + 9.5, 3.6, "VALVE", MID)


def spring_return(msp, x, y):
    """Small spring mark beside an actuator (spring return)."""
    pts = [(x, y)]
    for i in range(1, 6):
        pts.append((x + i * 1.4, y + (1.4 if i % 2 else -1.4)))
    pts.append((x + 8.4, y))
    cad.pline(msp, pts, "VALVE")


def regulator(msp, x, y, s=5.0):
    """Self-acting pressure regulator: body, diaphragm dome, downstream sensing line."""
    _bowtie(msp, x, y, s)
    cad.line(msp, (x, y), (x, y + 6), "VALVE")
    cad.pline(msp, [(x - 5, y + 6), (x + 5, y + 6)], "VALVE")
    pts = [(x + 5 * math.cos(math.radians(a)), y + 6 + 5 * math.sin(math.radians(a))) for a in range(0, 181, 15)]
    cad.pline(msp, pts, "VALVE")
    # sensing line to downstream
    cad.pline(msp, [(x + 5, y + 8), (x + 12, y + 8), (x + 12, y)], "PROCESS_CONN")


def silencer(msp, x, y):
    cad.rect(msp, x - 3, y - 7, 6, 7, "VALVE")
    for k in range(3):
        cad.line(msp, (x - 3, y - 2 - k * 2), (x + 3, y - k * 2 - 1), "VALVE")


def pump(msp, x, y, r=8.0):
    cad.circle(msp, (x, y), r, "EQUIP")
    cad.line(msp, (x, y + r), (x + r + 6, y + r), "EQUIP")
    cad.line(msp, (x - r - 6, y), (x - r, y), "EQUIP")


def tank(msp, x, y, w=20.0, h=30.0):
    cad.line(msp, (x - w / 2, y - h / 2), (x - w / 2, y + h / 2), "EQUIP")
    cad.line(msp, (x + w / 2, y - h / 2), (x + w / 2, y + h / 2), "EQUIP")
    top = [(x + w / 2 * math.cos(math.radians(a)), y + h / 2 + w / 4 * math.sin(math.radians(a))) for a in range(0, 181, 15)]
    bot = [(x + w / 2 * math.cos(math.radians(a)), y - h / 2 - w / 4 * math.sin(math.radians(a))) for a in range(0, 181, 15)]
    cad.pline(msp, top, "EQUIP")
    cad.pline(msp, bot, "EQUIP")


def offpage(msp, x, y, label: str, dwg: str, out=True, w=34.0, h=9.0):
    """Off-page connector: arrow pentagon, label inside, continuation drawing below.
    out=True points right (flow leaves the sheet), False points right into the sheet."""
    if out:
        pts = [(x, y - h / 2), (x + w - h / 2, y - h / 2), (x + w, y), (x + w - h / 2, y + h / 2), (x, y + h / 2)]
    else:
        pts = [(x - w, y - h / 2), (x - h / 2, y - h / 2), (x, y), (x - h / 2, y + h / 2), (x - w, y + h / 2)]
    cad.pline(msp, pts, "OFFPAGE", close=True)
    cx = x + (w - h / 2) / 2 if out else x - w / 2 - h / 4
    cad.text(msp, label, cx, y, 2.4, "OFFPAGE", MID)
    cad.text(msp, dwg, cx, y - h / 2 - 3.0, 2.4, "OFFPAGE", MID)


def fail_mark(msp, x, y, code):
    cad.text(msp, code, x, y, 2.8, "VALVE", ML)
