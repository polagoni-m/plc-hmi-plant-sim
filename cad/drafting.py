"""Shared drafting helpers: A3 sheet, zone grid, title block, DXF -> PDF/SVG.

Drawings are written as DXF (R2010, millimetres, 1 drawing unit = 1 mm on
paper for the panel set, 1 mm of part for the 1:1 mechanical sheet) with
ezdxf, then rendered with ezdxf's drawing add-on and matplotlib. The DXF opens
in AutoCAD, DraftSight, LibreCAD or QCAD; the PDF/SVG are for reading.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
matplotlib.rcParams["svg.fonttype"] = "none"  # keep SVG text as text (searchable, small)
matplotlib.rcParams["svg.hashsalt"] = "plc-hmi-plant-sim"  # stable ids between runs
matplotlib.rcParams["pdf.fonttype"] = 42  # embed TrueType subsets: real, selectable PDF text
import matplotlib.pyplot as plt  # noqa: E402
from ezdxf.addons.drawing import Frontend, RenderContext  # noqa: E402
from ezdxf.addons.drawing.config import (  # noqa: E402
    BackgroundPolicy,
    ColorPolicy,
    Configuration,
    LineweightPolicy,
)
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend  # noqa: E402
from ezdxf.enums import TextEntityAlignment  # noqa: E402

A3 = (420.0, 297.0)
MARGIN = 10.0
COLS = 8
ROWS = 6
ROW_LETTERS = "ABCDEF"
DRAWN_BY = "M. Polagoni"
COMPANY = "plc-hmi-plant-sim"
STATUS = "DESIGN STUDY - NOT FOR MANUFACTURE"

LAYERS = {
    # name: (color, lineweight in 1/100 mm, linetype)
    "FRAME": (7, 50, "CONTINUOUS"),
    "TITLE": (7, 25, "CONTINUOUS"),
    "OUTLINE": (7, 50, "CONTINUOUS"),
    "THIN": (7, 18, "CONTINUOUS"),
    "HIDDEN": (7, 18, "HIDDEN"),
    "CENTER": (7, 13, "CENTER"),
    "DIM": (7, 13, "CONTINUOUS"),
    "TEXT": (7, 18, "CONTINUOUS"),
    "NOTE": (7, 18, "CONTINUOUS"),
    "WIRE": (7, 25, "CONTINUOUS"),
    "SYMBOL": (7, 25, "CONTINUOUS"),
    "IO": (7, 18, "CONTINUOUS"),  # I/O tag texts, read by the consistency checker
    "XREF": (7, 13, "CONTINUOUS"),
    "DASH": (7, 18, "DASHED"),
}


def new_doc() -> ezdxf.document.Drawing:
    doc = ezdxf.new("R2010", setup=True, units=4)  # 4 = millimetres
    doc.header["$MEASUREMENT"] = 1
    doc.header["$LTSCALE"] = 0.5
    # ezdxf's standard set has no HIDDEN linetype; without it the HIDDEN layer
    # falls back to a solid line. Dash 4, gap 2 (x LTSCALE 0.5 = 2 / 1 mm on paper).
    if "HIDDEN" not in doc.linetypes:
        doc.linetypes.add("HIDDEN", pattern=[6.0, 4.0, -2.0], description="Hidden __ __ __ __")
    for name, (color, lw, lt) in LAYERS.items():
        doc.layers.add(name, color=color, lineweight=lw, linetype=lt)
    return doc


def text(msp, s: str, x: float, y: float, h: float = 2.5, align: str = "BOTTOM_LEFT",
         layer: str = "TEXT", rot: float = 0.0):
    t = msp.add_text(s, height=h, rotation=rot, dxfattribs={"layer": layer})
    t.set_placement((x, y), align=TextEntityAlignment[align])
    return t


def rect(msp, x0, y0, x1, y1, layer="THIN"):
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": layer})


def line(msp, p0, p1, layer="THIN"):
    msp.add_line(p0, p1, dxfattribs={"layer": layer})


@dataclass
class Sheet:
    title: str
    subtitle: str
    drawing_no: str
    sheet: int
    sheets: int
    scale: str = "NTS"
    rev: str = "A"
    date: str = "2026-12-15"
    extra: tuple[tuple[str, str], ...] = ()


def zone_of(x: float, y: float) -> str:
    """Zone reference of a sheet point, e.g. '4C' (column number, row letter)."""
    w = (A3[0] - 2 * MARGIN) / COLS
    h = (A3[1] - 2 * MARGIN) / ROWS
    col = int(min(max((x - MARGIN) // w, 0), COLS - 1)) + 1
    row = ROW_LETTERS[int(min(max((A3[1] - MARGIN - y) // h, 0), ROWS - 1))]
    return f"{col}{row}"


def column_of(x: float) -> int:
    w = (A3[0] - 2 * MARGIN) / COLS
    return int(min(max((x - MARGIN) // w, 0), COLS - 1)) + 1


TB_W, TB_H = 180.0, 44.0


def frame(msp, s: Sheet) -> None:
    W, H = A3
    m = MARGIN
    rect(msp, 0, 0, W, H, "THIN")
    rect(msp, m, m, W - m, H - m, "FRAME")
    w = (W - 2 * m) / COLS
    h = (H - 2 * m) / ROWS
    for i in range(COLS):
        cx = m + (i + 0.5) * w
        text(msp, str(i + 1), cx, H - m / 2, 3, "MIDDLE_CENTER", "TITLE")
        text(msp, str(i + 1), cx, m / 2, 3, "MIDDLE_CENTER", "TITLE")
        if i:
            line(msp, (m + i * w, H - m), (m + i * w, H), "TITLE")
            line(msp, (m + i * w, 0), (m + i * w, m), "TITLE")
    for j in range(ROWS):
        cy = H - m - (j + 0.5) * h
        text(msp, ROW_LETTERS[j], m / 2, cy, 3, "MIDDLE_CENTER", "TITLE")
        text(msp, ROW_LETTERS[j], W - m / 2, cy, 3, "MIDDLE_CENTER", "TITLE")
        if j:
            line(msp, (0, H - m - j * h), (m, H - m - j * h), "TITLE")
            line(msp, (W - m, H - m - j * h), (W, H - m - j * h), "TITLE")

    # title block, bottom right
    x0, y0 = W - m - TB_W, m
    x1, y1 = W - m, m + TB_H
    rect(msp, x0, y0, x1, y1, "FRAME")
    rows = [y0 + 8, y0 + 16, y0 + 24, y0 + 34]
    for y in rows:
        line(msp, (x0, y), (x1, y), "TITLE")
    text(msp, s.title, x0 + 3, y0 + 38.5, 4.2, "MIDDLE_LEFT", "TITLE")
    text(msp, s.subtitle, x0 + 3, y0 + 29, 2.8, "MIDDLE_LEFT", "TITLE")
    cells = [
        (y0 + 16, [("DWG NO", s.drawing_no, 0, 70), ("REV", s.rev, 70, 95), ("SHEET", f"{s.sheet} / {s.sheets}", 95, 130), ("SCALE", s.scale, 130, 180)]),
        (y0 + 8, [("DRAWN", DRAWN_BY, 0, 70), ("DATE", s.date, 70, 110), ("UNITS", "mm", 110, 130), ("PROJECT", COMPANY, 130, 180)]),
    ]
    for yb, cs in cells:
        for label, val, a, b in cs:
            if a:
                line(msp, (x0 + a, yb), (x0 + a, yb + 8), "TITLE")
            text(msp, label, x0 + a + 1.2, yb + 6.2, 1.6, "MIDDLE_LEFT", "TITLE")
            text(msp, val, x0 + a + 1.2, yb + 2.6, 2.6, "MIDDLE_LEFT", "TITLE")
    text(msp, STATUS, x0 + TB_W / 2, y0 + 4, 2.8, "MIDDLE_CENTER", "TITLE")
    ey = y1
    for label, val in s.extra:
        rect(msp, x0, ey, x1, ey + 7, "TITLE")
        text(msp, f"{label}: {val}", x0 + 2, ey + 3.5, 2.2, "MIDDLE_LEFT", "TITLE")
        if label == "PROJECTION" and "THIRD" in val.upper():
            third_angle_symbol(msp, x1 - 24, ey + 3.5)
        ey += 7


def third_angle_symbol(msp, x: float, y: float, d: float = 5.0) -> None:
    """Third-angle projection symbol (ISO 5456-2 / ISO 128): truncated cone with the
    large end on the left and its end view on the right, next to the small end.
    x, y = left end of the centre line."""
    r1, r2 = d / 2, d / 4
    msp.add_lwpolyline([(x + 1, y - r1), (x + 1 + d, y - r2), (x + 1 + d, y + r2), (x + 1, y + r1)],
                       close=True, dxfattribs={"layer": "OUTLINE"})
    cx = x + 1 + d + 3 + r1
    msp.add_circle((cx, y), r1, dxfattribs={"layer": "OUTLINE"})
    msp.add_circle((cx, y), r2, dxfattribs={"layer": "OUTLINE"})
    line(msp, (x, y), (cx + r1 + 1, y), "CENTER")
    line(msp, (cx, y - r1 - 0.8), (cx, y + r1 + 0.8), "CENTER")


def _config() -> Configuration:
    return Configuration(
        background_policy=BackgroundPolicy.WHITE,
        color_policy=ColorPolicy.BLACK,
        lineweight_policy=LineweightPolicy.ABSOLUTE,
        lineweight_scaling=1.0,
        min_lineweight=0.15,
    )


# DejaVu Sans metrics (em fractions), to place TEXT entities as real PDF/SVG text
_CAP, _DESC = 1493 / 2048, 483 / 2048
_HALIGN = {0: "left", 1: "center", 2: "right"}


def _native_text(ax, e) -> None:
    """Draw a DXF TEXT entity as real text: DXF height = cap height, same anchor point."""
    h = e.dxf.height
    _, p, _ = e.get_placement()
    up = {0: 0.0, 1: h * _DESC / _CAP, 2: -h / 2, 3: -h}[e.dxf.valign]  # anchor -> baseline
    a = math.radians(e.dxf.rotation)
    ax.text(p.x - up * math.sin(a), p.y + up * math.cos(a), e.plain_text(), family="DejaVu Sans",
            fontsize=h / _CAP / 25.4 * 72, color="black", ha=_HALIGN.get(e.dxf.halign, "left"),
            va="baseline", rotation=e.dxf.rotation, rotation_mode="anchor")


def figure(doc) -> plt.Figure:
    """Render the modelspace of an A3 sheet to a matplotlib figure at true paper size.

    Geometry and dimensions go through ezdxf's drawing add-on. TEXT entities are
    drawn as real text with an embedded font subset instead of glyph outlines,
    which keeps the PDF small and makes it searchable.
    """
    W, H = A3
    fig = plt.figure(figsize=(W / 25.4, H / 25.4))
    ax = fig.add_axes((0, 0, 1, 1))
    ctx = RenderContext(doc)
    # adjust_figure=False: ezdxf would otherwise resize the figure to matplotlib's
    # default height (4.8 in), and the PDF page would no longer be A3
    Frontend(ctx, MatplotlibBackend(ax, adjust_figure=False), config=_config()).draw_layout(
        doc.modelspace(), finalize=True, filter_func=lambda e: e.dxftype() != "TEXT")
    for e in doc.modelspace().query("TEXT"):
        _native_text(ax, e)
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.set_aspect("equal")
    ax.axis("off")
    return fig


def save(doc, dxf: Path, svg: Path | None = None, pdf=None) -> None:
    """Write the DXF; render it to SVG and/or append it to an open PdfPages."""
    doc.saveas(dxf)
    if svg is None and pdf is None:
        return
    fig = figure(doc)
    if svg is not None:
        fig.savefig(svg, format="svg", metadata={"Date": None})
    if pdf is not None:
        pdf.savefig(fig)
    plt.close(fig)
