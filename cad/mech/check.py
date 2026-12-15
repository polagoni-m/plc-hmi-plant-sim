"""Design check for the sensor mounts: wall thickness, printability, mass, deflection.

    python -m cad.mech.check            # writes cad/mech/out/design_check.{json,md}

Everything is computed from cad/mech/params.py and the exported models. The
deflection estimate is a hand calculation (Euler-Bernoulli cantilevers), not
FEA. All load and material values are explicit ASSUMPTIONS in params.py.
The script exits non-zero if any check fails.
"""

from __future__ import annotations

import json
import math
import struct
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np

from cad.mech import model
from cad.mech.params import BRACKET, JIG, LOADS, PRINT, as_dict

OUT = model.OUT
SQ2 = math.sqrt(2.0)


# ---------------------------------------------------------------- mesh helpers
def read_stl(path: Path) -> np.ndarray:
    """Return triangles as an (n, 3, 3) array; ASCII or binary STL."""
    data = path.read_bytes()
    if data[:5] == b"solid" and b"facet" in data[:512]:
        vals = [
            [float(x) for x in line.split()[1:4]]
            for line in data.decode().splitlines()
            if line.strip().startswith("vertex")
        ]
        return np.array(vals).reshape(-1, 3, 3)
    n = struct.unpack("<I", data[80:84])[0]
    rec = np.frombuffer(data[84 : 84 + 50 * n], dtype=np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]))
    return rec["v"].astype(float).reshape(-1, 3, 3)


def mesh_stats(tris: np.ndarray, layer_h: float, max_overhang: float) -> dict:
    """Overhang statistics in the print frame (+Z = build direction).

    Overhang angle of a downward-facing facet = angle between the facet and the
    vertical. Facets on the build plate (z within one layer of z_min) are
    excluded: they sit on the bed.
    """
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    cross = np.cross(b - a, c - a)
    area2 = np.linalg.norm(cross, axis=1)
    keep = area2 > 1e-12
    tris, cross, area2 = tris[keep], cross[keep], area2[keep]
    n = cross / area2[:, None]
    area = area2 / 2
    signed_vol = float(np.einsum("ij,ij->i", tris[:, 0], cross).sum() / 6.0)

    zmin = tris[:, :, 2].min()
    on_bed = tris[:, :, 2].max(axis=1) < zmin + layer_h
    down = (n[:, 2] < -1e-9) & ~on_bed
    ang = np.degrees(np.arcsin(np.clip(-n[:, 2], 0, 1)))  # 0 = vertical wall, 90 = flat ceiling
    over = down & (ang > max_overhang + 0.5)  # 0.5 deg tolerance for tessellation
    return {
        "triangles": int(len(tris)),
        "mesh_volume_mm3": round(signed_vol, 1),
        "bed_contact_area_mm2": round(float(area[on_bed & (n[:, 2] < -0.99)].sum()), 1),
        "max_overhang_deg": round(float(ang[down].max()) if down.any() else 0.0, 2),
        "area_over_limit_mm2": round(float(area[over].sum()), 2),
        "print_height_mm": round(float(tris[:, :, 2].max() - zmin), 2),
    }


# ---------------------------------------------------------------- bracket
def bracket_ligaments() -> dict[str, float]:
    p = BRACKET
    rs, r = p.sensor_hole_d / 2, p.slot_w / 2
    apex_s = rs * SQ2 if p.teardrop else rs
    apex_m = r * SQ2 if p.teardrop else r
    return {
        "base / upright thickness t": p.t,
        "slot 2 to base end": p.base_len - p.slot_x[1] - r,
        "slot 1 to slot 2": p.slot_x[1] - p.slot_x[0] - p.slot_w,
        "slot 1 to upright inner face": p.slot_x[0] - r - p.t,
        "slot low end to Y- edge": p.b / 2 - p.slot_travel - r,
        "slot teardrop apex to Y+ edge": p.b - (p.b / 2 + p.slot_travel + apex_m),
        "sensor hole to upright top": p.height - p.sensor_z - rs,
        "sensor hole to Y- edge": p.b / 2 - rs,
        "sensor teardrop apex to Y+ edge": p.b - (p.b / 2 + apex_s),
        "sensor hole to base top face": p.sensor_z - rs - p.t,
        "gusset thickness": p.gusset_t,
    }


def washer_support_gap(n: int = 720) -> float:
    """Smallest gap along Y between the M4 washer (bolt at the +Y end of slot 1) and
    the sloped support under the Y+ gusset, measured on the base top face."""
    p = BRACKET
    yb = p.b - p.gusset_t
    drop = model.gusset_support_drop(p)
    xc, yc, r = p.slot_x[0], p.b / 2 + p.slot_travel, p.washer_od / 2
    gap = math.inf
    for k in range(n):
        a = 2 * math.pi * k / n
        x, y = xc + r * math.cos(a), yc + r * math.sin(a)
        if p.t <= x <= p.t + p.gusset_leg:
            gap = min(gap, yb - drop * (1 - (x - p.t) / p.gusset_leg) - y)
    return gap


def bracket_clearances() -> dict[str, dict]:
    p = BRACKET
    return {
        "M4 washer clear of the inside fillet": {
            "available": p.slot_x[0] - p.t - p.fillet_in,
            "required": p.washer_od / 2,
        },
        "sensor nut envelope clear of base + fillet": {
            "available": p.sensor_z - p.t - p.fillet_in,
            "required": p.nut_envelope_d / 2,
        },
        "sensor nut envelope fits upright width": {
            "available": p.b,
            "required": p.nut_envelope_d,
        },
        "sensor nut envelope clear of the gussets": {
            "available": math.hypot(p.b / 2 - p.gusset_t, p.sensor_z - (p.t + p.gusset_leg)),
            "required": p.nut_envelope_d / 2,
        },
        "M4 washer clear of the Y- gusset": {
            "available": p.b / 2 - p.slot_travel - p.gusset_t,
            "required": p.washer_od / 2,
        },
        "M4 washer clear of the Y+ gusset support (slot at +travel)": {
            "available": washer_support_gap(),
            "required": 0.0,
        },
        "sensor nut envelope below upright top": {
            "available": p.height - p.sensor_z,
            "required": p.nut_envelope_d / 2,
        },
    }


def section(width: float, t: float, rib_t: float, rib_d: float) -> tuple[float, float]:
    """Plate (width x t) plus two ribs (rib_t thick, rib_d deep on the inner face).

    Returns (I about the composite centroid, distance to the extreme fibre).
    The plate occupies 0..t through the thickness, the ribs t..t+rib_d.
    """
    a_p, a_r = width * t, 2 * rib_t * rib_d
    xc = (a_p * t / 2 + a_r * (t + rib_d / 2)) / (a_p + a_r)
    i = width * t**3 / 12 + a_p * (t / 2 - xc) ** 2
    i += 2 * (rib_t * rib_d**3 / 12) + a_r * (t + rib_d / 2 - xc) ** 2
    return i, max(xc, t + rib_d - xc)


def bracket_deflection(gussets: bool = True, n: int = 2000) -> dict:
    """Hand calculation, Euler-Bernoulli with a variable section, integrated numerically.

    Upright: cantilever from the base top face (s = 0) to the sensor axis
    (s = lever). Over s < gusset_leg the section is the plate plus two gusset
    ribs whose depth falls linearly to zero; over the sensor hole radius the
    plate is reduced by the hole. Base flange: cantilever from the upright inner
    face to the first bolt line, clamped there, with the same gusset ribs.
    Rotation = integral of M/EI; deflection at the sensor = integral of
    M(s) (lever - s)/EI (unit-load method) plus the base rotation x lever.
    Both gussets are taken as plain ribs of gusset_t; the 45 deg support under
    the Y+ gusset is ignored, which makes the estimate conservative.
    """
    p, L = BRACKET, LOADS
    e = L.e_nominal_mpa * L.e_print_factor  # N/mm^2
    s_allow = L.sy_nominal_mpa * L.sy_print_factor
    rs = p.sensor_hole_d / 2
    d_eff = rs + (rs * SQ2 if p.teardrop else rs)  # hole width along Y incl. roof
    leg = p.gusset_leg if gussets else 0.0
    lever = p.sensor_z - p.t
    a = p.slot_x[0] - p.t

    def upright(s: float) -> tuple[float, float]:
        rib = max(leg - s, 0.0)
        width = p.b - d_eff if s > lever - rs else p.b
        return section(width, p.t, p.gusset_t, rib)

    w = L.sensor_mass_kg * L.g
    m1 = w * L.sensor_cg_offset  # LC1: constant moment from the offset sensor weight
    f = L.bump_force_n  # LC2: horizontal force at the sensor axis

    ds = lever / n
    th1 = d2 = 0.0
    sig1 = sig2 = 0.0
    for k in range(n):
        s = (k + 0.5) * ds
        i, c = upright(s)
        th1 += m1 / (e * i) * ds
        m2 = f * (lever - s)
        d2 += m2 * (lever - s) / (e * i) * ds
        sig1 = max(sig1, m1 * c / i)
        sig2 = max(sig2, m2 * c / i)

    dx = a / n
    thb1 = thb2 = 0.0
    m2_root = f * lever
    for k in range(n):
        x = (k + 0.5) * dx
        i, c = section(p.b, p.t, p.gusset_t, max(leg - x, 0.0))
        thb1 += m1 / (e * i) * dx
        thb2 += m2_root / (e * i) * dx
        sig2 = max(sig2, m2_root * c / i)
    th1 += thb1
    d_base = thb2 * lever
    i_root, _ = section(p.b, p.t, p.gusset_t, leg)
    peak = sig2 * L.kt_assumed

    return {
        "E_used_MPa": e,
        "allowable_stress_MPa": s_allow,
        "gussets": gussets,
        "I_plate_mm4": round(p.b * p.t**3 / 12, 2),
        "I_root_with_gussets_mm4": round(i_root, 2),
        "lever_mm": lever,
        "base_arm_mm": a,
        "LC1_sensor_weight_N": round(w, 3),
        "LC1_moment_Nmm": round(m1, 2),
        "LC1_tilt_deg": round(math.degrees(th1), 4),
        "LC1_beam_offset_at_span_mm": round(th1 * L.beam_span, 3),
        "LC1_max_stress_MPa": round(sig1, 3),
        "LC2_force_N": f,
        "LC2_deflection_upright_mm": round(d2, 4),
        "LC2_deflection_base_rotation_mm": round(d_base, 4),
        "LC2_deflection_total_mm": round(d2 + d_base, 4),
        "LC2_max_stress_nominal_MPa": round(sig2, 3),
        "LC2_max_stress_peak_MPa": round(peak, 3),
        "LC2_safety_factor": round(s_allow / peak, 2),
    }


# ---------------------------------------------------------------- jig
def jig_ligaments() -> dict[str, float]:
    p = JIG
    r = p.guide_d / 2
    yc = p.fence_t + p.hole_row_y
    xc = p.plate_len / 2
    x_hole = xc - p.hole_pitch / 2
    return {
        "plate thickness": p.plate_t,
        "fence thickness": p.fence_t,
        "guide hole to sight window": (xc - p.window_w / 2) - (x_hole + r),
        "guide hole to plate end": x_hole - r,
        "guide hole to far edge": p.plate_w - (yc + r),
        "sight window to far edge": p.plate_w - (yc + p.window_l / 2),
        "sight window to fence face": (yc - p.window_l / 2) - p.fence_t,
    }


# ---------------------------------------------------------------- run
def run(out: Path = OUT) -> dict:
    files = model.build(out)
    pr = PRINT
    res: dict = {"params": as_dict(), "parts": {}, "checks": []}

    def check(name: str, ok: bool, detail: str):
        res["checks"].append({"check": name, "pass": bool(ok), "detail": detail})

    for name, fn in model.PARTS.items():
        solid = fn().val()
        vol = solid.Volume()
        tris = read_stl(files[f"{name}.stl"])
        ms = mesh_stats(tris, pr.layer_h, pr.max_overhang_deg)
        bb = solid.BoundingBox()
        part = {
            "brep_volume_mm3": round(vol, 1),
            "solid_mass_g": round(vol / 1000.0 * pr.density_g_cm3, 1),
            "bbox_mm": [round(bb.xlen, 2), round(bb.ylen, 2), round(bb.zlen, 2)],
            "valid_brep": bool(solid.isValid()),
            "mesh": ms,
        }
        res["parts"][name] = part
        check(f"{name}: valid solid", solid.isValid(), "OCC BRep check")
        rel = abs(ms["mesh_volume_mm3"] - vol) / vol
        check(
            f"{name}: STL closed and outward",
            ms["mesh_volume_mm3"] > 0 and rel < 0.01,
            f"mesh volume {ms['mesh_volume_mm3']} vs BRep {round(vol, 1)} mm3 ({rel * 100:.2f} %)",
        )
        check(
            f"{name}: overhangs <= {pr.max_overhang_deg:.0f} deg",
            ms["area_over_limit_mm2"] == 0.0,
            f"max {ms['max_overhang_deg']} deg, {ms['area_over_limit_mm2']} mm2 over the limit",
        )

    lig_b = {k: round(v, 3) for k, v in bracket_ligaments().items()}
    lig_j = {k: round(v, 3) for k, v in jig_ligaments().items()}
    res["parts"]["pe_bracket"]["ligaments_mm"] = lig_b
    res["parts"]["lc_jig"]["ligaments_mm"] = lig_j
    for part, lig in (("pe_bracket", lig_b), ("lc_jig", lig_j)):
        k = min(lig, key=lig.get)
        check(
            f"{part}: min wall >= {pr.min_wall} mm",
            lig[k] >= pr.min_wall,
            f"thinnest: {k} = {lig[k]} mm",
        )
    smallest_hole = min(BRACKET.slot_w, BRACKET.sensor_hole_d, JIG.guide_d)
    check(
        "min hole >= 4 extrusion widths",
        smallest_hole >= 4 * pr.nozzle_d,
        f"smallest hole {smallest_hole} mm, nozzle {pr.nozzle_d} mm",
    )

    clr = {k: {kk: round(vv, 3) for kk, vv in v.items()} for k, v in bracket_clearances().items()}
    res["parts"]["pe_bracket"]["clearances_mm"] = clr
    for k, v in clr.items():
        check(f"pe_bracket: {k}", v["available"] >= v["required"], f"{v['available']} >= {v['required']} mm")

    d = bracket_deflection()
    res["parts"]["pe_bracket"]["hand_calc"] = d
    # rev A (same bracket without gussets) kept for the record of the design iteration
    res["parts"]["pe_bracket"]["hand_calc_rev_a_no_gussets"] = bracket_deflection(gussets=False)
    check(
        "pe_bracket: LC1 beam offset < 1 mm at span",
        d["LC1_beam_offset_at_span_mm"] < 1.0,
        f"{d['LC1_beam_offset_at_span_mm']} mm at {LOADS.beam_span} mm ({d['LC1_tilt_deg']} deg)",
    )
    check(
        "pe_bracket: LC2 stress safety factor >= 2",
        d["LC2_safety_factor"] >= 2.0,
        f"peak {d['LC2_max_stress_peak_MPa']} MPa vs allowable {d['allowable_stress_MPa']} MPa",
    )
    res["all_pass"] = all(c["pass"] for c in res["checks"])

    (out / "design_check.json").write_text(json.dumps(res, indent=2) + "\n")
    (out / "design_check.md").write_text(render_md(res))
    return res


def render_md(res: dict) -> str:
    L, P = LOADS, PRINT
    pb, pj = res["parts"]["pe_bracket"], res["parts"]["lc_jig"]
    d = pb["hand_calc"]
    lines = [
        "# Sensor mount design check",
        "",
        "Generated by `python -m cad.mech.check` from `cad/mech/params.py` and the exported",
        "models. Hand calculation only (no FEA). Design files only: nothing here was printed",
        "or load tested.",
        "",
        "## Results",
        "",
        "| Check | Result | Detail |",
        "|---|---|---|",
    ]
    for c in res["checks"]:
        lines.append(f"| {c['check']} | {'PASS' if c['pass'] else 'FAIL'} | {c['detail']} |")
    lines += [
        "",
        "## Parts",
        "",
        "| Part | Bounding box (mm) | Volume (mm3) | Solid mass (g) | Print height (mm) | Max overhang (deg) |",
        "|---|---|---|---|---|---|",
    ]
    for name, p in res["parts"].items():
        bb = " x ".join(str(v) for v in p["bbox_mm"])
        lines.append(
            f"| {name} | {bb} | {p['brep_volume_mm3']} | {p['solid_mass_g']} | "
            f"{p['mesh']['print_height_mm']} | {p['mesh']['max_overhang_deg']} |"
        )
    lines += [
        "",
        f"Solid mass = volume x {P.density_g_cm3} g/cm3 (assumed PETG density). It is an upper",
        f"bound: with {P.perimeters} perimeters and {P.infill_pct} % infill the part is lighter;",
        "the slicer gives the real filament mass.",
        "",
        "## Wall and ligament thickness (mm)",
        "",
        "| Part | Ligament | mm |",
        "|---|---|---|",
    ]
    for name in ("pe_bracket", "lc_jig"):
        for k, v in res["parts"][name]["ligaments_mm"].items():
            lines.append(f"| {name} | {k} | {v} |")
    lines += [
        "",
        "## Bracket hand calculation",
        "",
        "Assumptions (all in `cad/mech/params.py`, `LoadParams`):",
        "",
        f"- E = {L.e_nominal_mpa:.0f} MPa nominal x {L.e_print_factor} print knock-down = {d['E_used_MPa']:.0f} MPa.",
        f"- Allowable stress = {L.sy_nominal_mpa:.0f} MPa yield x {L.sy_print_factor} = {d['allowable_stress_MPa']:.0f} MPa"
        f" (print, creep); stress concentration at the inside fillet taken as Kt = {L.kt_assumed}.",
        f"- LC1, alignment: sensor + nuts + cable stub {L.sensor_mass_kg} kg with its centre of gravity"
        f" {L.sensor_cg_offset:.0f} mm from the upright mid-plane. Beam span {L.beam_span:.0f} mm.",
        f"- LC2, strength: {L.bump_force_n:.0f} N horizontal push or cable tug on the sensor along X.",
        "- Upright: cantilever from the base top face to the sensor axis; reduced section over the",
        "  hole radius. Base flange: cantilever from the upright inner face to the first bolt line,",
        "  clamped there. Bolt joint, conveyor frame, fillet stiffening and shear deflection are",
        "  ignored (the first three make the real part stiffer, the last is small at L/t > 5).",
        "",
        "| Quantity | Value |",
        "|---|---|",
    ]
    for k, v in d.items():
        lines.append(f"| {k} | {v} |")
    da = pb["hand_calc_rev_a_no_gussets"]
    lines += [
        "",
        "Design iteration: rev A, the same bracket without gussets, gives an LC1 tilt of"
        f" {da['LC1_tilt_deg']} deg ({da['LC1_beam_offset_at_span_mm']} mm at the beam span)"
        f" and an LC2 deflection of {da['LC2_deflection_total_mm']} mm. It failed the"
        " < 1 mm alignment criterion, so rev B adds the two edge gussets.",
    ]
    lines += [
        "",
        "## Print settings used for the checks",
        "",
        f"{P.material}, {P.nozzle_d} mm nozzle, {P.layer_h} mm layers, {P.perimeters} perimeters,"
        f" {P.infill_pct} % infill. Overhang limit {P.max_overhang_deg:.0f} deg from vertical;"
        f" minimum wall {P.min_wall} mm.",
        "",
        f"Overall: **{'PASS' if res['all_pass'] else 'FAIL'}**",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    r = run()
    for c in r["checks"]:
        print(f"{'PASS' if c['pass'] else 'FAIL'}  {c['check']}: {c['detail']}")
    print("ALL PASS" if r["all_pass"] else "FAILED")
    sys.exit(0 if r["all_pass"] else 1)
