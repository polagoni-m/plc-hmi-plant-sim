"""Fixtures for the system tests: real OpenPLC runtime + plant simulator + HMI.

Start the stack first (``docker compose up -d``) or run the suite inside it
(``docker compose run --rm tests``). Addresses come from the environment;
the defaults are the host ports published by docker-compose.yml.
"""

from __future__ import annotations

import os
import time
from typing import Any, Callable

import httpx
import pytest

from cell.plcclient import PlcClient

PLC_HOST = os.environ.get("PLC_HOST", "127.0.0.1")
PLC_PORT = int(os.environ.get("PLC_PORT", "5020"))
PLANT_API = os.environ.get("PLANT_API", "http://127.0.0.1:8001")
HMI_URL = os.environ.get("HMI_URL", "http://127.0.0.1:8080")

pytestmark = pytest.mark.system

RUNNING_STEPS = {20, 30, 32, 40, 50, 60, 70, 72, 80}


class Cell:
    """Test driver: PLC over Modbus (like an HMI) + plant control API (like the field)."""

    def __init__(self, plc: PlcClient, plant: httpx.Client):
        self.plc = plc
        self.plant = plant
        self.steps_seen: list[int] = []

    # ------------------------------------------------------------ reads
    def tags(self) -> dict[str, Any]:
        t = self.plc.tags()
        if not self.steps_seen or self.steps_seen[-1] != t["step"]:
            self.steps_seen.append(t["step"])
        return t

    def io(self) -> dict[str, Any]:
        return self.plc.field_io()

    def sim(self) -> dict[str, Any]:
        r = self.plant.get("/state")
        r.raise_for_status()
        return r.json()

    def alarms(self, active_only: bool = True) -> set[str]:
        return {a["name"] for a in self.tags()["alarms"] if a["active"] or not active_only}

    def alarm_state(self, name: str) -> str | None:
        for a in self.tags()["alarms"]:
            if a["name"] == name:
                return a["state"]
        return None

    def wait(self, pred: Callable[[dict[str, Any]], bool], timeout: float, what: str = "") -> dict[str, Any]:
        """Poll the PLC tags until pred(tags) is true."""
        deadline = time.monotonic() + timeout
        t = self.tags()
        while not pred(t):
            if time.monotonic() > deadline:
                raise AssertionError(
                    f"timeout ({timeout} s) waiting for {what or pred}: step={t['step_name']} "
                    f"alarms={[(a['name'], a['state']) for a in t['alarms']]} counts={t['counts']}"
                )
            time.sleep(0.04)
            t = self.tags()
        return t

    def wait_sim(self, pred: Callable[[dict[str, Any]], bool], timeout: float, what: str = "") -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        s = self.sim()
        while not pred(s):
            if time.monotonic() > deadline:
                raise AssertionError(f"timeout ({timeout} s) waiting for plant: {what}")
            time.sleep(0.04)
            s = self.sim()
        return s

    def hold(self, pred: Callable[[dict[str, Any]], bool], seconds: float, what: str = "") -> None:
        """Assert pred(tags) stays true for the given time."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            t = self.tags()
            assert pred(t), f"condition broke: {what}: step={t['step_name']} alarms={[a['name'] for a in t['alarms']]}"
            time.sleep(0.05)

    # ----------------------------------------------------------- actions
    def cmd(self, name: str) -> float:
        return self.plc.command(name)

    def post(self, path: str, body: dict | None = None) -> Any:
        r = self.plant.post(path, json=body)
        r.raise_for_status()
        return r.json()

    def fault(self, **kw) -> None:
        self.post("/faults", kw)

    def clear_faults(self) -> None:
        self.post("/faults/clear")

    def panel(self, **kw) -> None:
        self.post("/panel", kw)

    def pulse(self, button: str) -> None:
        self.post("/panel/pulse", {"button": button, "ms": 300})

    def queue(self, weights: list[float], exclusive: bool = True) -> None:
        self.post("/items/queue", {"weights": weights, "exclusive": exclusive})

    def start(self, timeout: float = 8.0) -> dict[str, Any]:
        """Start in auto and wait until the purge is over and feeding begins."""
        self.cmd("start")
        return self.wait(lambda t: t["step"] in (30, 32, 40), timeout, "cell feeding after start")

    def reset_and_ack(self) -> None:
        self.cmd("reset")
        self.cmd("ack_all")

    def reset_until_clear(self, timeout: float = 3.0) -> dict[str, Any]:
        """Press reset (and ack) until the trip clears. After a fault is fixed
        the PLC needs a few I/O polls to see the healthy input again."""
        deadline = time.monotonic() + timeout
        while True:
            self.reset_and_ack()
            time.sleep(0.25)
            t = self.tags()
            if t["step"] == 0 and not t["status"]["tripped"]:
                return t
            assert time.monotonic() < deadline, f"reset not accepted: {t['alarms']}"

    def normalize(self) -> None:
        """Bring plant and PLC to a known idle state: no faults, auto, stopped, counters 0."""
        # stop first: a running line would release a random item while the
        # plant is being reset
        self.cmd("stop")
        self.plc.jog(False)
        self.clear_faults()
        self.queue([], exclusive=True)
        time.sleep(0.1)
        self.post("/reset")
        self.queue([], exclusive=True)
        # an empty reject bin (counter reset) so BIN_FULL from a test is gone
        self.plc.set_bin_capacity(40)
        self.cmd("reset_counters")
        deadline = time.monotonic() + 10.0
        while True:
            self.reset_and_ack()
            t = self.tags()
            if t["step"] == 0 and t["alarm_active_word"] == 0 and t["alarm_unack_word"] == 0:
                break
            if time.monotonic() > deadline:
                raise AssertionError(f"cell did not normalize: {t['alarms']}")
            time.sleep(0.3)
        self.plc.set_speed_sp(500)
        self.plc.set_weight_window(450, 550)
        self.cmd("auto")
        self.cmd("reset_counters")
        self.wait(lambda t: t["counts"]["total"] == 0 and t["status"]["ready"] and t["mode"] == "AUTO", 3.0, "ready")
        self.steps_seen.clear()


@pytest.fixture(scope="session")
def plc() -> PlcClient:
    c = PlcClient(PLC_HOST, PLC_PORT, timeout=1.0)
    if not c.connect(wait_s=30.0):
        pytest.skip(f"PLC not reachable at {PLC_HOST}:{PLC_PORT} (start the stack with docker compose)")
    yield c
    c.close()


@pytest.fixture(scope="session")
def plant() -> httpx.Client:
    c = httpx.Client(base_url=PLANT_API, timeout=10.0)
    deadline = time.monotonic() + 30.0
    while True:
        try:
            c.get("/health").raise_for_status()
            break
        except httpx.HTTPError:
            if time.monotonic() > deadline:
                pytest.skip(f"plant API not reachable at {PLANT_API}")
            time.sleep(0.5)
    yield c
    c.close()


@pytest.fixture
def cell(plc, plant) -> Cell:
    c = Cell(plc, plant)
    c.normalize()
    yield c
    # leave the line stopped and healthy for the next test
    try:
        c.clear_faults()
        c.panel(estop_pressed=False, guard_open=False, stop_pressed=False, bin_removed=False)
        c.cmd("stop")
    except Exception:  # noqa: BLE001
        pass


@pytest.fixture(scope="session")
def hmi() -> httpx.Client:
    c = httpx.Client(base_url=HMI_URL, timeout=10.0)
    deadline = time.monotonic() + 30.0
    while True:
        try:
            if c.get("/api/state").json().get("connected"):
                break
        except (httpx.HTTPError, ValueError):
            pass
        if time.monotonic() > deadline:
            pytest.skip(f"HMI not reachable / not connected at {HMI_URL}")
        time.sleep(0.5)
    yield c
    c.close()
