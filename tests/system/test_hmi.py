"""HMI backend against the live PLC."""

import time

import pytest

pytestmark = pytest.mark.system


def _journal(hmi):
    return hmi.get("/api/state").json()["journal"]


def test_hmi_shows_live_tags(cell, hmi):
    s = hmi.get("/api/state").json()
    assert s["connected"] and s["age_s"] < 1.0
    assert s["tags"]["step_name"] == "STOPPED"
    assert set(s["io"]) >= {"pe_infeed", "m1_run", "weight_ua", "speed_ref_mv"}
    assert hmi.get("/").status_code == 200


def test_hmi_start_and_stop(cell, hmi):
    cell.queue([500] * 3)
    r = hmi.post("/api/cmd/start").json()
    assert r["ok"]
    cell.wait(lambda t: t["status"]["motor_running"], 3.0, "running via HMI")
    hmi.post("/api/cmd/stop")
    cell.wait(lambda t: t["step"] == 0, 1.0, "stopped via HMI")


def test_hmi_alarm_journal_and_ack(cell, hmi):
    cell.panel(estop_pressed=True)
    cell.wait(lambda t: "ESTOP" in cell.alarms(), 1.0, "estop")
    deadline = time.monotonic() + 2
    while not any(e["kind"] == "ALARM" and e["alarm"] == "ESTOP" for e in _journal(hmi)):
        assert time.monotonic() < deadline, "ALARM entry missing in journal"
        time.sleep(0.1)
    assert hmi.post("/api/ack/ESTOP").json()["ok"]
    cell.wait(lambda t: cell.alarm_state("ESTOP") == "ACTIVE_ACK", 1.0, "acked")
    deadline = time.monotonic() + 2
    while not any(e["kind"] == "ACK" and e["alarm"] == "ESTOP" for e in _journal(hmi)):
        assert time.monotonic() < deadline, "ACK entry missing in journal"
        time.sleep(0.1)


def test_hmi_validates_setpoints(cell, hmi):
    assert hmi.post("/api/setpoints", json={"speed_sp": 5000}).status_code == 400
    assert hmi.post("/api/setpoints", json={"weight_min": 600, "weight_max": 500}).status_code == 400
    assert hmi.post("/api/setpoints", json={"speed_sp": 600}).status_code == 200
    cell.wait(lambda t: t["speed_sp_mm_s"] == 600, 1.0, "setpoint written")
    assert hmi.post("/api/cmd/bogus").status_code == 404
