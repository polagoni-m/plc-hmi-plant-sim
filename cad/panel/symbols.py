"""Schematic symbols (IEC 60617 style, simplified) and the drawing context.

Every symbol is drawn vertically: current flows top to bottom, the top
connection is at (x, y) and the function returns the y of the bottom
connection. The context records device positions (for cross-references),
wires (for the wire list) and terminals (for the terminal plan) while the
sheets are drawn, so the lists are generated from the drawings themselves.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from cad import drafting as D

H = 12.0  # standard symbol height


@dataclass
class Ctx:
    """Collected during a drawing pass. Pass 1 fills `xref`, pass 2 uses it."""

    xref: dict = field(default_factory=dict)  # (device, role) -> list of (sheet, col, terms)
    prev: dict = field(default_factory=dict)  # xref from the previous pass
    wires: list = field(default_factory=list)  # dicts: wire, frm, to, colour, size, sheet
    terminals: list = field(default_factory=list)  # dicts: strip, no, level, inside, outside, cable, wire, tag, sheet
    sheet: int = 0
    titles: dict = field(default_factory=dict)  # sheet -> title

    def place(self, device: str, role: str, terms: str, x: float):
        self.xref.setdefault((device, role), []).append((self.sheet, D.column_of(x), terms))

    def ref(self, device: str, role: str) -> str:
        """'/4.3' style reference(s) to where `device` has `role` (from the previous pass)."""
        hits = self.prev.get((device, role), [])
        return ", ".join(f"/{s}.{c}" for s, c, _ in hits) or "/?"

    def mirror(self, device: str, roles=("contact", "main")) -> list[str]:
        """Contact mirror lines for a coil: 'terms /sheet.col'."""
        out = []
        for role in roles:
            for s, c, terms in self.prev.get((device, role), []):
                out.append(f"{terms}  /{s}.{c}")
        return out

    def wire(self, wire: str, frm: str, to: str, colour: str, size: str):
        self.wires.append(dict(wire=wire, frm=frm, to=to, colour=colour, size=size, sheet=self.sheet))

    def term(self, strip: str, no: str, level: str, inside: str, outside: str, cable: str,
             wire: str, tag: str = ""):
        self.terminals.append(dict(strip=strip, no=no, level=level, inside=inside, outside=outside,
                                   cable=cable, wire=wire, tag=tag, sheet=self.sheet))


# NFPA 79 style colour coding (common practice; verify against the edition in force)
C_AC = ("BK", "14 AWG")  # ungrounded AC power
C_N = ("WH", "14 AWG")  # grounded AC conductor
C_PE = ("GNYE", "14 AWG")  # equipment grounding conductor
C_DC = ("BU", "18 AWG")  # ungrounded DC control
C_0V = ("WHBU", "18 AWG")  # grounded DC control (white with blue stripe)
C_DCP = ("BU", "16 AWG")  # 24 VDC distribution
C_AN = ("BU", "20 AWG shielded pair")  # analog signal


# ------------------------------------------------------------------ primitives
def wire(msp, pts, layer="WIRE"):
    msp.add_lwpolyline(pts, dxfattribs={"layer": layer})


def dot(msp, x, y, r=0.6):
    h = msp.add_hatch(color=7, dxfattribs={"layer": "WIRE"})
    h.paths.add_edge_path().add_arc((x, y), r, 0, 360)


def label(msp, s, x, y, h=2.0, align="MIDDLE_RIGHT", rot=0.0, layer="TEXT"):
    return D.text(msp, s, x, y, h, align, layer, rot)


def wire_no(msp, s, x, y, h=1.7):
    """Wire number beside a vertical wire, reading upwards."""
    D.text(msp, s, x - 0.8, y, h, "BOTTOM_CENTER", "TEXT", 90)


def terminal(msp, x, y, text=None, side="right", h=1.8):
    msp.add_circle((x, y), 1.1, dxfattribs={"layer": "SYMBOL"})
    if text:
        if side == "right":
            D.text(msp, text, x + 1.8, y, h, "MIDDLE_LEFT", "TEXT")
        else:
            D.text(msp, text, x - 1.8, y, h, "MIDDLE_RIGHT", "TEXT")


def contact(msp, x, y, kind="NO", tag="", terms=("", ""), act=None, ref=None, tag_side="left"):
    """NO / NC contact, height H. act: None, 'push', 'mushroom', 'pos', 'pressure', 'relay'."""
    L = "SYMBOL"
    D.line(msp, (x, y), (x, y - 4.0), L)
    D.line(msp, (x, y - 8.0), (x, y - H), L)
    if kind == "NO":
        D.line(msp, (x, y - 8.0), (x - 3.0, y - 4.4), L)
        mid = (x - 1.6, y - 6.1)
    else:
        D.line(msp, (x, y - 4.0), (x + 3.0, y - 4.0), L)
        D.line(msp, (x, y - 8.0), (x + 3.0, y - 3.6), L)
        mid = (x + 1.4, y - 5.9)
    if act in ("push", "mushroom", "pos", "pressure"):
        ax = x - 7.0
        msp.add_line(mid, (ax, mid[1]), dxfattribs={"layer": "DASH"})
        if act == "push":
            D.line(msp, (ax, mid[1] - 1.5), (ax, mid[1] + 1.5), L)
            D.line(msp, (ax, mid[1] + 1.5), (ax + 0.8, mid[1] + 1.5), L)
            D.line(msp, (ax, mid[1] - 1.5), (ax + 0.8, mid[1] - 1.5), L)
        elif act == "mushroom":
            msp.add_arc((ax, mid[1]), 2.2, 90, 270, dxfattribs={"layer": L})
            D.line(msp, (ax, mid[1] - 2.2), (ax, mid[1] + 2.2), L)
        elif act == "pos":
            msp.add_lwpolyline([(ax, mid[1]), (ax - 2, mid[1] + 1.5), (ax - 2, mid[1] - 1.5)], close=True,
                               dxfattribs={"layer": L})
        elif act == "pressure":
            D.text(msp, "P", ax - 1.0, mid[1], 2.2, "MIDDLE_RIGHT", "TEXT")
    if terms[0]:
        D.text(msp, terms[0], x + 1.0, y - 1.6, 1.5, "MIDDLE_LEFT", "TEXT")
    if terms[1]:
        D.text(msp, terms[1], x + 1.0, y - H + 1.6, 1.5, "MIDDLE_LEFT", "TEXT")
    tx = x - (9.0 if act else 4.0)
    if tag:
        if tag_side == "left":
            D.text(msp, tag, tx, y - 6.0, 2.0, "MIDDLE_RIGHT", "TEXT")
        else:
            D.text(msp, tag, x + 4.5, y - 6.0, 2.0, "MIDDLE_LEFT", "TEXT")
    if ref:
        if tag_side == "left":
            D.text(msp, ref, tx, y - 9.0, 1.6, "MIDDLE_RIGHT", "XREF")
        else:
            D.text(msp, ref, x + 4.5, y - 9.0, 1.6, "MIDDLE_LEFT", "XREF")
    return y - H


def coil(msp, x, y, tag="", terms=("A1", "A2"), mirror=(), w=7.0):
    L = "SYMBOL"
    D.line(msp, (x, y), (x, y - 3.5), L)
    D.rect(msp, x - w / 2, y - 8.5, x + w / 2, y - 3.5, L)
    D.line(msp, (x, y - 8.5), (x, y - H), L)
    D.text(msp, terms[0], x + 1.0, y - 1.6, 1.5, "MIDDLE_LEFT", "TEXT")
    D.text(msp, terms[1], x + 1.0, y - H + 1.6, 1.5, "MIDDLE_LEFT", "TEXT")
    if tag:
        D.text(msp, tag, x - w / 2 - 1.5, y - 6.0, 2.0, "MIDDLE_RIGHT", "TEXT")
    for i, m in enumerate(mirror):
        D.text(msp, m, x + 2.0, y - H - 3.0 - i * 2.6, 1.6, "MIDDLE_LEFT", "XREF")
    return y - H


def fuse(msp, x, y, tag="", terms=("1", "2"), breaker=False):
    L = "SYMBOL"
    if breaker:
        D.line(msp, (x, y), (x, y - 4.0), L)
        D.line(msp, (x, y - 8.0), (x, y - H), L)
        D.line(msp, (x, y - 8.0), (x - 3.0, y - 4.4), L)
        D.line(msp, (x - 0.9, y - 3.1), (x + 0.9, y - 4.9), L)
        D.line(msp, (x - 0.9, y - 4.9), (x + 0.9, y - 3.1), L)
    else:
        D.line(msp, (x, y), (x, y - H), L)
        D.rect(msp, x - 1.3, y - 9.0, x + 1.3, y - 3.0, L)
    D.text(msp, terms[0], x + 1.6, y - 1.6, 1.5, "MIDDLE_LEFT", "TEXT")
    D.text(msp, terms[1], x + 1.6, y - H + 1.6, 1.5, "MIDDLE_LEFT", "TEXT")
    if tag:
        D.text(msp, tag, x - 3.8, y - 6.0, 2.0, "MIDDLE_RIGHT", "TEXT")
    return y - H


def lamp(msp, x, y, tag="", terms=("X1", "X2"), horn=False):
    L = "SYMBOL"
    D.line(msp, (x, y), (x, y - 3.0), L)
    D.line(msp, (x, y - 9.0), (x, y - H), L)
    if horn:
        msp.add_lwpolyline([(x - 3, y - 3), (x + 3, y - 3), (x + 1.5, y - 9), (x - 1.5, y - 9)], close=True,
                           dxfattribs={"layer": L})
        D.text(msp, "H", x, y - 6, 2.0, "MIDDLE_CENTER", "TEXT")
    else:
        msp.add_circle((x, y - 6.0), 3.0, dxfattribs={"layer": L})
        k = 3.0 / math.sqrt(2)
        D.line(msp, (x - k, y - 6 - k), (x + k, y - 6 + k), L)
        D.line(msp, (x - k, y - 6 + k), (x + k, y - 6 - k), L)
    D.text(msp, terms[0], x + 1.0, y - 1.4, 1.5, "MIDDLE_LEFT", "TEXT")
    D.text(msp, terms[1], x + 1.0, y - H + 1.4, 1.5, "MIDDLE_LEFT", "TEXT")
    if tag:
        D.text(msp, tag, x - 4.0, y - 6.0, 2.0, "MIDDLE_RIGHT", "TEXT")
    return y - H


def box(msp, x0, y0, x1, y1, title="", sub="", layer="SYMBOL", h=2.2):
    D.rect(msp, x0, y0, x1, y1, layer)
    if title:
        D.text(msp, title, (x0 + x1) / 2, (y0 + y1) / 2 + (1.6 if sub else 0), h, "MIDDLE_CENTER", "TEXT")
    if sub:
        D.text(msp, sub, (x0 + x1) / 2, (y0 + y1) / 2 - 1.8, 1.6, "MIDDLE_CENTER", "TEXT")


def sensor_pnp(msp, x, y, tag, ref=None):
    """3-wire PNP sensor; signal out at the bottom (x, y - H). BN / BU stubs go up."""
    box(msp, x - 4.5, y - 9.0, x + 4.5, y - 2.0, "PNP")
    D.line(msp, (x, y - 9.0), (x, y - H), "SYMBOL")
    D.text(msp, "BK", x + 1.0, y - 10.5, 1.4, "MIDDLE_LEFT", "TEXT")
    D.text(msp, "BN", x - 3.3, y - 0.6, 1.4, "MIDDLE_RIGHT", "TEXT")
    D.text(msp, "BU", x + 3.3, y - 0.6, 1.4, "MIDDLE_LEFT", "TEXT")
    D.line(msp, (x - 2.5, y - 2.0), (x - 2.5, y), "SYMBOL")
    D.line(msp, (x + 2.5, y - 2.0), (x + 2.5, y), "SYMBOL")
    D.text(msp, tag, x - 5.5, y - 5.5, 2.0, "MIDDLE_RIGHT", "TEXT")
    return y - H


def table(msp, x, y, cols, rows, h=4.0, text_h=1.8, header=True):
    """Simple ruled table. cols: [(title, width)], rows: list of lists of str."""
    total = sum(w for _, w in cols)
    data = ([[c for c, _ in cols]] if header else []) + rows
    for i, r in enumerate(data):
        yy = y - i * h
        D.line(msp, (x, yy), (x + total, yy), "THIN")
        cx = x
        for (_, w), cell in zip(cols, r):
            D.text(msp, str(cell), cx + 1.0, yy - h / 2, text_h, "MIDDLE_LEFT",
                   "TITLE" if (header and i == 0) else "TEXT")
            cx += w
    yb = y - len(data) * h
    D.line(msp, (x, yb), (x + total, yb), "THIN")
    cx = x
    for _, w in cols:
        D.line(msp, (cx, y), (cx, yb), "THIN")
        cx += w
    D.line(msp, (cx, y), (cx, yb), "THIN")
    return yb
