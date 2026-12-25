"""Reading facts out of the PLC program and deriving the wiring data."""

import pytest

from instr import lists, model, stsrc
from instr.model import ROOT


@pytest.fixture(scope="module")
def st():
    return stsrc.load(ROOT / "plc" / "st")


@pytest.fixture(scope="module")
def data():
    return model.load()


def test_time_literals():
    assert stsrc.parse_time("T#1500ms") == pytest.approx(1.5)
    assert stsrc.parse_time("T#4s") == 4.0
    assert stsrc.parse_time("T#1h") == 3600.0
    assert stsrc.fmt_time(0.2) == "200 ms" and stsrc.fmt_time(3.0) == "3 s"


def test_plc_address_rule_matches_openplc_offsets():
    assert model.plc_address("DI", 0) == "%IX100.0"
    assert model.plc_address("DI", 8) == "%IX101.0"
    assert model.plc_address("DO", 6) == "%QX100.6"
    assert model.plc_address("AI", 1) == "%IW101"
    assert model.plc_address("AO", 0) == "%QW100"


def test_interlock_terms_are_read_from_the_code(st):
    assert st.terms("RunPermissive") == [("I_EStopOk", False), ("I_GuardClosed", False), ("IoOk", False),
                                         ("TripActive", True)]
    assert ("divPusher.Fault", True) in st.terms("StartPermissive")


def test_constants_and_tuning(st):
    assert st.constants["TRIP_MASK"] == 0x0F3F
    assert st.calls["pidSpeed"].args["Kp"] == "0.08"
    assert st.speed_sp_limits == (200.0, 800.0)
    assert st.defaults == {"H_SpeedSp": 500, "H_WeightMin": 450, "H_WeightMax": 550}
    assert (st.scale_bad_lo_ma, st.scale_bad_hi_ma) == (3.6, 21.0)


def test_alarm_calls(st):
    calls = stsrc.alarm_calls(st)
    assert len(calls) == 14
    assert calls["almAirLow"]["on_delay_s"] == pytest.approx(0.2)
    assert calls["almEStop"]["latching"] and not calls["almWeightSig"]["latching"]
    assert all(c["bit"] == c["ack_bit"] for c in calls.values())


def test_terminals_cables_and_pairs_are_unique(data):
    w = data["wiring"]
    for key in (lambda x: x.address, lambda x: (x.jb_strip, x.jb_terms), lambda x: (x.multicore, x.pair),
                lambda x: (x.marsh_strip, x.marsh_terms), lambda x: x.branch_cable):
        vals = [key(x) for x in w]
        assert len(vals) == len(set(vals))


def test_cause_effect_rows(data, st):
    import sys
    sys.path.insert(0, str(ROOT))
    from cell import tags
    rows = {r["cause"].split(" ")[0]: r for r in lists.cause_effect(data, st, tags)}
    assert rows["ESTOP"]["POWER"] == "H" and rows["ESTOP"]["M101"] == "X"
    assert rows["AIR_LOW"]["PUSH"] == "X" and rows["AIR_LOW"]["START"] == "X"
    assert rows["WEIGHT_SIGNAL"]["FAULTED"] == "" and rows["WEIGHT_SIGNAL"]["AMBER"] == "X"
    stop = next(r for r in rows.values() if "[I_PbStop]" in r["cause"])
    assert stop["STOPPED"] == "X" and stop["START"] == "X" and stop["MANUAL"] == "X"
    assert stop["FAULTED"] == ""
