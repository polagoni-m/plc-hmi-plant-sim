"""Interlocks / permissives: things the PLC must refuse to do."""

import time

import pytest

pytestmark = pytest.mark.system


def _start_refused(cell, why: str) -> None:
    cell.cmd("start")
    cell.hold(lambda t: t["step"] in (0, 100) and not t["status"]["motor_running"], 1.5, why)
    assert not cell.io()["m1_run"]


def test_start_blocked_by_open_guard(cell):
    cell.panel(guard_open=True)
    t = cell.wait(lambda t: "GUARD_OPEN" in cell.alarms(), 1.0, "guard alarm")
    assert not t["permissive"]["guard_closed"]
    cell.reset_and_ack()
    assert "GUARD_OPEN" in cell.alarms(), "reset must not clear a guard alarm while the guard is open"
    _start_refused(cell, "guard open")
    cell.panel(guard_open=False)
    cell.reset_until_clear()
    cell.wait(lambda t: t["status"]["ready"], 1.0, "ready after closing guard")
    cell.start()


def test_start_blocked_by_low_air(cell):
    cell.fault(air_loss=True)
    t = cell.wait(lambda t: "AIR_LOW" in cell.alarms(), 1.5, "air alarm")
    assert not t["permissive"]["air_ok"]
    _start_refused(cell, "no air")


def test_start_blocked_while_stop_button_held(cell):
    cell.panel(stop_pressed=True)
    cell.wait(lambda t: not t["permissive"]["stop_released"], 1.0, "stop PB seen")
    _start_refused(cell, "stop PB held")
    cell.panel(stop_pressed=False)
    cell.wait(lambda t: t["permissive"]["stop_released"], 1.0, "stop PB released")
    cell.start()


def test_start_refused_in_manual_mode(cell):
    cell.cmd("manual")
    t = cell.wait(lambda t: t["mode"] == "MANUAL", 1.0, "manual")
    assert not t["permissive"]["auto_mode"]
    _start_refused(cell, "manual mode")


def test_mode_change_refused_while_running(cell):
    cell.queue([500] * 3)
    cell.start()
    cell.cmd("manual")
    time.sleep(0.3)
    assert cell.tags()["mode"] == "AUTO"


def test_guard_opened_while_running_trips_line(cell):
    cell.queue([500] * 5)
    cell.start()
    cell.panel(guard_open=True)
    t = cell.wait(lambda t: t["step"] == 100, 1.0, "trip")
    assert "GUARD_OPEN" in cell.alarms()
    io = cell.io()
    assert not io["m1_run"] and not io["feeder_release"] and not io["div_extend"]
    assert io["lamp_red"]
    cell.wait_sim(lambda s: s["speed_mm_s"] < 5, 2.0, "belt stopped")


def test_jog_only_in_manual_mode_with_dead_man(cell):
    # auto mode: jog request ignored
    cell.plc.jog(True)
    time.sleep(0.3)
    assert not cell.io()["m1_run"]
    cell.cmd("manual")
    cell.wait(lambda t: t["mode"] == "MANUAL", 1.0, "manual")
    time.sleep(0.4)  # a jog button pressed in auto mode has to be released first
    # held: the HMI refreshes the jog bit every 100 ms
    end = time.monotonic() + 1.0
    while time.monotonic() < end:
        cell.plc.jog(True)
        time.sleep(0.1)
    t = cell.tags()
    assert t["status"]["jogging"] and t["status"]["motor_running"]
    assert cell.sim()["speed_mm_s"] > 100
    # released / HMI connection lost: no more refreshes -> belt stops
    t_release = time.monotonic()
    cell.wait(lambda t: not cell.io()["m1_run"], 1.0, "jog dead-man stop")
    assert time.monotonic() - t_release < 0.6


def test_manual_feed_refused_when_infeed_occupied(cell):
    cell.cmd("manual")
    cell.wait(lambda t: t["mode"] == "MANUAL", 1.0, "manual")
    cell.post("/items/add", {"weight_g": 500, "x": 0.15})
    cell.wait(lambda t: cell.io()["pe_infeed"], 1.0, "infeed blocked")
    cell.cmd("feed_one")
    time.sleep(0.5)
    assert len(cell.sim()["items"]) == 1, "feeder must not release onto an occupied infeed"
    cell.post("/items/clear")
    cell.wait(lambda t: not cell.io()["pe_infeed"], 1.0, "infeed clear")
    cell.queue([505])
    cell.cmd("feed_one")
    cell.wait_sim(lambda s: len(s["items"]) == 1, 1.0, "item released")


def test_manual_feed_checks_infeed_again_after_a_cancelled_pulse(cell):
    """A stop cancels a feeder pulse, then the infeed eye is blocked and feed is commanded
    again inside the 300 ms of the first pulse: the feeder must stay off."""
    cell.cmd("manual")
    cell.wait(lambda t: t["mode"] == "MANUAL", 1.0, "manual")
    for _ in range(5):
        t0 = time.monotonic()
        cell.cmd("feed_one")
        cell.cmd("stop")
        cell.fault(stuck={"pe_infeed": True})
        while not cell.io()["pe_infeed"]:
            assert time.monotonic() - t0 < 1.0, "infeed eye not seen by the PLC"
        cell.cmd("feed_one")
        in_time = time.monotonic() - t0 < 0.25
        cell.hold(lambda t: not cell.io()["feeder_release"], 0.5, "feeder off with the infeed occupied")
        if in_time:
            return
        cell.clear_faults()
        cell.wait(lambda t: not cell.io()["pe_infeed"], 1.0, "infeed clear")
    pytest.fail("the second command never fell inside the first pulse (host too slow)")


def test_manual_pusher_stays_home_after_a_short_air_loss(cell):
    """Air lost for less than the 200 ms alarm delay: no trip, and no new stroke when it returns."""
    cell.cmd("manual")
    cell.wait(lambda t: t["mode"] == "MANUAL", 1.0, "manual")
    cell.cmd("divert_toggle")
    cell.wait(lambda t: cell.io()["div_extended"], 1.0, "pusher out")
    cell.fault(air_loss=True)
    cell.wait(lambda t: not cell.io()["div_extend"], 0.15, "valve off without air")
    cell.fault(air_loss=False)
    cell.wait(lambda t: cell.io()["air_ok"], 0.5, "air back")
    cell.hold(lambda t: not cell.io()["div_extend"], 0.6, "no stroke without a new command")
    assert cell.io()["div_retracted"] and not cell.tags()["alarms"], "too short for the air alarm"
    cell.cmd("divert_toggle")
    cell.wait(lambda t: cell.io()["div_extended"], 1.0, "pusher out on a new command")


def test_manual_pusher_needs_air(cell):
    cell.cmd("manual")
    cell.wait(lambda t: t["mode"] == "MANUAL", 1.0, "manual")
    cell.cmd("divert_toggle")
    cell.wait(lambda t: cell.io()["div_extended"], 1.0, "pusher out")
    cell.cmd("divert_toggle")
    cell.wait(lambda t: cell.io()["div_retracted"], 1.0, "pusher back")
    cell.fault(air_loss=True)
    cell.wait(lambda t: "AIR_LOW" in cell.alarms(), 1.5, "air alarm")
    cell.cmd("divert_toggle")
    cell.hold(lambda t: not cell.io()["div_extend"], 0.8, "solenoid stays off without air")
