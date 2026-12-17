"""HMI backend.

A poller thread reads the PLC's %MW tag block and the remote I/O image every
100 ms over Modbus TCP, keeps an alarm/event journal and a 2-minute trend
buffer, and serves them to the browser as JSON. Operator commands are written
to the PLC command word; the PLC decides whether to act on them, and the
start command reports back which permissives blocked it.

The "simulator panel" endpoints forward to the plant simulator's control API
(field push buttons, E-stop, fault injection). They exist only because the
plant is simulated; a real HMI would not have them.
"""

from __future__ import annotations

import os
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from cell import tags
from cell.plcclient import PlcClient, PlcError

PLC_HOST = os.environ.get("PLC_HOST", "plc")
PLC_PORT = int(os.environ.get("PLC_PORT", "502"))
PLANT_API = os.environ.get("PLANT_API", "http://plant:8000")
POLL_S = 0.1
TREND_S = 120.0  # trend history kept in memory
STATIC = Path(__file__).parent / "static"


class Poller:
    def __init__(self) -> None:
        self.plc = PlcClient(PLC_HOST, PLC_PORT, timeout=0.5)
        self.lock = threading.Lock()
        self.connected = False
        self.tags: dict[str, Any] | None = None
        self.io: dict[str, Any] | None = None
        self.updated = 0.0
        self.journal: deque[dict[str, Any]] = deque(maxlen=200)
        # trend samples: (unix time, speed SP, speed PV, drive ref %, weight, bin count)
        self.trend: deque[tuple] = deque(maxlen=int(TREND_S / POLL_S))
        self._prev_active = 0
        self._prev_unack = 0
        self._first = True
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="plc-poller").start()

    def _log(self, kind: str, text: str, alarm: str | None = None) -> None:
        self.journal.appendleft({"ts": time.strftime("%H:%M:%S"), "t": time.time(), "kind": kind, "alarm": alarm, "text": text})

    def _journal(self, active: int, unack: int) -> None:
        if self._first:
            self._prev_active, self._prev_unack, self._first = active, unack, False
            return
        for a in tags.ALARMS:
            m = 1 << a.bit
            if active & m and not self._prev_active & m:
                self._log("ALARM", a.text, a.name)
            elif self._prev_active & m and not active & m:
                self._log("CLEARED", a.text, a.name)
            if self._prev_unack & m and not unack & m:
                self._log("ACK", a.text, a.name)
        self._prev_active, self._prev_unack = active, unack

    def _run(self) -> None:
        while not self._stop.is_set():
            t0 = time.monotonic()
            try:
                if not self.plc.client.connected:
                    self.plc.connect()
                t = self.plc.tags()
                io = self.plc.field_io()
                with self.lock:
                    if not self.connected:
                        self._log("COMM", "PLC connection established")
                    self.connected = True
                    self.tags, self.io, self.updated = t, io, time.time()
                    self.trend.append(
                        (round(self.updated, 2), t["speed_sp_mm_s"], t["speed_mm_s"], t["speed_ref_pct"],
                         t["weight_g"], t["takeaway"]["bin_count"])
                    )
                    self._journal(t["alarm_active_word"], t["alarm_unack_word"])
            except (PlcError, OSError, AttributeError, Exception):  # noqa: BLE001 - keep polling
                with self.lock:
                    if self.connected:
                        self._log("COMM", "PLC connection lost")
                    self.connected = False
                self.plc.close()
                time.sleep(0.5)
            time.sleep(max(0.0, POLL_S - (time.monotonic() - t0)))

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {
                "connected": self.connected,
                "age_s": round(time.time() - self.updated, 2) if self.updated else None,
                "tags": self.tags,
                "io": self.io,
                "journal": list(self.journal)[:60],
            }


poller = Poller()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    poller.start()
    yield


app = FastAPI(title="sort cell HMI", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/state")
def state() -> dict[str, Any]:
    return poller.snapshot()


def _plc_call(fn, *args):
    try:
        return fn(*args)
    except (PlcError, OSError) as e:
        raise HTTPException(503, f"PLC not reachable: {e}") from e


@app.get("/api/trend")
def trend() -> dict[str, Any]:
    with poller.lock:
        rows = list(poller.trend)
    cols = ("t", "speed_sp", "speed_pv", "speed_ref_pct", "weight_g", "bin_count")
    return {c: [r[k] for r in rows] for k, c in enumerate(cols)}


@app.post("/api/cmd/{name}")
def cmd(name: str) -> dict[str, Any]:
    if name not in tags.CMD_BITS:
        raise HTTPException(404, f"unknown command {name}")
    before = _plc_call(poller.plc.tags) if name == "start" else None
    ms = _plc_call(poller.plc.command, name)
    out: dict[str, Any] = {"ok": True, "consumed_ms": round(ms, 1)}
    if before is not None:
        # interlock feedback: the PLC ignores a start whose permissives are
        # not met; report which ones were missing and whether the sequence
        # left STOPPED
        blocked = [k for k, ok in before["permissive"].items() if not ok]
        deadline = time.monotonic() + 0.5
        accepted = False
        while time.monotonic() < deadline:
            if _plc_call(poller.plc.tags)["step"] != 0:
                accepted = True
                break
            time.sleep(0.03)
        out.update(accepted=accepted, blocked_by=[] if accepted else blocked)
        poller._log("CMD", "operator: start" + ("" if accepted else f" - refused, missing: {', '.join(blocked) or 'unknown'}"))
    else:
        poller._log("CMD", f"operator: {name}")
    return out


@app.post("/api/ack/{alarm}")
def ack(alarm: str) -> dict[str, Any]:
    if alarm not in tags.ALARM_BY_NAME:
        raise HTTPException(404, f"unknown alarm {alarm}")
    _plc_call(poller.plc.ack, [alarm])
    return {"ok": True}


class JogReq(BaseModel):
    on: bool


@app.post("/api/jog")
def jog(req: JogReq) -> dict[str, Any]:
    _plc_call(poller.plc.jog, req.on)
    return {"ok": True}


class SetpointReq(BaseModel):
    speed_sp: int | None = None
    weight_min: int | None = None
    weight_max: int | None = None
    bin_capacity: int | None = None


@app.post("/api/setpoints")
def setpoints(req: SetpointReq) -> dict[str, Any]:
    if req.speed_sp is not None:
        if not 200 <= req.speed_sp <= 800:
            raise HTTPException(400, "speed setpoint must be 200..800 mm/s")
        _plc_call(poller.plc.set_speed_sp, req.speed_sp)
    if req.weight_min is not None or req.weight_max is not None:
        t = poller.snapshot()["tags"] or {}
        lo = req.weight_min if req.weight_min is not None else t.get("weight_min_g", 450)
        hi = req.weight_max if req.weight_max is not None else t.get("weight_max_g", 550)
        if not 0 < lo < hi <= 2000:
            raise HTTPException(400, "weight window must satisfy 0 < min < max <= 2000 g")
        _plc_call(poller.plc.set_weight_window, lo, hi)
    if req.bin_capacity is not None:
        if not 1 <= req.bin_capacity <= 500:
            raise HTTPException(400, "bin capacity must be 1..500 items")
        _plc_call(poller.plc.set_bin_capacity, req.bin_capacity)
    poller._log("CMD", f"operator: setpoints {req.model_dump(exclude_none=True)}")
    return {"ok": True}


# ------------------------------------------------- simulator panel (sim only)
def _sim(method: str, path: str, body: dict | None = None) -> Any:
    try:
        r = httpx.request(method, PLANT_API + path, json=body, timeout=3.0)
    except httpx.HTTPError as e:
        raise HTTPException(503, f"plant simulator not reachable: {e}") from e
    if r.status_code >= 400:
        raise HTTPException(r.status_code, r.text)
    return r.json()


@app.get("/api/sim/state")
def sim_state() -> Any:
    return _sim("GET", "/state")


@app.post("/api/sim/panel")
def sim_panel(body: dict) -> Any:
    return _sim("POST", "/panel", body)


@app.post("/api/sim/pulse/{button}")
def sim_pulse(button: str) -> Any:
    return _sim("POST", "/panel/pulse", {"button": button, "ms": 300})


@app.post("/api/sim/faults")
def sim_faults(body: dict) -> Any:
    return _sim("POST", "/faults", body)


@app.post("/api/sim/faults/clear")
def sim_faults_clear() -> Any:
    return _sim("POST", "/faults/clear")
