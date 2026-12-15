"""CadQuery models of the photo-eye bracket and the load-cell drill jig.

Run from the repository root:

    python -m cad.mech.model            # writes cad/mech/out/*.step, *.stl

STEP files are in the functional (as-mounted) frame; STL files are in the
print orientation, ready for a slicer (see cad/mech/params.py).
"""

from __future__ import annotations

import math
from pathlib import Path

import cadquery as cq

from cad.mech.params import BRACKET, JIG, BracketParams, JigParams

OUT = Path(__file__).resolve().parent / "out"
SQ2 = math.sqrt(2.0)


def _teardrop(wp: cq.Workplane, r: float, depth: float, teardrop: bool) -> cq.Workplane:
    """Circle of radius r at the workplane origin, roof pointing to local +x."""
    solid = wp.circle(r).extrude(depth)
    if teardrop:
        c = r / SQ2
        kite = wp.polyline([(0.0, 0.0), (c, c), (r * SQ2, 0.0), (c, -c)]).close().extrude(depth)
        solid = solid.union(kite)
    return solid


def gusset_support_drop(p: BracketParams = BRACKET) -> float:
    """How far below the Y+ gusset the 45 deg support reaches at the inside corner."""
    return p.gusset_leg / SQ2


def gusset_support(p: BracketParams = BRACKET) -> cq.Solid:
    t, yb = p.t, p.b - p.gusset_t
    a = cq.Vector(t + p.gusset_leg, yb, t)
    b_ = cq.Vector(t, yb, t + p.gusset_leg)
    c = cq.Vector(t, yb, t)
    d = cq.Vector(t, yb - gusset_support_drop(p), t)
    faces = [
        cq.Face.makeFromWires(cq.Wire.makePolygon(pts, close=True))
        for pts in ([a, b_, c], [a, c, d], [b_, d, c], [a, d, b_])
    ]
    return cq.Solid.makeSolid(cq.Shell.makeShell(faces)).fix()


def bracket(p: BracketParams = BRACKET) -> cq.Workplane:
    t, b = p.t, p.b
    profile = [(0, 0), (p.base_len, 0), (p.base_len, t), (t, t), (t, p.height), (0, p.height)]
    body = cq.Workplane("XZ").polyline(profile).close().extrude(b)
    bb = body.val().BoundingBox()
    body = body.translate((0, -bb.ymin, 0))  # Y from 0 to b

    near = cq.selectors.NearestToPointSelector
    body = body.edges("|Y").edges(near((t, b / 2, t))).fillet(p.fillet_in)
    for pt in [(0, 0), (p.base_len, 0), (p.base_len, t), (t, p.height), (0, p.height)]:
        body = body.edges("|Y").edges(near((pt[0], b / 2, pt[1]))).fillet(p.edge_round)

    # gussets at both Y edges, flush with the outer faces
    if p.gusset_leg > 0:
        tri = [(t, t), (t + p.gusset_leg, t), (t, t + p.gusset_leg)]
        for y0 in (0.0, b - p.gusset_t):
            g = cq.Workplane("XZ").polyline(tri).close().extrude(p.gusset_t)
            gb = g.val().BoundingBox()
            body = body.union(g.translate((0, y0 - gb.ymin, 0)))
        # The Y+ gusset is printed last, over air. A tetrahedron under it turns its flat
        # underside into a 45 deg slope that starts at the inside corner (rev B).
        body = body.union(cq.Workplane().add(gusset_support(p)))

    # M18 sensor hole: axis X, through the upright, roof towards +Y (print up)
    rs = p.sensor_hole_d / 2
    wp = cq.Workplane("YZ", origin=(-1.0, 0, 0)).center(b / 2, p.sensor_z)
    body = body.cut(_teardrop(wp, rs, t + 2.0, p.teardrop))

    # M4 slots: axis Z, through the base, elongated along Y, roof at the +Y end
    r = p.slot_w / 2
    y0, y1 = b / 2 - p.slot_travel, b / 2 + p.slot_travel
    for xs in p.slot_x:
        base = cq.Workplane("XY", origin=(0, 0, -1.0))
        slot = base.center(xs, (y0 + y1) / 2).rect(p.slot_w, y1 - y0).extrude(t + 2.0)
        slot = slot.union(base.center(xs, y0).circle(r).extrude(t + 2.0))
        # local +x of the rotated workplane points to global +Y
        top = cq.Workplane(cq.Plane(origin=(xs, y1, -1.0), xDir=(0, 1, 0), normal=(0, 0, 1)))
        slot = slot.union(_teardrop(top, r, t + 2.0, p.teardrop))
        body = body.cut(slot)
    return body


def jig(p: JigParams = JIG) -> cq.Workplane:
    plate = cq.Workplane("XY").box(p.plate_len, p.plate_w, p.plate_t, centered=False)
    fence = cq.Workplane("XY").box(p.plate_len, p.fence_t, p.fence_h, centered=False).translate(
        (0, 0, -p.fence_h)
    )
    body = plate.union(fence)
    body = body.edges("|Z").fillet(1.5)

    yc = p.fence_t + p.hole_row_y
    xc = p.plate_len / 2
    holes = (
        cq.Workplane("XY", origin=(0, 0, -1.0))
        .pushPoints([(xc - p.hole_pitch / 2, yc), (xc + p.hole_pitch / 2, yc)])
        .circle(p.guide_d / 2)
        .extrude(p.plate_t + 2.0)
    )
    window = (
        cq.Workplane("XY", origin=(0, 0, -1.0))
        .center(xc, yc)
        .rect(p.window_w, p.window_l)
        .extrude(p.plate_t + 2.0)
    )
    return body.cut(holes).cut(window)


def to_print_frame(name: str, part: cq.Workplane) -> cq.Workplane:
    """Rotate a part from the functional frame into its print orientation (Z = build)."""
    if name == "pe_bracket":
        # Y (along the belt) becomes the build direction; the Y = 0 face is on the bed
        part = part.rotate((0, 0, 0), (1, 0, 0), 90)
    elif name == "lc_jig":
        # upside down: plate top face on the bed, fence up
        part = part.rotate((0, 0, 0), (1, 0, 0), 180)
    bb = part.val().BoundingBox()
    return part.translate((-bb.xmin, -bb.ymin, -bb.zmin))


PARTS = {"pe_bracket": bracket, "lc_jig": jig}


def build(out: Path = OUT) -> dict[str, Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = {}
    for name, fn in PARTS.items():
        part = fn()
        step = out / f"{name}.step"
        stl = out / f"{name}.stl"
        cq.exporters.export(part, str(step), "STEP")
        cq.exporters.export(
            to_print_frame(name, part), str(stl), "STL", tolerance=0.01, angularTolerance=0.1
        )
        written[f"{name}.step"] = step
        written[f"{name}.stl"] = stl
    return written


if __name__ == "__main__":
    for k, v in build().items():
        print(f"wrote {v.relative_to(Path.cwd()) if v.is_relative_to(Path.cwd()) else v}")
