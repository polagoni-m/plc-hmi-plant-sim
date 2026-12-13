"""Normal operation: start-up, sorting by weight, stops, speed loop."""

import statistics
import time

import pytest

pytestmark = pytest.mark.system

ACCEPT = [500, 520, 505, 455, 545]
REJECT = [380, 640, 445, 555]


def test_sorts_items_by_weight(cell):
    weights = [500, 380, 520, 640, 505, 445, 455, 555, 545]
    cell.queue(weights)
    cell.start()
    t = cell.wait(lambda t: t["counts"]["total"] == len(weights), 60, "all items sorted")
    assert t["counts"] == {"total": 9, "pass": len(ACCEPT), "reject": len(REJECT)}
    s = cell.wait_sim(lambda s: len(s["accepted"]) + len(s["rejected"]) == 9, 5, "items in bins")
    assert sorted(i["weight_g"] for i in s["accepted"]) == sorted(ACCEPT)
    assert sorted(i["weight_g"] for i in s["rejected"]) == sorted(REJECT)
    # the full step chain was executed, and nothing tripped. The test samples
    # the step word every ~45 ms, so it only requires the steps that last at
    # least a few polls. STARTING (10, about 70 ms) and FEED_READY (30, often
    # a single scan) can be missed; they are the only ways into PURGE (20) and
    # FEED_RELEASE (32).
    assert {5, 20, 32, 40, 50, 60, 70, 72, 80} <= set(cell.steps_seen)
    assert not t["status"]["tripped"]
    assert abs(t["last_weight_g"] - weights[-1]) <= 3


def test_prestart_warning_before_motion(cell):
    cell.cmd("start")
    t = cell.wait(lambda t: t["step"] == 5, 1.0, "prestart")
    io = cell.io()
    assert io["horn"] and not io["m1_run"]
    assert not cell.sim()["drive_powered"]
    time.sleep(0.6)
    assert not cell.io()["m1_run"], "belt must not move during the warning"
    cell.wait(lambda t: t["status"]["motor_running"], 2.0, "motor running after warning")
    assert not cell.io()["horn"]


def test_cycle_stop_finishes_current_item(cell):
    cell.queue([500, 500, 500])
    cell.start()
    cell.wait(lambda t: t["step"] == 40, 5, "item on its way")
    cell.cmd("cycle_stop")
    assert cell.tags()["status"]["cycle_stop_pending"]
    t = cell.wait(lambda t: t["step"] == 0, 8, "cycle stop complete")
    assert t["counts"]["total"] == 1
    cell.wait(lambda t: not cell.io()["m1_run"], 0.5, "drive off")
    s = cell.wait_sim(lambda s: len(s["accepted"]) == 1, 2.0, "item in accept bin")
    assert len(s["accepted"]) == 1 and not s["items"], "only the item in progress was finished"


def test_stop_is_immediate_and_restart_purges_unverified_items(cell):
    cell.queue([500, 510])
    cell.start()
    cell.wait(lambda t: t["step"] == 60, 6, "first item past the scale")
    cell.cmd("stop")
    t0 = time.monotonic()
    cell.wait(lambda t: t["step"] == 0 and not cell.io()["m1_run"], 0.5, "immediate stop")
    assert time.monotonic() - t0 < 0.5
    assert len(cell.sim()["items"]) == 1, "item stays on the belt"
    # restart: the leftover item is not trusted and goes to reject during the purge
    cell.start(timeout=10)
    t = cell.wait(lambda t: t["counts"]["total"] == 1, 10, "second item sorted")
    s = cell.wait_sim(lambda s: len(s["accepted"]) + len(s["rejected"]) == 2, 2.0, "both items in bins")
    assert [i["weight_g"] for i in s["rejected"]] == [500]
    assert [i["weight_g"] for i in s["accepted"]] == [510]
    assert t["counts"] == {"total": 1, "pass": 1, "reject": 0}, "purged item is not counted"


def test_purge_reaches_pusher_at_minimum_speed(cell):
    # At the lowest setpoint (200 mm/s) a fixed 4 s purge moves the belt only
    # about 0.75 m. An unverified item left just past the infeed eye must still
    # reach the pusher before feeding starts; otherwise it runs ahead of the
    # next tracked item and the sequence trips on a photo-eye fault.
    cell.plc.set_speed_sp(200)
    cell.queue([510])
    cell.post("/items/add", {"weight_g": 500, "x": 0.21})
    cell.start(timeout=15)
    t = cell.wait(lambda t: t["counts"]["total"] == 1, 25, "fed item sorted")
    assert not t["status"]["tripped"]
    s = cell.wait_sim(lambda s: len(s["accepted"]) + len(s["rejected"]) == 2, 5.0, "both items in bins")
    assert [i["weight_g"] for i in s["rejected"]] == [500], "leftover item purged to reject"
    assert [i["weight_g"] for i in s["accepted"]] == [510]
    assert t["counts"] == {"total": 1, "pass": 1, "reject": 0}


def test_speed_loop_tracks_setpoint_under_load(cell):
    cell.queue([500] * 20, exclusive=False)
    cell.start()
    time.sleep(3.0)
    pv = [cell.tags()["speed_mm_s"] for _ in range(20)]
    assert statistics.mean(pv) == pytest.approx(500, rel=0.03)
    t = cell.tags()
    assert t["status"]["pid_enabled"]
    # the drive droops under load, so the reference must be above the
    # 50 % feed-forward value for 500 mm/s
    assert t["speed_ref_pct"] > 50.5
    cell.plc.set_speed_sp(700)
    time.sleep(4.0)
    pv = [cell.tags()["speed_mm_s"] for _ in range(20)]
    assert statistics.mean(pv) == pytest.approx(700, rel=0.03)


def test_counters_reset(cell):
    cell.queue([500, 380])
    cell.start()
    cell.wait(lambda t: t["counts"]["total"] == 2, 15, "two items")
    cell.cmd("reset_counters")
    t = cell.tags()
    assert t["counts"] == {"total": 0, "pass": 0, "reject": 0}
