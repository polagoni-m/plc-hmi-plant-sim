"""Dimensioned 2D drawings of the sensor mounts (third-angle projection).

    python -m cad.mech.drawing     # writes cad/mech/out/*_drawing.{dxf,svg} and mech_drawings.pdf

The views are drawn from the same parameters as the CadQuery model
(cad/mech/params.py), so the drawing follows any parameter change. The
isometric view is the CadQuery solid itself, projected with OCC hidden-line removal.
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

from cad import drafting as D  # noqa: E402
from cad.mech import model  # noqa: E402
from cad.mech.params import BRACKET, JIG, LOADS, PRINT  # noqa: E402

OUT = model.OUT
SQ2 = math.sqrt(2.0)
TAN225 = math.tan(math.radians(22.5))

DIM = {
    "dimtxt": 2.5,
    "dimasz": 2.5,
    "dimexe": 1.5,
    "dimexo": 1.0,
    "dimgap": 0.8,
    "dimdec": 1,
    "dimtdec": 1,
    "dimzin": 8,
    "dimtfac": 0.7,
}


# ------------------------------------------------------------------ helpers
def fmt(v: float) -> str:
    return f"{round(v, 2):g}"


def dim_lin(msp, base, p1, p2, angle=0, tol=None, text=None):
    meas = abs(p2[0] - p1[0]) if angle == 0 else abs(p2[1] - p1[1])
    d = msp.add_linear_dim(base=base, p1=p1, p2=p2, angle=angle, dimstyle="EZDXF",
                           override=dict(DIM), dxfattribs={"layer": "DIM"},
                           text=(text or "<>").replace("<>", fmt(meas)))
    if tol is not None:
        d.set_tolerance(*tol)
    d.render()


def dim_dia(msp, center, r, angle, tol=None, text=None):
    d = msp.add_diameter_dim(center=center, radius=r, angle=angle, dimstyle="EZDXF",
                             override=dict(DIM), dxfattribs={"layer": "DIM"},
                             text=(text or "<>").replace("<>", "%%c" + fmt(2 * r)))
    if tol is not None:
        d.set_tolerance(*tol)
    d.render()


def arc(msp, c, r, a0, a1, layer="OUTLINE"):
    msp.add_arc(c, r, a0, a1, dxfattribs={"layer": layer})


def pl(msp, pts, layer="OUTLINE", close=False):
    msp.add_lwpolyline(pts, close=close, dxfattribs={"layer": layer})


def teardrop(msp, c, r, up=(0, 1), layer="OUTLINE"):
    """Circle with a 45 deg roof; `up` is the roof direction on the sheet."""
    ux, uy = up
    ang = math.degrees(math.atan2(uy, ux))
    arc(msp, c, r, ang + 45, ang - 45 + 360, layer)
    p_l = (c[0] + r * math.cos(math.radians(ang + 45)), c[1] + r * math.sin(math.radians(ang + 45)))
    p_r = (c[0] + r * math.cos(math.radians(ang - 45)), c[1] + r * math.sin(math.radians(ang - 45)))
    apex = (c[0] + ux * r * SQ2, c[1] + uy * r * SQ2)
    pl(msp, [p_l, apex, p_r], layer)


def slot(msp, c0, c1, r, roof=True, layer="OUTLINE"):
    """Stadium from centre c0 to c1 (c1 above c0 on the sheet), teardrop roof at c1."""
    x = c0[0]
    line = D.line
    line(msp, (x - r, c0[1]), (x - r, c1[1]), layer)
    line(msp, (x + r, c0[1]), (x + r, c1[1]), layer)
    arc(msp, c0, r, 180, 360, layer)
    if roof:
        arc(msp, c1, r, 0, 45, layer)
        arc(msp, c1, r, 135, 180, layer)
        pl(msp, [(x - r / SQ2, c1[1] + r / SQ2), (x, c1[1] + r * SQ2), (x + r / SQ2, c1[1] + r / SQ2)], layer)
    else:
        arc(msp, c1, r, 0, 180, layer)


def center_cross(msp, c, size):
    D.line(msp, (c[0] - size, c[1]), (c[0] + size, c[1]), "CENTER")
    D.line(msp, (c[0], c[1] - size), (c[0], c[1] + size), "CENTER")


def notes(msp, x, y, lines, h=2.3, gap=1.6):
    for i, s in enumerate(lines):
        D.text(msp, s, x, y - i * (h + gap), h, "TOP_LEFT", "NOTE")


# ------------------------------------------------------------------ bracket
def bracket_sheet() -> "D.ezdxf.document.Drawing":
    p = BRACKET
    doc = D.new_doc()
    msp = doc.modelspace()
    D.frame(msp, D.Sheet(
        title="PHOTO-EYE BRACKET, M18, SLOTTED",
        subtitle="Checkweigher conveyor - infeed / scale / pusher / exit eyes (4 + 4 off)",
        drawing_no="P9-MECH-001", sheet=1, sheets=2, scale="1:1", rev="B",
        extra=(("MATERIAL", f"{PRINT.material}, FDM"), ("PROJECTION", "THIRD ANGLE"),
               ("GENERAL TOL", "+/-0.3 UNLESS STATED, ANGLES +/-1 deg")),
    ))
    t, b, L, H = p.t, p.b, p.base_len, p.height
    rs, r = p.sensor_hole_d / 2, p.slot_w / 2
    fr, er, g = p.fillet_in, p.edge_round, p.gusset_leg
    y0s, y1s = b / 2 - p.slot_travel, b / 2 + p.slot_travel

    # ---------------- FRONT VIEW (XZ), viewer at -Y
    FX, FZ = 45.0, 120.0

    def F(x, z):
        return (FX + x, FZ + z)

    D.text(msp, "FRONT VIEW", *F(L / 2, -30), 3.0, "BOTTOM_CENTER")
    bulge = TAN225
    # outline: the Y=0 gusset face is flush with the L profile, so the visible
    # outline runs along the gusset hypotenuse; the inside corner behind it is hidden
    msp.add_lwpolyline(
        [(*F(t + g, t), 0), (*F(L - er, t), bulge), (*F(L, t - er), 0), (*F(L, er), bulge),
         (*F(L - er, 0), 0), (*F(er, 0), bulge), (*F(0, er), 0), (*F(0, H - er), bulge),
         (*F(er, H), 0), (*F(t - er, H), bulge), (*F(t, H - er), 0), (*F(t, t + g), 0)],
        format="xyb", dxfattribs={"layer": "OUTLINE"})
    D.line(msp, F(t + g, t), F(t, t + g), "OUTLINE")  # gusset hypotenuse
    D.line(msp, F(t, t + fr), F(t, t + g), "HIDDEN")
    D.line(msp, F(t + fr, t), F(t + g, t), "HIDDEN")
    arc(msp, F(t + fr, t + fr), fr, 180, 270, "HIDDEN")
    # sensor hole (hidden), slot walls (hidden)
    for z in (p.sensor_z - rs, p.sensor_z + rs):
        D.line(msp, F(0, z), F(t, z), "HIDDEN")
    D.line(msp, F(-6, p.sensor_z), F(t + 6, p.sensor_z), "CENTER")
    for xs in p.slot_x:
        for x in (xs - r, xs + r):
            D.line(msp, F(x, 0), F(x, t), "HIDDEN")
        D.line(msp, F(xs, -4), F(xs, t + 4), "CENTER")
    # dimensions
    dim_lin(msp, F(0, -12), F(0, 0), F(L, 0))
    dim_lin(msp, F(-14, 0), F(0, 0), F(0, H), angle=90)
    dim_lin(msp, F(-7, 0), F(0, 0), F(0, p.sensor_z), angle=90, tol=(0.2,))
    dim_lin(msp, F(0, -5), F(0, 0), F(p.slot_x[0], 0), tol=(0.2,))
    dim_lin(msp, F(0, H + 8), F(0, H), F(t, H), tol=(0.2,))
    dim_lin(msp, F(L + 8, 0), F(L, 0), F(L, t), angle=90, tol=(0.2,))
    dim_lin(msp, F(0, -19), F(p.slot_x[0], 0), F(p.slot_x[1], 0), tol=(0.2,))
    dim_lin(msp, F(t, t + g + 9), F(t, t + g), F(t + g, t))
    D.text(msp, f"INSIDE CORNER R{fmt(fr)} (BEHIND GUSSET)", *F(t + g + 3, t + g / 2), 2.2, "MIDDLE_LEFT", "NOTE")

    # ---------------- TOP VIEW (XY), above the front view
    TY = FZ + H + 22.0

    def T(x, y):
        return (FX + x, TY + y)

    D.text(msp, "TOP VIEW", *T(L / 2, b + 12), 3.0, "BOTTOM_CENTER")
    D.rect(msp, *T(0, 0), *T(L, b), "OUTLINE")
    D.line(msp, T(t, 0), T(t, b), "OUTLINE")
    for ya, yb in ((0, p.gusset_t), (b - p.gusset_t, b)):
        D.line(msp, T(t + g, ya), T(t + g, yb), "OUTLINE")
        D.line(msp, T(t, yb if ya == 0 else ya), T(t + g, yb if ya == 0 else ya), "OUTLINE")
    drop = model.gusset_support_drop(p)
    D.line(msp, T(t + g, b - p.gusset_t), T(t, b - p.gusset_t - drop), "OUTLINE")
    for xs in p.slot_x:
        slot(msp, T(xs, y0s), T(xs, y1s), r, roof=p.teardrop)
        D.line(msp, T(xs, y0s - r - 3), T(xs, y1s + r * SQ2 + 3), "CENTER")
    for y in (b / 2 - rs, b / 2 + rs * SQ2):
        D.line(msp, T(0, y), T(t, y), "HIDDEN")
    D.line(msp, T(-6, b / 2), T(L + 4, b / 2), "CENTER")
    dim_lin(msp, T(-8, 0), T(0, 0), T(0, b), angle=90)
    dim_lin(msp, T(L + 8, 0), T(p.slot_x[1], y0s), T(p.slot_x[1], y1s), angle=90,
            text="<> TRAVEL")
    dim_lin(msp, T(p.slot_x[1] - 9, 0), T(p.slot_x[1] - r, y0s), T(p.slot_x[1] + r, y0s),
            tol=(0.2, 0.0))
    D.text(msp, f"2x SLOT {p.slot_w:g} +0.2/0 FOR M4, +/-{p.slot_travel:g} ALONG BELT",
           *T(L + 14, b / 2 + 4), 2.3, "MIDDLE_LEFT", "NOTE")
    D.text(msp, "TEARDROP ROOF 45 deg TOWARD +Y (PRINT UP)", *T(L + 14, b / 2 - 1), 2.3,
           "MIDDLE_LEFT", "NOTE")
    D.text(msp, "Y (ALONG BELT)", *T(-6, b + 4), 2.2, "BOTTOM_LEFT", "NOTE")

    # ---------------- RIGHT SIDE VIEW (YZ), viewer at +X, +Y to the right
    SX = FX + L + 55.0

    def S(y, z):
        return (SX + y, FZ + z)

    D.text(msp, "RIGHT VIEW", *S(b / 2, -22), 3.0, "BOTTOM_CENTER")
    D.rect(msp, *S(0, 0), *S(b, H), "OUTLINE")
    D.line(msp, S(0, t), S(b, t), "OUTLINE")
    D.line(msp, S(p.gusset_t, t), S(p.gusset_t, t + g), "OUTLINE")
    D.line(msp, S(0, t + g), S(p.gusset_t, t + g), "OUTLINE")
    D.line(msp, S(b - p.gusset_t, t), S(b - p.gusset_t, t + g), "OUTLINE")
    D.line(msp, S(b - p.gusset_t, t + g), S(b, t + g), "OUTLINE")
    D.line(msp, S(b - p.gusset_t - drop, t), S(b - p.gusset_t, t + g), "OUTLINE")
    sc = S(b / 2, p.sensor_z)
    if p.teardrop:
        teardrop(msp, sc, rs, up=(1, 0))
    else:
        msp.add_circle(sc, rs, dxfattribs={"layer": "OUTLINE"})
    center_cross(msp, sc, rs + 4)
    for y in (y0s - r, y1s + r * SQ2):
        D.line(msp, S(y, 0), S(y, t), "HIDDEN")
    dim_dia(msp, sc, rs, 135, tol=(0.3, 0.0))
    dim_lin(msp, S(0, H + 8), S(0, H), S(b / 2, p.sensor_z))
    dim_lin(msp, S(b + 8, 0), S(b, t), S(b, t + g), angle=90)
    D.text(msp, "M18 x 1 SENSOR, CLAMPED BY 2 NUTS", *S(b + 16, p.sensor_z + 4), 2.3, "MIDDLE_LEFT", "NOTE")
    D.text(msp, "ROOF 45 deg TOWARD +Y (PRINT UP)", *S(b + 16, p.sensor_z - 1), 2.3, "MIDDLE_LEFT", "NOTE")
    D.text(msp, f"GUSSET {p.gusset_t:g} THK, BOTH EDGES", *S(b + 16, t + g / 2), 2.3, "MIDDLE_LEFT", "NOTE")
    D.text(msp, "Y+ GUSSET: 45 deg SUPPORT BELOW", *S(b + 16, t + g / 2 - 5), 2.3, "MIDDLE_LEFT", "NOTE")

    iso_view(msp, model.bracket(p).val(), (330, 205))

    # ---------------- notes
    notes(msp, 20, 76, [
        "NOTES",
        f"1. MATERIAL {PRINT.material}. FDM, {PRINT.nozzle_d} NOZZLE, {PRINT.layer_h} LAYER, {PRINT.perimeters} PERIMETERS,",
        f"   {PRINT.infill_pct}% GYROID INFILL.",
        "2. PRINT ON ITS SIDE: FACE Y=0 ON THE BED, BUILD DIRECTION +Y (AS IN pe_bracket.stl).",
        "   THE L-PROFILE LIES IN THE LAYER PLANE, SO CORNER BENDING RUNS ALONG THE ROADS.",
        f"3. NO SUPPORTS: ALL OVERHANGS <= {PRINT.max_overhang_deg:g} deg (TEARDROP ROOFS, 45 deg GUSSET SUPPORT).",
        f"4. FIT: SLOTS {fmt(p.slot_w)} +0.2/0 = M4 CLEARANCE (ISO 273 MEDIUM); M4 SCREW +",
        f"   ISO 7089 WASHER ({fmt(p.washer_od)} OD). BORE {fmt(p.sensor_hole_d)} +0.3/0 = M18 x 1 CLEARANCE;",
        "   THE FUNCTIONAL BORE IS THE CIRCLE. REAM IF IT PRINTS UNDERSIZE.",
        f"5. SLOTS GIVE +/-{fmt(p.slot_travel)} ALONG THE BELT TO TRIM THE SWITCHING POINT.",
        "6. KEY DIMENSIONS TOLERANCED, OTHERS GENERAL TOL. BREAK SHARP EDGES.",
        "7. DESIGN CHECK: cad/mech/out/design_check.md (cad/mech/check.py).",
        "8. DESIGN FILE ONLY: NOT PRINTED, NOT LOAD TESTED.",
    ], h=2.2, gap=1.5)
    D.text(msp, "X (ACROSS BELT) ->", *F(L / 2, -35), 2.2, "BOTTOM_CENTER", "NOTE")
    return doc


# ------------------------------------------------------------------ jig
def jig_sheet() -> "D.ezdxf.document.Drawing":
    p = JIG
    doc = D.new_doc()
    msp = doc.modelspace()
    D.frame(msp, D.Sheet(
        title="LOAD-CELL DRILL / MARKING JIG",
        subtitle="Pilot holes for the single-point load cell fixed end (weigh platform)",
        drawing_no="P9-MECH-002", sheet=2, sheets=2, scale="1:1", rev="A",
        extra=(("MATERIAL", f"{PRINT.material}, FDM"), ("PROJECTION", "THIRD ANGLE"),
               ("GENERAL TOL", "+/-0.3 UNLESS STATED")),
    ))
    Lx, W, pt, fh, ft = p.plate_len, p.plate_w, p.plate_t, p.fence_h, p.fence_t
    yc = ft + p.hole_row_y
    xc = Lx / 2
    hx = (xc - p.hole_pitch / 2, xc + p.hole_pitch / 2)
    rg = p.guide_d / 2

    # TOP VIEW (XY)
    TX, TY = 60.0, 165.0

    def T(x, y):
        return (TX + x, TY + y)

    D.text(msp, "TOP VIEW", *T(Lx / 2, W + 14), 3.0, "BOTTOM_CENTER")
    D.rect(msp, *T(0, 0), *T(Lx, W), "OUTLINE")
    D.line(msp, T(0, ft), T(Lx, ft), "HIDDEN")
    for x in hx:
        msp.add_circle(T(x, yc), rg, dxfattribs={"layer": "OUTLINE"})
        center_cross(msp, T(x, yc), rg + 3)
    D.rect(msp, *T(xc - p.window_w / 2, yc - p.window_l / 2), *T(xc + p.window_w / 2, yc + p.window_l / 2), "OUTLINE")
    dim_lin(msp, T(0, W + 7), T(0, W), T(Lx, W))
    dim_lin(msp, T(0, -12), T(hx[0], yc), T(hx[1], yc), tol=(0.1,))
    dim_lin(msp, T(Lx + 8, 0), T(Lx, 0), T(Lx, W), angle=90)
    dim_lin(msp, T(Lx + 16, 0), T(Lx, ft), T(hx[1], yc), angle=90, tol=(0.1,))
    dim_dia(msp, T(hx[0], yc), rg, 225, tol=(0.1, 0.0), text="2x <>")
    D.text(msp, "FRAME EDGE REGISTERS ON FENCE FACE (Y = FENCE THK)", *T(0, -20), 2.3, "TOP_LEFT", "NOTE")

    # FRONT VIEW (XZ), below the top view (third angle)
    FZ = TY - 52.0

    def F(x, z):
        return (TX + x, FZ + z)

    D.text(msp, "FRONT VIEW", *F(Lx / 2, -fh - 16), 3.0, "BOTTOM_CENTER")
    # plate and fence front faces are flush (Y = 0): one outline, the step behind is hidden
    D.rect(msp, *F(0, -fh), *F(Lx, pt), "OUTLINE")
    D.line(msp, F(0, 0), F(Lx, 0), "HIDDEN")
    for x in hx:
        for xx in (x - rg, x + rg):
            D.line(msp, F(xx, 0), F(xx, pt), "HIDDEN")
        D.line(msp, F(x, -3), F(x, pt + 3), "CENTER")
    for xx in (xc - p.window_w / 2, xc + p.window_w / 2):
        D.line(msp, F(xx, 0), F(xx, pt), "HIDDEN")
    dim_lin(msp, F(-8, 0), F(0, 0), F(0, pt), angle=90, tol=(0.2,))
    dim_lin(msp, F(-16, 0), F(0, -fh), F(0, pt), angle=90)

    # RIGHT VIEW (YZ)
    SX = TX + Lx + 60.0

    def S(y, z):
        return (SX + y, FZ + z)

    D.text(msp, "RIGHT VIEW", *S(W / 2, -fh - 16), 3.0, "BOTTOM_CENTER")
    pl(msp, [S(0, -fh), S(ft, -fh), S(ft, 0), S(W, 0), S(W, pt), S(0, pt)], close=True)
    D.line(msp, S(yc, -3), S(yc, pt + 3), "CENTER")
    dim_lin(msp, S(0, -fh - 7), S(0, -fh), S(ft, -fh), tol=(0.2,))
    dim_lin(msp, S(0, pt + 7), S(0, pt), S(W, pt))

    iso_view(msp, model.jig(p).val(), (330, 200), view_dir=(1, -1, 1), x_dir=(1, 1, 0))

    notes(msp, 20, 62, [
        "NOTES",
        f"1. MATERIAL {PRINT.material}. FDM, {PRINT.nozzle_d} NOZZLE, {PRINT.layer_h} LAYER. 100% INFILL",
        f"   AROUND THE GUIDES (SLICER MODIFIER), {PRINT.infill_pct}% ELSEWHERE.",
        "2. PRINT UPSIDE DOWN: PLATE TOP FACE ON THE BED, FENCE UP. NO OVERHANGS.",
        f"3. GUIDES {fmt(p.guide_d)} +0.1/0 FOR A 3.0 PILOT DRILL. PILOT / MARKING USE ONLY;",
        "   DRILL TO FINAL SIZE WITHOUT THE JIG.",
        "4. HOLE PITCH AND ROW OFFSET ARE PLACEHOLDERS: SET hole_pitch / hole_row_y IN",
        "   cad/mech/params.py FROM THE LOAD CELL DATASHEET AND REGENERATE.",
        "5. SIGHT WINDOW BETWEEN THE GUIDES FOR SCRIBED CENTRE LINES.",
        "6. DESIGN FILE ONLY: NOT PRINTED.",
    ], h=2.2, gap=1.5)
    return doc


# ------------------------------------------------------------------ iso view
def hlr_edges(shape, view_dir, x_dir, n=24):
    """Visible edges of a shape projected along view_dir (OCC hidden-line removal).

    Returns (sharp, smooth) lists of 2D polylines in the projection plane.
    """
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
    import cadquery as cq

    algo = HLRBRep_Algo()
    algo.Add(shape.wrapped)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*view_dir), gp_Dir(*x_dir))))
    algo.Update()
    algo.Hide()
    h = HLRBRep_HLRToShape(algo)

    def polylines(compound):
        if compound is None or compound.IsNull():
            return []
        out = []
        for e in cq.Shape.cast(compound).Edges():
            pts = e.positions(np.linspace(0, 1, n if e.geomType() != "LINE" else 2))
            out.append([(p.x, p.y) for p in pts])
        return out

    sharp = polylines(h.VCompound()) + polylines(h.OutLineVCompound())
    smooth = polylines(h.Rg1LineVCompound())
    return sharp, smooth


def iso_view(msp, shape, center, scale=1.0, view_dir=(1, -1, 1), x_dir=(1, 1, 0)):
    sharp, smooth = hlr_edges(shape, view_dir, x_dir)
    allp = np.array([p for pl_ in sharp for p in pl_])
    mid = (allp.min(axis=0) + allp.max(axis=0)) / 2
    for layer, group in (("OUTLINE", sharp), ("THIN", smooth)):
        for pl_ in group:
            pts = [(center[0] + scale * (x - mid[0]), center[1] + scale * (y - mid[1])) for x, y in pl_]
            msp.add_lwpolyline(pts, dxfattribs={"layer": layer})
    D.text(msp, "ISOMETRIC VIEW (HIDDEN LINES REMOVED)", center[0], center[1] - scale * (allp[:, 1].max() - allp[:, 1].min()) / 2 - 10,
           3.0, "BOTTOM_CENTER")


SHEETS = {"pe_bracket": bracket_sheet, "lc_jig": jig_sheet}


def build(out: Path = OUT) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = []
    with PdfPages(out / "mech_drawings.pdf", metadata={"CreationDate": None, "Title": "P9 sensor mounts"}) as pdf:
        for name, sheet in SHEETS.items():
            doc = sheet()
            dxf, svg = out / f"{name}_drawing.dxf", out / f"{name}_drawing.svg"
            D.save(doc, dxf, svg, pdf)
            written += [dxf, svg]
    written.append(out / "mech_drawings.pdf")
    return written


if __name__ == "__main__":
    for w in build():
        print("wrote", w.name)
