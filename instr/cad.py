"""DXF helpers: sheet border, title block, text, tables, deterministic save, and
PDF / SVG / PNG rendering through the ezdxf matplotlib backend.

All drawings are DXF R2010 written by ezdxf, drawn in sheet millimetres.
P&IDs use ANSI D (864 x 559 mm), loop sheets ANSI B (432 x 279 mm).
"""

from __future__ import annotations

import io
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from ezdxf.enums import TextEntityAlignment  # noqa: E402
from ezdxf.fonts import fonts  # noqa: E402

ezdxf.options.write_fixed_meta_data_for_testing = True  # fixed header timestamps and GUIDs
matplotlib.rcParams["svg.hashsalt"] = "cw-pid"  # stable SVG element ids
matplotlib.rcParams["pdf.compression"] = 9

# Only the DejaVu fonts shipped with the pinned matplotlib are used, so the output
# does not depend on the fonts installed on the machine.
_MPL_TTF = str(Path(matplotlib.get_data_path()) / "fonts" / "ttf")
fonts.font_manager.clear()
fonts.font_manager.build([_MPL_TTF], support_dirs=False)

FONT = "DejaVuSans.ttf"
SHEET_D = (864.0, 559.0)
SHEET_B = (432.0, 279.0)
MID = TextEntityAlignment.MIDDLE_CENTER
ML = TextEntityAlignment.MIDDLE_LEFT
MR = TextEntityAlignment.MIDDLE_RIGHT
BL = TextEntityAlignment.BOTTOM_LEFT
BC = TextEntityAlignment.BOTTOM_CENTER
TL = TextEntityAlignment.TOP_LEFT
TC = TextEntityAlignment.TOP_CENTER

LAYERS = {
    "BORDER": 7, "TITLE": 7, "TEXT": 7, "NOTES": 7,
    "EQUIP": 7, "EQUIP_TAG": 7, "PROCESS": 7, "PROCESS_CONN": 7, "LINENO": 7,
    "INSTR": 5, "SIG_ELEC": 7, "SIG_PNEU": 7, "SIG_DATA": 7, "SIG_HARD": 1,
    "ILK": 1, "OFFPAGE": 7, "VALVE": 7,
    "LS_TAG": 7, "LS_ST": 7, "LS_ADDR": 7, "LS_CARD": 7, "LS_MARSH": 7, "LS_JB": 7,
    "LS_CABLE": 7, "LS_SIGNAL": 7, "LS_DEV": 7, "LS_MC": 7,
}


def new_doc():
    doc = ezdxf.new("R2010", setup=["linetypes"], units=4)  # 4 = millimetres
    doc.styles.new("CW", dxfattribs={"font": FONT})
    for name, color in LAYERS.items():
        doc.layers.add(name, color=color)
    doc.header["$LTSCALE"] = 1.0
    return doc


def save(doc, path: Path):
    """Save with a stable CLASSES order (ezdxf gathers them in a set)."""
    doc.classes.add_required_classes(doc.dxfversion)
    doc.classes.classes = type(doc.classes.classes)(sorted(doc.classes.classes.items()))
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(path)


def text(msp, s, x, y, h, layer="TEXT", align=BL, rot=0.0, color=None):
    attrs = {"layer": layer, "style": "CW"}
    if color is not None:
        attrs["color"] = color
    t = msp.add_text(str(s), height=h, rotation=rot, dxfattribs=attrs)
    t.set_placement((x, y), align=align)
    return t


def line(msp, p1, p2, layer, **kw):
    attrs = {"layer": layer}
    attrs.update(kw)
    return msp.add_line(p1, p2, dxfattribs=attrs)


def pline(msp, pts, layer, close=False, **kw):
    attrs = {"layer": layer}
    attrs.update(kw)
    return msp.add_lwpolyline(pts, close=close, dxfattribs=attrs)


def rect(msp, x, y, w, h, layer, **kw):
    return pline(msp, [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], layer, close=True, **kw)


def circle(msp, c, r, layer, **kw):
    attrs = {"layer": layer}
    attrs.update(kw)
    return msp.add_circle(c, r, dxfattribs=attrs)


def solid(msp, pts, layer):
    """Filled triangle / quad (arrow heads)."""
    pts = list(pts)
    if len(pts) == 3:
        pts = [pts[0], pts[1], pts[2], pts[2]]
    else:
        pts = [pts[0], pts[1], pts[3], pts[2]]
    return msp.add_solid(pts, dxfattribs={"layer": layer})


def notes(msp, lines_, x, y, h=2.8, step=1.65, layer="NOTES"):
    for i, ln in enumerate(lines_):
        text(msp, ln, x, y - i * h * step, h, layer, BL)
    return y - len(lines_) * h * step


def table(msp, x, y, headers, rows, widths, h=2.5, rh=5.5, layer="TEXT", col_layers=None):
    """Ruled table, (x, y) = top-left. col_layers puts each column's cell text on its
    own layer (used by the consistency check to read loop sheets back)."""
    total = sum(widths)
    allrows = [headers] + rows
    for i, r in enumerate(allrows):
        yy = y - (i + 1) * rh
        line(msp, (x, yy), (x + total, yy), "TEXT")
        cx = x
        for j, (w, val) in enumerate(zip(widths, r)):
            lay = layer
            if i > 0 and col_layers and col_layers[j]:
                lay = col_layers[j]
            text(msp, val, cx + 1.2, yy + rh / 2, h, lay, ML)
            cx += w
    line(msp, (x, y), (x + total, y), "TEXT")
    cx = x
    for w in widths + [0]:
        line(msp, (cx, y), (cx, y - len(allrows) * rh), "TEXT")
        cx += w
    return y - len(allrows) * rh


def border(msp, meta: dict, project: dict, sheet=SHEET_D):
    """Border, zone marks, title block (lower right) and revision block above it."""
    sw, sh = sheet
    small = sw < 500
    m = 8.0 if small else 12.0
    rect(msp, 0, 0, sw, sh, "BORDER")
    rect(msp, m, m, sw - 2 * m, sh - 2 * m, "BORDER", const_width=0.5 if small else 0.7)
    nz, zl = (4, "ABC") if small else (8, "ABCDE")
    zh = 3.0 if small else 4.0
    for i in range(nz):
        x = m + (i + 0.5) * (sw - 2 * m) / nz
        text(msp, str(nz - i), x, m / 2, zh, "BORDER", MID)
        text(msp, str(nz - i), x, sh - m / 2, zh, "BORDER", MID)
    for j, z in enumerate(zl):
        y = m + (j + 0.5) * (sh - 2 * m) / len(zl)
        text(msp, z, m / 2, y, zh, "BORDER", MID)
        text(msp, z, sw - m / 2, y, zh, "BORDER", MID)

    k = 0.72 if small else 1.0
    bw = 190 if small else 250
    rows = [
        (project["disclaimer"], 3.4, 11),
        (project["name"], 3.0, 9),
        (meta["title"], 3.4 if small else 4.0, 11),
        (meta.get("title2", ""), 2.6, 8),
        (f"DWG NO  {meta['dwg_no']}     REV  {project['rev']}     SCALE  NTS     "
         f"SHEET {meta['sheet_of']}", 2.8, 9),
        (f"DRAWN: {project['drawn_by']}     CHECKED: {project['checked_by']}     "
         f"DATE: {project['date']}", 2.5, 8),
        ("Script-built DXF (Python + ezdxf). ISA-5.1 identification and symbol conventions.", 2.2, 8),
    ]
    bh = sum(r[2] for r in rows) * k
    x0, y0 = sw - m - bw, m
    rect(msp, x0, y0, bw, bh, "TITLE", const_width=0.4)
    yy = y0 + bh
    for i, (txt, h, rh) in enumerate(rows):
        yy -= rh * k
        if i:
            line(msp, (x0, yy + rh * k), (x0 + bw, yy + rh * k), "TITLE")
        text(msp, txt, x0 + 2.5, yy + rh * k / 2, h * k, "TITLE", ML)

    revs = project["revisions"]
    rh = 6.0 * k
    ry0 = y0 + bh
    n = len(revs) + 1
    rect(msp, x0, ry0, bw, rh * n, "TITLE")
    cols = [0, 12, 40, bw - 14]
    for c, hname in zip(cols, ["REV", "DATE", "DESCRIPTION", "BY"]):
        text(msp, hname, x0 + c + 1.5, ry0 + rh * (n - 0.5), 2.4 * k, "TITLE", ML)
    for i, (rv, dt, desc) in enumerate(reversed(revs)):
        yrow = ry0 + rh * (n - 1.5 - i)
        line(msp, (x0, yrow + rh / 2), (x0 + bw, yrow + rh / 2), "TITLE")
        for c, val in zip(cols, [rv, dt, desc, "MGP"]):
            text(msp, val, x0 + c + 1.5, yrow, 2.2 * k, "TITLE", ML)
    for c in cols[1:]:
        line(msp, (x0 + c, ry0), (x0 + c, ry0 + rh * n), "TITLE")
    return (x0, y0, bw, bh + rh * n)


# ---------------------------------------------------------------- rendering

def render(doc, sheet, pdf_path: Path | None = None, svg_path: Path | None = None,
           png_path: Path | None = None, png_width_px: int = 2000):
    """Render model space to PDF / SVG / PNG at true sheet size. No timestamps,
    creator or producer strings are written, so a rebuild gives identical bytes."""
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.config import BackgroundPolicy, Configuration, LineweightPolicy
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

    sw, sh = sheet
    fig = plt.figure(figsize=(sw / 25.4, sh / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE,
                        lineweight_policy=LineweightPolicy.ABSOLUTE,
                        min_lineweight=0.18)
    Frontend(RenderContext(doc), MatplotlibBackend(ax), config=cfg).draw_layout(
        doc.modelspace(), finalize=True)
    fig.set_size_inches(sw / 25.4, sh / 25.4)  # the backend resizes the figure; restore sheet size
    ax.set_xlim(0, sw)
    ax.set_ylim(0, sh)
    ax.set_aspect("equal")
    if pdf_path:
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(pdf_path, format="pdf",
                    metadata={"Creator": None, "Producer": None, "CreationDate": None})
    if svg_path:
        svg_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(svg_path, format="svg", metadata={"Creator": None, "Date": None})
    if png_path:
        png_path.parent.mkdir(parents=True, exist_ok=True)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=png_width_px / (sw / 25.4), metadata={"Software": None})
        png_path.write_bytes(buf.getvalue())
    plt.close(fig)
