"""Stop, trips and mode changes with the manual functions: what jog, pusher and feeder do
during them and after the release, the reset or the change."""

import time

import pytest

pytestmark = pytest.mark.system


def _manual(cell) -> None:
    cell.cmd("manual")
    cell.wait(lambda t: t["mode"] == "MANUAL", 1.0, "manual")


def _hold_jog(cell, seconds: float, check=None) -> None:
    """Hold the jog button (the HMI refreshes the jog bit); check(io) at every refresh."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        cell.plc.jog(True)
        if check is not None:
            assert check(cell.io()), "condition broke while the jog button was held"
        time.sleep(0.05)


def _jog_running(cell) -> None:
    _manual(cell)
    time.sleep(0.4)  # the previous test may have ended with the jog button held
    _hold_jog(cell, 1.0)
    assert cell.tags()["status"]["jogging"] and cell.io()["m1_run"]
    assert cell.sim()["speed_mm_s"] > 100


def _off(io) -> bool:
    return not io["m1_run"]


def _stop_pb(cell, on: bool) -> None:
    cell.panel(stop_pressed=on)


def _stop_wire(cell, on: bool) -> None:
    if on:
        cell.fault(stuck={"pb_stop_ok": False})
    else:
        cell.clear_faults()


@pytest.mark.parametrize("stop", [_stop_pb, _stop_wire], ids=["button", "wire_break"])
def test_stop_input_stops_jog_and_held_jog_does_not_restart(cell, stop):
    _jog_running(cell)
    stop(cell, True)
    _hold_jog(cell, 0.3)
    _hold_jog(cell, 1.0, _off)
    assert not cell.tags()["status"]["jogging"]
    assert cell.sim()["speed_mm_s"] < 5
    # stop released with the jog button still held: the belt stays off
    stop(cell, False)
    _hold_jog(cell, 1.0, _off)
    assert cell.io()["pb_stop_ok"]
    # jog button released and pressed again: jog works
    time.sleep(0.5)
    _hold_jog(cell, 0.5)
    assert cell.io()["m1_run"]


def test_hmi_stop_stops_jog_until_the_button_is_released(cell):
    _jog_running(cell)
    cell.cmd("stop")
    _hold_jog(cell, 0.1)
    _hold_jog(cell, 1.0, _off)
    time.sleep(0.5)
    _hold_jog(cell, 0.5)
    assert cell.io()["m1_run"]


def test_manual_feed_refused_while_stop_held(cell):
    _manual(cell)
    cell.queue([505])
    cell.panel(stop_pressed=True)
    cell.wait(lambda t: not t["permissive"]["stop_released"], 1.0, "stop PB seen")
    cell.cmd("feed_one")
    cell.hold(lambda t: not cell.io()["feeder_release"], 0.6, "feeder off while stop is held")
    assert cell.sim()["items"] == []
    cell.panel(stop_pressed=False)
    cell.wait(lambda t: t["permissive"]["stop_released"], 1.0, "stop PB released")
    cell.hold(lambda t: not cell.io()["feeder_release"], 0.5, "the refused command is not stored")
    assert cell.sim()["items"] == []
    cell.cmd("feed_one")
    cell.wait_sim(lambda s: len(s["items"]) == 1, 1.0, "item released by a new command")


def test_stop_during_feed_pulse_releases_no_second_item(cell):
    _manual(cell)
    cell.queue([505, 510])
    cell.cmd("feed_one")
    # the plant has released the item, the 300 ms pulse is still on
    cell.wait_sim(lambda s: len(s["items"]) == 1, 0.25, "item released")
    cell.cmd("stop")
    cell.wait(lambda t: not cell.io()["feeder_release"], 0.05, "pulse cancelled")
    cell.hold(lambda t: not cell.io()["feeder_release"], 0.6, "pulse not resumed")
    assert len(cell.sim()["items"]) == 1


def test_manual_pusher_with_stop_held_goes_home_and_does_not_extend(cell):
    _manual(cell)
    cell.cmd("divert_toggle")
    cell.wait(lambda t: cell.io()["div_extended"], 1.0, "pusher out")
    # stop with the pusher extended: valve off, spring returns it
    cell.panel(stop_pressed=True)
    cell.wait(lambda t: not cell.io()["div_extend"] and cell.io()["div_retracted"], 1.0, "pusher home")
    # no new stroke while stop is held, and none after it is released
    cell.cmd("divert_toggle")
    cell.hold(lambda t: not cell.io()["div_extend"], 0.6, "valve off while stop is held")
    cell.panel(stop_pressed=False)
    cell.wait(lambda t: t["permissive"]["stop_released"], 1.0, "stop PB released")
    cell.hold(lambda t: not cell.io()["div_extend"], 0.6, "no stroke without a new command")
    assert "DIVERTER" not in cell.alarms()
    cell.cmd("divert_toggle")
    cell.wait(lambda t: cell.io()["div_extended"], 1.0, "pusher out on a new command")


def _trip_and_clear_cause(cell, trip: str, meanwhile=lambda: time.sleep(0.3)) -> None:
    """Trip the cell with a panel device, then make the device healthy again (no reset yet)."""
    cell.panel(**{trip: True})
    meanwhile()
    assert cell.tags()["step"] == 100 and not cell.io()["m1_run"]
    cell.panel(**{trip: False})
    meanwhile()
    assert cell.tags()["step"] == 100, "the trip stays latched until the reset"


TRIPS = pytest.mark.parametrize("trip", ["estop_pressed", "guard_open"], ids=["estop", "guard"])


@TRIPS
def test_held_jog_does_not_restart_when_a_trip_is_reset(cell, trip):
    _jog_running(cell)
    _trip_and_clear_cause(cell, trip, lambda: _hold_jog(cell, 0.4))
    cell.cmd("reset")
    _hold_jog(cell, 1.0, _off)
    t = cell.tags()
    assert t["step"] == 0 and not t["status"]["tripped"] and t["mode"] == "MANUAL", "the reset was accepted"
    # jog button released and pressed again: jog works
    time.sleep(0.5)
    _hold_jog(cell, 0.5)
    assert cell.io()["m1_run"]


def test_held_jog_does_not_start_when_manual_is_selected(cell):
    time.sleep(0.4)  # the previous test may have ended with the jog button held
    _hold_jog(cell, 0.5, _off)  # auto mode: jog has no effect
    cell.cmd("manual")
    _hold_jog(cell, 1.0, _off)
    assert cell.tags()["mode"] == "MANUAL"
    # jog button released and pressed again: jog works
    time.sleep(0.5)
    _hold_jog(cell, 0.5)
    assert cell.io()["m1_run"]


def test_held_jog_does_not_restart_after_manual_auto_manual(cell):
    _jog_running(cell)
    cell.cmd("auto")
    _hold_jog(cell, 0.2)
    _hold_jog(cell, 0.3, _off)
    assert cell.tags()["mode"] == "AUTO"
    cell.cmd("manual")
    _hold_jog(cell, 1.0, _off)
    assert cell.tags()["mode"] == "MANUAL"
    time.sleep(0.5)
    _hold_jog(cell, 0.5)
    assert cell.io()["m1_run"]


@TRIPS
def test_pusher_and_feeder_do_not_move_when_a_trip_is_reset(cell, trip):
    _manual(cell)
    cell.queue([505, 510])
    cell.cmd("divert_toggle")
    cell.wait(lambda t: cell.io()["div_extended"], 1.0, "pusher out")
    cell.cmd("feed_one")
    cell.wait_sim(lambda s: len(s["items"]) == 1, 0.5, "item released")
    _trip_and_clear_cause(cell, trip)
    # commands given while the trip is active are not stored
    cell.cmd("divert_toggle")
    cell.cmd("feed_one")
    cell.cmd("reset")
    cell.wait(lambda t: t["step"] == 0, 0.5, "reset accepted")
    cell.hold(lambda t: not cell.io()["div_extend"] and not cell.io()["feeder_release"], 1.0, "no motion after the reset")
    assert cell.io()["div_retracted"] and len(cell.sim()["items"]) == 1
    cell.cmd("divert_toggle")
    cell.wait(lambda t: cell.io()["div_extended"], 1.0, "pusher out on a new command")


def test_stop_wire_break_in_auto_stops_sequence(cell):
    """Auto mode: the open stop input ends the sequence in STOPPED (no trip) and blocks a start."""
    cell.queue([500] * 5)
    cell.start()
    cell.fault(stuck={"pb_stop_ok": False})
    t = cell.wait(lambda t: t["step"] == 0, 0.5, "sequence stopped")
    assert not t["status"]["tripped"] and not t["alarms"]
    cell.cmd("start")
    cell.hold(lambda t: t["step"] == 0 and not cell.io()["m1_run"], 1.5, "start refused")
    cell.clear_faults()
    cell.hold(lambda t: t["step"] == 0 and not cell.io()["m1_run"], 0.5, "no restart by itself")
    cell.start()
