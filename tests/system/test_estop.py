"""E-stop behaviour: hardwired stop, latch in the PLC, reset, no automatic restart."""

import time

import pytest

from cell import iomap

pytestmark = pytest.mark.system


def test_estop_stops_cell_and_latches(cell):
    cell.queue([500] * 5)
    cell.start()
    cell.panel(estop_pressed=True)
    # the safety relay (plant side) removes drive power without the PLC
    cell.wait_sim(lambda s: not s["drive_powered"], 0.2, "drive power removed")
    t = cell.wait(lambda t: t["step"] == 100, 0.5, "PLC trip")
    assert t["status"]["estop_latched"] and t["status"]["tripped"]
    assert cell.alarm_state("ESTOP") == "ACTIVE_UNACK"
    io = cell.io()
    assert not io["m1_run"] and not io["feeder_release"] and not io["div_extend"]
    assert io["lamp_red"] and io["horn"]
    # the run coil has reached the remote I/O node as off, and the belt has coasted down
    s = cell.wait_sim(lambda s: s["speed_mm_s"] < 5, 2.0, "belt stopped")
    assert s["coils"][iomap.BY_NAME["m1_run"].index] is False and not s["drive_powered"]


def test_reset_needs_estop_released_and_no_auto_restart(cell):
    cell.queue([500] * 5)
    cell.start()
    cell.panel(estop_pressed=True)
    cell.wait(lambda t: t["step"] == 100, 0.5, "trip")
    cell.reset_and_ack()
    time.sleep(0.2)
    assert "ESTOP" in cell.alarms(), "reset with E-stop still pressed must not clear"
    cell.panel(estop_pressed=False)
    time.sleep(0.3)
    t = cell.tags()
    assert t["step"] == 100 and "ESTOP" in cell.alarms(), "releasing the E-stop alone must not clear the latch"
    cell.reset_and_ack()
    t = cell.wait(lambda t: t["step"] == 0 and not t["alarms"], 1.0, "reset")
    cell.hold(lambda t: t["step"] == 0 and not t["status"]["motor_running"], 1.0, "no restart without a start command")
    cell.start(timeout=10)
    cell.wait(lambda t: t["counts"]["total"] >= 1, 10, "sorting again")


def test_ack_silences_horn_but_keeps_alarm(cell):
    cell.panel(estop_pressed=True)
    cell.wait(lambda t: cell.io()["horn"], 1.0, "horn")
    cell.plc.ack(["ESTOP"])
    cell.wait(lambda t: not cell.io()["horn"], 1.0, "horn silenced")
    assert cell.alarm_state("ESTOP") == "ACTIVE_ACK"
    assert cell.io()["lamp_red"]


def test_field_push_buttons(cell):
    cell.queue([500] * 5)
    cell.pulse("start")
    cell.wait(lambda t: t["status"]["motor_running"], 3.0, "started from field PB")
    cell.pulse("stop")
    cell.wait(lambda t: t["step"] == 0 and not t["status"]["motor_running"], 1.0, "stopped from field PB")
    cell.panel(estop_pressed=True)
    cell.wait(lambda t: t["step"] == 100, 1.0, "trip")
    cell.panel(estop_pressed=False)
    cell.pulse("reset")
    cell.wait(lambda t: t["step"] == 0 and not t["status"]["tripped"], 1.0, "reset from field PB")
