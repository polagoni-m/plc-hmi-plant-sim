"""Real-time plant simulator: Modbus TCP remote I/O node + control API.

One asyncio loop runs three things:
  - the physics loop, stepping PlantModel every 5 ms against the wall clock
  - a pymodbus TCP server (slave id 1) that exposes the model's sensors as
    discrete inputs / input registers and receives the PLC's coils / holding
    registers; this is what the OpenPLC Modbus master polls
  - a small FastAPI control API used by tests, the benchmark and the HMI's
    simulator panel (field buttons, fault injection, plant state)

The control API is the "outside world": it never talks to the PLC.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import random
import time
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from pymodbus.datastore import ModbusServerContext
from pymodbus.datastore.context import ModbusBaseSlaveContext
from pymodbus.server import ModbusTcpServer

from cell import iomap
from cell.plant.model import STUCKABLE, PlantModel, PlantParams

log = logging.getLogger("plant")

DT = 0.005  # physics step, s


class PlantSim:
    """Owns the model, the published I/O images and the latency probes."""

    def __init__(self, seed: int = 1):
        self.model = PlantModel(PlantParams(), seed=seed)
        self.di_image = self.model.discrete_inputs()
        self.ir_image = self.model.input_registers()
        self.steps = 0
        self.overruns = 0
        # latency probes (perf_counter timestamps)
        self._pe_divert_rise: float | None = None
        self._estop_fall: float | None = None
        self.events: dict[str, list[float]] = {"pe_divert_to_extend_ms": [], "estop_to_motor_off_ms": []}
        self._loop_pending: tuple[int, float] | None = None
        self._loop_done: asyncio.Future | None = None
        self.write_count = 0

    # ----------------------------------------------------- physics loop
    def _publish(self) -> None:
        now = time.perf_counter()
        di = self.model.discrete_inputs()
        idx_div = iomap.BY_NAME["pe_divert"].index
        idx_es = iomap.BY_NAME["estop_ok"].index
        if di[idx_div] and not self.di_image[idx_div]:
            self._pe_divert_rise = now
        if not di[idx_es] and self.di_image[idx_es]:
            self._estop_fall = now
        self.di_image = di
        self.ir_image = self.model.input_registers()

    async def run_physics(self) -> None:
        next_t = time.perf_counter()
        while True:
            now = time.perf_counter()
            n = 0
            while next_t <= now and n < 20:
                self.model.step(DT)
                self.steps += 1
                next_t += DT
                n += 1
            if n >= 20:  # fell far behind (debugger, host load): resync
                self.overruns += 1
                next_t = time.perf_counter() + DT
            self._publish()
            await asyncio.sleep(max(0.0, next_t - time.perf_counter()))

    # ------------------------------------------------ Modbus write hooks
    def on_coils(self, address: int, values: list[bool]) -> None:
        now = time.perf_counter()
        old = list(self.model.coils)
        self.model.write_coils(address, values)
        self.write_count += 1
        new = self.model.coils
        i_ext = iomap.BY_NAME["div_extend"].index
        i_run = iomap.BY_NAME["m1_run"].index
        if new[i_ext] and not old[i_ext] and self._pe_divert_rise is not None:
            dt_ms = (now - self._pe_divert_rise) * 1000.0
            if dt_ms < 1000.0:
                self.events["pe_divert_to_extend_ms"].append(round(dt_ms, 3))
            self._pe_divert_rise = None
        if old[i_run] and not new[i_run] and self._estop_fall is not None:
            dt_ms = (now - self._estop_fall) * 1000.0
            if dt_ms < 1000.0:
                self.events["estop_to_motor_off_ms"].append(round(dt_ms, 3))
            self._estop_fall = None

    def on_hregs(self, address: int, values: list[int]) -> None:
        now = time.perf_counter()
        self.model.write_hregs(address, values)
        self.write_count += 1
        i_loop = iomap.BY_NAME["loop_out"].index
        if self._loop_pending and address <= i_loop < address + len(values):
            val, t0 = self._loop_pending
            if values[i_loop - address] == val and self._loop_done and not self._loop_done.done():
                self._loop_done.set_result((now - t0) * 1000.0)

    async def loopback(self, n: int, gap_ms_max: float) -> list[float]:
        """Round trip: plant input register -> PLC scan -> plant holding register."""
        samples: list[float] = []
        loop = asyncio.get_running_loop()
        rng = random.Random(7)
        val = 1
        for _ in range(n):
            val = val % 30000 + 1
            self._loop_done = loop.create_future()
            self._loop_pending = (val, time.perf_counter())
            self.model.loop_in = val
            self.ir_image = self.model.input_registers()
            try:
                samples.append(round(await asyncio.wait_for(self._loop_done, 2.0), 3))
            except asyncio.TimeoutError:
                samples.append(float("nan"))
            # random gap so samples are not phase-locked to the poll cycle
            await asyncio.sleep(rng.uniform(0.0, gap_ms_max) / 1000.0)
        self._loop_pending = None
        return samples


class PlantIOContext(ModbusBaseSlaveContext):
    """Modbus data model backed directly by the simulator (0-based addresses)."""

    _sizes = {"d": iomap.N_DI, "c": iomap.N_CO, "i": iomap.N_IR, "h": iomap.N_HR}

    def __init__(self, sim: PlantSim):
        self.sim = sim

    def reset(self) -> None:  # required by the interface
        pass

    def validate(self, fc_as_hex, address, count=1):
        size = self._sizes[self.decode(fc_as_hex)]
        return 0 <= address and address + count <= size

    def getValues(self, fc_as_hex, address, count=1):
        table = self.decode(fc_as_hex)
        if table == "d":
            src = self.sim.di_image
        elif table == "i":
            src = self.sim.ir_image
        elif table == "c":
            src = self.sim.model.coils
        else:
            src = self.sim.model.hregs
        return list(src[address : address + count])

    def setValues(self, fc_as_hex, address, values):
        table = self.decode(fc_as_hex)
        if table == "c":
            self.sim.on_coils(address, [bool(v) for v in values])
        elif table == "h":
            self.sim.on_hregs(address, [int(v) for v in values])


# ------------------------------------------------------------------ API
class PanelReq(BaseModel):
    start_pressed: bool | None = None
    stop_pressed: bool | None = None
    reset_pressed: bool | None = None
    estop_pressed: bool | None = None
    guard_open: bool | None = None
    bin_removed: bool | None = None


class PulseReq(BaseModel):
    button: str  # start | stop | reset
    ms: int = 300


class FaultReq(BaseModel):
    stuck: dict[str, bool] | None = None
    jam_x: float | None = None
    overload: bool | None = None
    analog_dropout: list[str] | None = None
    air_loss: bool | None = None
    io_freeze: bool | None = None
    feeder_empty: bool | None = None
    run_fb_broken: bool | None = None
    m2_overload: bool | None = None
    m2_run_fb_broken: bool | None = None


class QueueReq(BaseModel):
    weights: list[float]
    exclusive: bool = False  # feeder runs empty after these items


class AddItemReq(BaseModel):
    weight_g: float
    x: float | None = None


class LoopbackReq(BaseModel):
    n: int = 200
    gap_ms_max: float = 20.0


def build_api(sim: PlantSim) -> FastAPI:
    app = FastAPI(title="plant simulator control API")
    m = sim.model

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "t": m.t, "steps": sim.steps, "overruns": sim.overruns, "writes": sim.write_count}

    @app.get("/state")
    def state() -> dict[str, Any]:
        snap = m.snapshot()
        snap["steps"] = sim.steps
        snap["overruns"] = sim.overruns
        return snap

    @app.post("/reset")
    def reset() -> dict[str, Any]:
        """Back to a clean plant: empty belt and bins, faults cleared, panel normal."""
        coils, hregs = list(m.coils), list(m.hregs)
        m.reset()
        m.coils, m.hregs = coils, hregs  # outputs belong to the PLC
        for k in sim.events:
            sim.events[k].clear()
        return {"ok": True}

    @app.post("/panel")
    def panel(req: PanelReq) -> dict[str, Any]:
        for k, v in req.model_dump(exclude_none=True).items():
            setattr(m.panel, k, v)
        return vars(m.panel)

    @app.post("/panel/pulse")
    async def pulse(req: PulseReq) -> dict[str, Any]:
        attr = {"start": "start_pressed", "stop": "stop_pressed", "reset": "reset_pressed"}.get(req.button)
        if attr is None:
            raise HTTPException(400, f"unknown button {req.button}")
        setattr(m.panel, attr, True)
        await asyncio.sleep(req.ms / 1000.0)
        setattr(m.panel, attr, False)
        return {"ok": True}

    @app.post("/faults")
    def faults(req: FaultReq) -> dict[str, Any]:
        f = m.faults
        d = req.model_dump(exclude_unset=True)
        if "stuck" in d:
            for name, val in (d["stuck"] or {}).items():
                if name not in STUCKABLE:
                    raise HTTPException(400, f"sensor {name} cannot be stuck")
                f.stuck[name] = bool(val)
        if "jam_x" in d:
            f.jam_x = d["jam_x"]
        if "overload" in d:
            f.overload = bool(d["overload"])
        if "analog_dropout" in d:
            for name in d["analog_dropout"] or []:
                if name not in ("weight_ua", "speed_ua"):
                    raise HTTPException(400, f"no analog signal {name}")
            f.analog_dropout = set(d["analog_dropout"] or [])
        if "air_loss" in d:
            f.air_loss = bool(d["air_loss"])
        if "io_freeze" in d:
            f.io_freeze = bool(d["io_freeze"])
        if "feeder_empty" in d:
            f.feeder_empty = bool(d["feeder_empty"])
        if "run_fb_broken" in d:
            f.run_fb_broken = bool(d["run_fb_broken"])
        if "m2_overload" in d:
            f.m2_overload = bool(d["m2_overload"])
        if "m2_run_fb_broken" in d:
            f.m2_run_fb_broken = bool(d["m2_run_fb_broken"])
        return m.snapshot()["faults"]

    @app.post("/faults/clear")
    def faults_clear() -> dict[str, Any]:
        """Operator fixes everything: unstick sensors, remove jammed items, reset the overload relay."""
        f = m.faults
        f.stuck.clear()
        f.jam_x = None
        f.overload = False
        f.analog_dropout.clear()
        f.air_loss = False
        f.io_freeze = False
        f.feeder_empty = False
        f.run_fb_broken = False
        f.m2_overload = False
        f.m2_run_fb_broken = False
        m.items = [it for it in m.items if not it.jammed]
        return m.snapshot()["faults"]

    @app.post("/items/queue")
    def items_queue(req: QueueReq) -> dict[str, Any]:
        m.weight_queue = list(req.weights)
        m.queue_only = req.exclusive
        return {"queue": m.weight_queue, "exclusive": m.queue_only}

    @app.post("/items/add")
    def items_add(req: AddItemReq) -> dict[str, Any]:
        it = m.add_item(req.weight_g, req.x)
        return {"id": it.id, "x": it.x}

    @app.post("/items/clear")
    def items_clear() -> dict[str, Any]:
        m.items.clear()
        return {"ok": True}

    @app.get("/bench/events")
    def bench_events() -> dict[str, Any]:
        return sim.events

    @app.post("/bench/loopback")
    async def bench_loopback(req: LoopbackReq) -> dict[str, Any]:
        samples = await sim.loopback(req.n, req.gap_ms_max)
        return {"samples_ms": samples}

    return app


async def main_async(modbus_port: int, api_port: int, seed: int) -> None:
    sim = PlantSim(seed=seed)
    context = ModbusServerContext(slaves=PlantIOContext(sim), single=True)
    server = ModbusTcpServer(context, address=("0.0.0.0", modbus_port))
    api = uvicorn.Server(uvicorn.Config(build_api(sim), host="0.0.0.0", port=api_port, log_level="warning"))
    log.info("plant: modbus :%d, api :%d", modbus_port, api_port)
    await asyncio.gather(sim.run_physics(), server.serve_forever(), api.serve())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--modbus-port", type=int, default=502)
    ap.add_argument("--api-port", type=int, default=8000)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    logging.getLogger("pymodbus").setLevel(logging.WARNING)
    asyncio.run(main_async(args.modbus_port, args.api_port, args.seed))


if __name__ == "__main__":
    main()
