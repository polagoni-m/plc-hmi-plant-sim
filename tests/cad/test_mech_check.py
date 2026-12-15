"""Sensor mount design check: committed results match a fresh hand calculation and pass."""

import json
from pathlib import Path

import pytest

pytest.importorskip("cadquery")

from cad.mech import check  # noqa: E402
from cad.mech.params import BRACKET  # noqa: E402

RESULTS = json.loads((Path(check.__file__).resolve().parent / "out" / "design_check.json").read_text())


def test_committed_check_passes():
    assert RESULTS["all_pass"]
    assert all(c["pass"] for c in RESULTS["checks"])


def test_hand_calc_matches_committed():
    assert check.bracket_deflection() == RESULTS["parts"]["pe_bracket"]["hand_calc"]
    assert check.bracket_deflection(gussets=False) == RESULTS["parts"]["pe_bracket"]["hand_calc_rev_a_no_gussets"]


def test_rev_a_without_gussets_fails_alignment_and_rev_b_passes():
    a = check.bracket_deflection(gussets=False)["LC1_beam_offset_at_span_mm"]
    b = check.bracket_deflection()["LC1_beam_offset_at_span_mm"]
    assert a >= 1.0 > b


def test_section_reduces_to_plate_without_ribs():
    i, c = check.section(40.0, 5.0, 4.0, 0.0)
    assert i == pytest.approx(40.0 * 5.0**3 / 12)
    assert c == pytest.approx(2.5)


def test_cantilever_tip_matches_closed_form():
    # with no gussets and no hole effect over the lever, LC2 upright deflection -> F L^3 / 3EI
    d = check.bracket_deflection(gussets=False, n=4000)
    rs = BRACKET.sensor_hole_d / 2
    e, i = d["E_used_MPa"], d["I_plate_mm4"]
    f, L = d["LC2_force_N"], d["lever_mm"]
    closed = f * L**3 / (3 * e * i)
    # the reduced section over the hole radius adds a little; it must be small and positive
    assert closed <= d["LC2_deflection_upright_mm"] < closed * 1.05
    assert rs < L


def test_ligaments_and_overhang_from_model():
    res = RESULTS["parts"]["pe_bracket"]
    assert min(res["ligaments_mm"].values()) >= 2.0
    assert res["mesh"]["area_over_limit_mm2"] == 0.0
