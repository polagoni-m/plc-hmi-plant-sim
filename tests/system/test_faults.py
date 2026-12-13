"""Injected plant faults: each one must raise the right alarm and put the cell
in the right safe state, and the cell must recover after the fault is fixed
and reset."""

import time

import pytest

pytestmark = pytest.mark.system


def _tripped(cell, alarm: str, timeout: float) -> dict:
    t = cell.wait(lambda t: alarm in cell.alarms() and t["step"] == 100, timeout, f"{alarm} trip")
    io = cell.io()
    assert not io["m1_run"] and not io["feeder_release"] and not io["div_extend"], "safe state: outputs off"
    assert io["lamp_red"]
    cell.wait_sim(lambda s: s["speed_mm_s"] < 5, 2.0, "belt stopped")
    return t


def _recover(cell, timeout: float = 12) -> None:
    """Operator fixes the fault, resets, restarts; the next item must be sorted."""
    cell.clear_faults()
    cell.reset_until_clear()
    n = cell.tags()["counts"]["total"]
    cell.queue([500, 500])
    cell.start(timeout=10)
    cell.wait(lambda t: t["counts"]["total"] > n, timeout, "sorting after recovery")


def test_jam_between_eyes(cell):
    cell.fault(jam_x=0.80)  # item stops between the scale and the pusher
    cell.queue([500] * 3)
    cell.start()
    t = _tripped(cell, "JAM", 10)
    assert t["jam_zone"] == "divert"
    assert any(i["jammed"] for i in cell.sim()["items"])
    _recover(cell)


def test_jam_on_photo_eye(cell):
    cell.fault(jam_x=0.62)  # item stops while covering PE_SCAN
    cell.queue([500] * 3)
    cell.start()
    t = _tripped(cell, "JAM", 8)
    assert t["jam_zone"] == "scale"
    _recover(cell)


def test_scan_eye_stuck_off(cell):
    cell.fault(stuck={"pe_scan": False})
    cell.queue([500] * 3)
    cell.start()
    t = _tripped(cell, "PE_FAULT", 8)
    assert t["pe_fault_id"] == "scale"
    _recover(cell)
    # the unweighed item left on the belt was purged to reject on restart
    cell.wait_sim(lambda s: len(s["rejected"]) >= 1, 3.0, "purged item in reject bin")


def test_exit_eye_stuck_on_while_waiting_for_product(cell):
    cell.queue([])  # feeder empty: the cell waits in FEED_RELEASE with an empty belt
    cell.start()
    cell.fault(stuck={"pe_exit": True})
    t = _tripped(cell, "PE_FAULT", 3)
    assert t["pe_fault_id"] == "exit"
    _recover(cell)


def test_exit_eye_stuck_on_at_start_reads_as_jam(cell):
    # during the purge the PLC cannot tell a stuck-on eye from an item stuck
    # at the exit, so it reports a jam in the exit zone; either way the belt stops
    cell.fault(stuck={"pe_exit": True})
    cell.queue([500] * 3)
    cell.cmd("start")
    t = _tripped(cell, "JAM", 10)
    assert t["jam_zone"] == "exit"
    _recover(cell)


def test_motor_overload(cell):
    cell.queue([500] * 5)
    cell.start()
    cell.fault(overload=True)
    _tripped(cell, "M1_OVERLOAD", 1.0)
    assert not cell.io()["m1_ol_ok"]
    cell.reset_and_ack()
    time.sleep(0.2)
    assert "M1_OVERLOAD" in cell.alarms(), "cannot reset while the overload relay is still tripped"
    _recover(cell)


def test_drive_feedback_missing(cell):
    cell.fault(run_fb_broken=True)
    cell.queue([500] * 3)
    cell.cmd("start")
    _tripped(cell, "M1_FEEDBACK", 4.0)
    _recover(cell)


def test_load_cell_dropout_rejects_everything(cell):
    cell.queue([500] * 30, exclusive=False)
    cell.start()
    cell.fault(analog_dropout=["weight_ua"])
    t = cell.wait(lambda t: t["status"]["weight_signal_fault"], 1.0, "weight signal fault")
    assert "WEIGHT_SIGNAL" in {a["name"] for a in t["alarms"] if a["active"]}
    n_rej_bin = len(cell.sim()["rejected"])
    # warning only: the line keeps running, but good items are rejected (fail-safe)
    n_rej = t["counts"]["reject"]
    t = cell.wait(lambda t: t["counts"]["reject"] >= n_rej + 2, 10, "items rejected while signal bad")
    assert t["status"]["motor_running"] and not t["status"]["tripped"]
    rejected = cell.sim()["rejected"][n_rej_bin:]
    assert rejected and all(abs(i["weight_g"] - 500) < 1 for i in rejected), rejected
    # signal back: alarm returns to normal but stays until acknowledged
    cell.clear_faults()
    cell.wait(lambda t: cell.alarm_state("WEIGHT_SIGNAL") == "RTN_UNACK", 1.0, "RTN unack")
    cell.plc.ack(["WEIGHT_SIGNAL"])
    cell.wait(lambda t: cell.alarm_state("WEIGHT_SIGNAL") is None, 1.0, "alarm gone")
    n_pass = cell.tags()["counts"]["pass"]
    cell.wait(lambda t: t["counts"]["pass"] > n_pass, 10, "good items accepted again")


def test_tacho_dropout_opens_speed_loop(cell):
    cell.queue([500] * 30, exclusive=False)
    cell.start()
    time.sleep(1.0)
    cell.fault(analog_dropout=["speed_ua"])
    t = cell.wait(lambda t: "SPEED_SIGNAL" in cell.alarms(), 1.0, "speed signal alarm")
    t = cell.wait(lambda t: not t["status"]["pid_enabled"], 1.0, "loop opened")
    assert t["status"]["motor_running"] and not t["status"]["tripped"]
    assert t["speed_ref_pct"] == pytest.approx(50.0, abs=0.05), "feed-forward only"
    n = t["counts"]["total"]
    cell.wait(lambda t: t["counts"]["total"] > n, 8, "still sorting")


def test_tacho_dropout_before_start_still_purges(cell):
    # the purge length is integrated from the tachometer; with the tach signal
    # bad it falls back to an estimate from the setpoint, so it cannot hang
    cell.fault(analog_dropout=["speed_ua"])
    cell.wait(lambda t: "SPEED_SIGNAL" in cell.alarms(), 1.0, "speed signal alarm")
    cell.queue([500])
    cell.start(timeout=12)
    t = cell.wait(lambda t: t["counts"]["total"] == 1, 15, "item sorted on feed-forward")
    assert not t["status"]["tripped"] and not t["status"]["pid_enabled"]


def test_air_loss_while_running(cell):
    cell.queue([500] * 5)
    cell.start()
    cell.fault(air_loss=True)
    _tripped(cell, "AIR_LOW", 1.5)
    _recover(cell)


def test_remote_io_freeze(cell):
    cell.queue([500] * 5)
    cell.start()
    cell.fault(io_freeze=True)
    t0 = time.monotonic()
    t = cell.wait(lambda t: "IO_COMM" in cell.alarms(), 1.5, "I/O watchdog")
    assert time.monotonic() - t0 < 1.0
    assert t["step"] == 100
    # the remote I/O node's own watchdog drops the outputs on its side too
    cell.wait_sim(lambda s: not s["outputs_valid"] and not s["drive_powered"], 1.5, "node outputs off")
    _recover(cell)


def test_pusher_does_not_reach_end_position(cell):
    cell.fault(stuck={"div_extended": False})  # reed switch broken
    cell.queue([380, 500])
    cell.start()
    _tripped(cell, "DIVERTER", 10)
    _recover(cell)


def test_reject_not_confirmed(cell):
    cell.fault(stuck={"pe_reject": False})
    cell.queue([380, 500])
    cell.start()
    _tripped(cell, "REJECT_NOT_CONFIRMED", 10)
    _recover(cell)


def test_feeder_empty_warning(cell):
    cell.queue([])  # exclusive empty queue: feeder has nothing
    cell.start()
    t = cell.wait(lambda t: "NO_PRODUCT" in cell.alarms(active_only=False), 6, "no product warning")
    assert t["status"]["motor_running"] and not t["status"]["tripped"]
    cell.queue([500])
    cell.wait(lambda t: t["counts"]["total"] == 1, 10, "item sorted once product arrives")
