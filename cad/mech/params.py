"""Parameters for the sensor mounts. All lengths in mm.

Coordinates of the photo-eye bracket (functional frame, as mounted):
  X  across the belt (the light beam runs along X),
  Y  along the belt (direction of travel),
  Z  up.
The bracket is an L: a base flange in the XY plane bolted to the top of the
conveyor side frame, and an upright in the YZ plane at X = 0..t that carries an
M18 barrel photo-eye. Two slots in the base let the bracket slide along Y to
trim the switching point.

Print frame: the part is printed lying on its side, Y vertical (build
direction), so the L profile lies in the layer plane and the bending stress at
the inside corner runs along the extrusion roads, not across layer bonds.
Every through-feature then has a horizontal axis, so holes get a teardrop
roof that points up (+Y) and keeps all overhangs at or below 45 degrees.

Values marked ASSUMPTION are design inputs, not measurements; replace them
with the selected parts' datasheet values.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class BracketParams:
    t: float = 5.0  # wall thickness of base and upright
    b: float = 40.0  # width along the belt (Y), also the print height
    base_len: float = 50.0  # base flange length along X (from upright outer face)
    height: float = 65.0  # overall height along Z
    fillet_in: float = 4.0  # inside corner fillet radius (stress relief)
    edge_round: float = 1.0  # outside corner radius of the L profile
    # Two triangular gussets at the Y edges (rev B). Rev A (no gussets) failed the
    # LC1 alignment check: 0.18 deg tilt, 1.6 mm beam offset at 500 mm.
    gusset_t: float = 4.0  # along Y; the Y = 0 gusset is the first layers on the bed
    gusset_leg: float = 20.0  # leg length along X and along Z from the inside corner

    # M18 barrel sensor, fixed with two nuts through the upright
    sensor_hole_d: float = 18.5  # clearance for M18 x 1 thread
    sensor_z: float = 42.0  # sensor axis height above base underside
    nut_envelope_d: float = 32.0  # ASSUMPTION: sensor nut + washer envelope

    # M4 fixing: two slots along Y for +/- slot_travel adjustment
    slot_w: float = 4.5  # M4 clearance, ISO 273 medium series
    slot_travel: float = 5.0  # +/- travel from the nominal position
    slot_x: tuple[float, float] = (20.0, 38.0)  # slot centre lines from X = 0
    washer_od: float = 9.0  # ISO 7089 M4 plain washer outside diameter

    teardrop: bool = True  # teardrop roofs on horizontal holes (print frame)


@dataclass(frozen=True)
class JigParams:
    """Drill / marking jig for the load cell's fixed-end holes in the frame.

    A single-point load cell is bolted at one end to the frame and at the other
    end to the weigh platform. The jig registers against the frame edge with a
    fence and guides a pilot drill for the two fixed-end holes, so the cell
    sits square to the belt. Printed parts wear under a drill: this is a
    pilot / marking jig, the final hole is drilled without it.

    Frame: X along the frame edge, Y away from the edge, Z up. The plate lies
    on the frame top face, the fence hangs down along the frame's outer face.
    It is printed upside down (plate top face on the bed, fence up), so the
    guide holes are vertical and nothing overhangs.
    """

    plate_len: float = 70.0  # along the frame edge (X)
    plate_w: float = 40.0  # away from the frame edge (Y)
    plate_t: float = 8.0  # also the drill guide length
    fence_h: float = 10.0  # fence depth below the plate underside
    fence_t: float = 4.0
    hole_pitch: float = 25.0  # ASSUMPTION: load-cell fixed-end hole pitch (datasheet)
    hole_row_y: float = 20.0  # ASSUMPTION: hole row distance from the frame edge
    guide_d: float = 3.2  # pilot drill guide (3.0 mm drill + print clearance)
    window_w: float = 12.0  # sight window between the holes, width along X
    window_l: float = 16.0  # sight window length along Y


@dataclass(frozen=True)
class PrintParams:
    material: str = "PETG"
    density_g_cm3: float = 1.27  # ASSUMPTION: typical PETG filament datasheet value
    nozzle_d: float = 0.4
    layer_h: float = 0.2
    perimeters: int = 4
    infill_pct: int = 40
    max_overhang_deg: float = 45.0  # rule of thumb for unsupported FDM overhangs
    min_wall: float = 2.0  # >= 5 extrusion widths at 0.4 mm


@dataclass(frozen=True)
class LoadParams:
    """Loads and material values for the hand calculation (all ASSUMPTIONS)."""

    e_nominal_mpa: float = 2000.0  # PETG tensile modulus, typical datasheet value
    e_print_factor: float = 0.7  # knock-down for FDM (infill, road bonding)
    sy_nominal_mpa: float = 50.0  # PETG tensile yield, typical datasheet value
    sy_print_factor: float = 0.5  # knock-down for FDM and long-term creep
    kt_assumed: float = 2.0  # stress concentration at the inside fillet (conservative)
    sensor_mass_kg: float = 0.10  # M18 sensor + two nuts + cable stub
    sensor_cg_offset: float = 30.0  # sensor CG from upright mid-plane along X
    bump_force_n: float = 10.0  # accidental push / cable tug on the sensor, along X
    beam_span: float = 500.0  # beam length to the opposite receiver / reflector
    g: float = 9.81


BRACKET = BracketParams()
JIG = JigParams()
PRINT = PrintParams()
LOADS = LoadParams()


def as_dict() -> dict:
    return {
        "bracket": asdict(BRACKET),
        "jig": asdict(JIG),
        "print": asdict(PRINT),
        "loads": asdict(LOADS),
    }
