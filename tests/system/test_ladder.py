"""Reject take-away M2 and reject bin: the ladder program PRG_Takeaway on the
running OpenPLC runtime, and how the ST sequence uses it.

Each test names the rung(s) it exercises (see plc/ld/takeaway.py and the
diagrams in docs/img/ladder_rungs_*.png).
"""

import time

import pytest

pytestmark = pytest.mark.system


def _tk(cell) -> dict:
    return cell.tags()["takeaway"]


def _m2_idle(cell) -> None:
    """Wait until M2 is off (the run-on of a previous test may still be running)."""
    deadline = time.monotonic() + 5.0
    while cell.io()["m2_run"]:
        assert time.monotonic() < deadline, "M2 still running"
        time.sleep(0.05)


def _start_refused(cell) -> None:
    cell.cmd("start")
    cell.hold(lambda t: t["step"] in (0, 100), 1.2, "start must be refused")
    io = cell.io()
    assert not io["m1_run"] and not io["m2_run"]


# ------------------------------------------------------------ sequence
def test_takeaway_starts_and_proves_running_before_the_belt(cell):
    """Rungs 3, 9 + ST step 5: downstream first, the belt waits for M2's feedback."""
    _m2_idle(cell)
    cell.queue([500] * 3)
    cell.cmd("start")
    order = []
    deadline = time.monotonic() + 4.0
    while time.monotonic() < deadline and "m1_run" not in order:
        io = cell.io()
        for k in ("m2_run", "m2_run_fb", "m1_run"):
            if io[k] and k not in order:
                order.append(k)
        time.sleep(0.01)
    assert order == ["m2_run", "m2_run_fb", "m1_run"], order
    t = cell.wait(lambda t: t["step"] in (30, 32, 40), 8.0, "feeding")
    assert t["takeaway"]["running"] and t["takeaway"]["line_run"]


def test_run_on_timer_after_stop(cell):
    """Rung 2 (TOF 3 s) + rung 3: M2 runs on after the line stops, then drops."""
    cell.queue([500] * 3)
    cell.start()
    cell.cmd("stop")
    cell.wait(lambda t: t["step"] == 0, 1.0, "stopped")
    t0 = time.monotonic()
    assert cell.io()["m2_run"], "M2 must keep running after the stop"
    while cell.io()["m2_run"]:
        assert time.monotonic() - t0 < 4.5, "run-on did not end"
        time.sleep(0.02)
    run_on = time.monotonic() - t0
    assert 2.6 <= run_on <= 3.6, run_on
    assert not cell.io()["m1_run"]


def test_restart_during_run_on_keeps_m2_running(cell):
    """Rung 3 seal-in: a restart within the run-on keeps the sealed-in command."""
    cell.queue([500] * 5)
    cell.start()
    cell.cmd("stop")
    cell.wait(lambda t: t["step"] == 0, 1.0, "stopped")
    time.sleep(0.5)
    cell.start(timeout=8.0)
    assert cell.io()["m2_run"] and _tk(cell)["running"]


# --------------------------------------------------- interlocks (rung 1)
@pytest.mark.parametrize(
    "case",
    ["bin_removed", "m2_overload", "estop", "guard_open"],
)
def test_each_takeaway_interlock_blocks_start(cell, case):
    """Rung 1 permissive chain, rung 8 ready, ST start permissive bit 8."""
    _m2_idle(cell)
    if case == "bin_removed":
        cell.panel(bin_removed=True)
    elif case == "m2_overload":
        cell.fault(m2_overload=True)
    elif case == "estop":
        cell.panel(estop_pressed=True)
    else:
        cell.panel(guard_open=True)
    t = cell.wait(lambda t: not t["takeaway"]["permissive"], 1.0, f"permissive drops ({case})")
    assert not t["takeaway"]["ready"] and not t["permissive"]["takeaway_ready"]
    assert not t["status"]["ready"]
    _start_refused(cell)


def test_estop_drops_m2_while_running(cell):
    """Rung 1 -> rung 3: E-stop breaks the permissive, the seal-in drops the contactor."""
    cell.queue([500] * 5)
    cell.start()
    assert cell.io()["m2_run"]
    cell.panel(estop_pressed=True)
    cell.wait_sim(lambda s: not s["m2_powered"], 0.2, "M2 power removed by the safety relay")
    cell.wait(lambda t: t["step"] == 100 and not cell.io()["m2_run"], 0.5, "M2 command off")
    cell.panel(estop_pressed=False)
    cell.reset_until_clear()
    cell.hold(lambda t: not cell.io()["m2_run"], 1.0, "M2 must not restart by itself after reset")


def test_seal_in_no_automatic_restart_after_bin_put_back(cell):
    """Rung 3: pulling the bin breaks the seal-in; putting it back does not restart M2.
    ST: M2 lost while the belt runs is a TAKEAWAY trip."""
    cell.queue([500] * 5)
    cell.start()
    cell.panel(bin_removed=True)
    t = cell.wait(lambda t: t["step"] == 100, 1.0, "trip")
    assert "TAKEAWAY" in cell.alarms() and not cell.io()["m2_run"]
    cell.panel(bin_removed=False)
    cell.wait(lambda t: t["takeaway"]["permissive"], 1.0, "permissive back")
    cell.hold(lambda t: not cell.io()["m2_run"], 1.0, "sealed-in command must stay off")
    cell.reset_until_clear()
    cell.start(timeout=10.0)
    assert cell.io()["m2_run"]


def test_permissive_lost_during_prestart_trips(cell):
    """Rung 1 + ST step 5: the bin pulled during the start-up horn must not leave
    the sequence waiting in PRESTART (the seal-in only starts on the line-start
    edge); it is a TAKEAWAY trip, and nothing restarts when the bin is put back."""
    _m2_idle(cell)
    cell.queue([500] * 3)
    cell.cmd("start")
    cell.wait(lambda t: t["step"] == 5, 1.0, "prestart")
    cell.panel(bin_removed=True)
    cell.wait(lambda t: t["step"] == 100, 1.0, "trip out of PRESTART")
    assert "TAKEAWAY" in cell.alarms()
    io = cell.io()
    assert not io["m1_run"] and not io["m2_run"]
    cell.panel(bin_removed=False)
    cell.hold(lambda t: t["step"] == 100 and not cell.io()["m2_run"], 0.8, "no restart before reset")
    cell.reset_until_clear()
    cell.start(timeout=10.0)
    assert cell.io()["m2_run"]


def test_seal_in_no_restart_after_short_permissive_dip(cell):
    """Rung 3: the seal-in starts M2 only on the line-start edge. A bin pulled
    and put back within 0.1 s while the line runs must not restart M2 (the line
    demand is still on); the stop is a TAKEAWAY trip."""
    cell.queue([500] * 5)
    cell.start()
    cell.panel(bin_removed=True)
    cell.wait(lambda t: not cell.io()["m2_run"], 0.5, "M2 dropped")
    cell.panel(bin_removed=False)
    cell.hold(lambda t: not cell.io()["m2_run"], 1.0, "M2 must not restart by itself")
    assert cell.tags()["step"] == 100 and "TAKEAWAY" in cell.alarms()

# ------------------------------------------------ fault latch (rungs 4-6)
def test_fail_to_start_latches_and_belt_never_moves(cell):
    """Rung 4 (TON 1 s) sets the fault; the ST sequence trips in PRESTART."""
    _m2_idle(cell)
    cell.fault(m2_run_fb_broken=True)
    cell.queue([500] * 3)
    t0 = time.monotonic()
    cell.cmd("start")
    m1_seen = False
    while cell.tags()["step"] != 100:
        m1_seen |= cell.io()["m1_run"]
        assert time.monotonic() - t0 < 3.0, "no trip"
        time.sleep(0.02)
    elapsed = time.monotonic() - t0
    assert 0.9 <= elapsed <= 2.0, elapsed
    assert not m1_seen, "the belt must not start without the take-away"
    t = cell.tags()
    assert t["takeaway"]["fault"] and "TAKEAWAY" in cell.alarms()
    # cause removed: the fault stays latched until reset
    cell.clear_faults()
    cell.hold(lambda t: t["takeaway"]["fault"] and t["step"] == 100, 1.0, "latched until reset")
    cell.reset_until_clear()
    t = cell.wait(lambda t: not t["takeaway"]["fault"] and t["takeaway"]["ready"], 1.0, "fault reset")
    assert t["step"] == 0


def test_overload_reset_only_when_relay_healthy(cell):
    """Rung 5 sets the fault, rung 6 resets it only with the overload relay healthy."""
    cell.queue([500] * 5)
    cell.start()
    cell.fault(m2_overload=True)
    cell.wait(lambda t: t["step"] == 100 and t["takeaway"]["fault"], 1.0, "trip on M2 overload")
    assert not cell.io()["m2_run"]
    cell.reset_and_ack()
    cell.hold(lambda t: t["takeaway"]["fault"] and "TAKEAWAY" in cell.alarms(), 0.8, "reset refused while tripped")
    cell.clear_faults()  # overload relay reset at the relay
    cell.reset_until_clear()
    cell.wait(lambda t: not t["takeaway"]["fault"] and t["status"]["ready"], 1.0, "healthy")


# ------------------------------------------------------ bin counter (rung 7)
def test_bin_counter_full_cycle_stop_and_empty(cell, hmi):
    """Rung 7 (CTU) counts rejects; at capacity: BIN_FULL, cycle stop, start
    refused; putting the emptied bin back resets the counter."""
    cell.plc.set_bin_capacity(2)
    cell.wait(lambda t: t["takeaway"]["bin_capacity"] == 2, 1.0, "capacity")
    cell.queue([380, 380, 380, 500])
    cell.start()
    t = cell.wait(lambda t: t["takeaway"]["bin_full"], 25.0, "bin full")
    assert t["takeaway"]["bin_count"] == 2 and cell.sim()["bin_count"] == 2
    assert t["status"]["cycle_stop_pending"] or t["step"] == 0
    t = cell.wait(lambda t: t["step"] == 0, 8.0, "cycle stop")
    assert t["counts"]["reject"] == 2 and "BIN_FULL" in cell.alarms()
    assert not t["status"]["ready"] and not t["permissive"]["takeaway_ready"]
    r = hmi.post("/api/cmd/start").json()
    assert r["accepted"] is False and r["blocked_by"] == ["takeaway_ready"]
    cell.panel(bin_removed=True)
    time.sleep(0.3)
    cell.panel(bin_removed=False)
    t = cell.wait(lambda t: t["takeaway"]["bin_count"] == 0 and t["takeaway"]["ready"], 1.0, "bin emptied")
    assert "BIN_FULL" not in cell.alarms()
    cell.start()


def test_hmi_reset_counters_resets_bin_count(cell):
    cell.queue([380])
    cell.start()
    cell.wait(lambda t: t["takeaway"]["bin_count"] == 1, 15.0, "one reject in the bin")
    cell.cmd("stop")
    cell.cmd("reset_counters")
    cell.wait(lambda t: t["takeaway"]["bin_count"] == 0, 1.0, "bin count reset")


# --------------------------------------------------- beacon (rungs 10-12)
def _lamp_samples(cell, seconds: float) -> list[bool]:
    out = []
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        out.append(cell.io()["bin_lamp"])
        time.sleep(0.05)
    return out


def test_bin_lamp_flashes_on_fault_and_is_steady_when_full(cell):
    _m2_idle(cell)
    assert not any(_lamp_samples(cell, 0.5))
    cell.fault(m2_overload=True)
    cell.wait(lambda t: t["takeaway"]["fault"], 1.0, "fault")
    s = _lamp_samples(cell, 2.5)
    edges = sum(1 for a, b in zip(s, s[1:]) if a != b)
    assert 3 <= edges <= 7, f"flasher (1 Hz) edges in 2.5 s: {edges}"
    cell.clear_faults()
    cell.reset_until_clear()
    cell.plc.set_bin_capacity(1)
    cell.queue([380])
    cell.start()
    cell.wait(lambda t: t["takeaway"]["bin_full"], 15.0, "bin full")
    assert all(_lamp_samples(cell, 1.5))


# ------------------------------------------------------------------- HMI
def test_hmi_start_feedback_and_trend(cell, hmi):
    cell.panel(bin_removed=True)
    cell.wait(lambda t: not t["takeaway"]["ready"], 1.0, "not ready")
    r = hmi.post("/api/cmd/start").json()
    assert r["ok"] and r["accepted"] is False and "takeaway_ready" in r["blocked_by"]
    cell.panel(bin_removed=False)
    cell.wait(lambda t: t["status"]["ready"], 1.0, "ready")
    cell.queue([500] * 3)
    r = hmi.post("/api/cmd/start").json()
    assert r["accepted"] is True and r["blocked_by"] == []
    s = hmi.get("/api/state").json()
    assert s["tags"]["takeaway"]["bin_capacity"] > 0 and "m2_run" in s["io"]
    tr = hmi.get("/api/trend").json()
    assert len(tr["t"]) > 10 and len(tr["speed_pv"]) == len(tr["t"])
    assert hmi.post("/api/setpoints", json={"bin_capacity": 0}).status_code == 400
    assert hmi.post("/api/setpoints", json={"bin_capacity": 25}).status_code == 200
    cell.wait(lambda t: t["takeaway"]["bin_capacity"] == 25, 1.0, "capacity written")
