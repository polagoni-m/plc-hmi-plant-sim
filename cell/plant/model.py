"""Physics model of the checkweigher / reject conveyor cell.

Pure Python, no I/O: ``PlantModel.step(dt)`` advances the plant by ``dt``
seconds using the current actuator outputs and returns nothing; the sensor
values are read from ``PlantModel.inputs()``. The Modbus server
(``cell.plant.server``) runs this model in real time; the unit tests run it
directly, faster than real time.

Coordinates: x is the position of an item's centre along the belt, in metres
from the tail pulley. The belt is ``belt_length`` long; items that run past
the end drop into the accept bin.

What is modelled
  - conveyor drive: VFD with first-order speed response and speed droop
    that grows with the load on the belt (so a PI trim in the PLC is useful)
  - hardwired E-stop: the safety relay removes power from the drive and the
    pusher valve no matter what the PLC commands
  - items: singulated by a feeder, carried by the belt, can jam
  - photo-eyes with response delay, load cell with lag and noise,
    tachometer, single-acting spring-return pusher with reed switches,
    reject chute sensor
  - reject take-away conveyor M2 (contactor, run feedback, overload relay,
    powered through the safety relay like M1) and the reject bin it fills
    (proximity switch "bin in place"; a removed bin is emptied)
  - remote I/O behaviour: heartbeat counter, outputs cleared when the
    master stops writing (communication watchdog)
  - injectable faults: stuck sensor, jam, motor overload, analog dropout,
    air loss, remote I/O freeze, feeder empty, broken drive feedback,
    M2 overload, broken M2 run feedback
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from cell import iomap


@dataclass
class PlantParams:
    belt_length: float = 1.60
    item_length: float = 0.10
    x_feed: float = 0.05
    x_pe_infeed: float = 0.15
    x_pe_scan: float = 0.55
    x_pe_divert: float = 1.05
    x_pe_exit: float = 1.50
    scale_center: float = 0.55
    scale_half: float = 0.10
    pusher_center: float = 1.08
    pusher_half: float = 0.10  # catch zone half width
    v_max: float = 1.0  # m/s at 100 % reference, no load
    tau_drive: float = 0.25  # s, speed response to reference
    tau_coast: float = 0.15  # s, coast down with power removed
    droop_base: float = 0.06  # fraction of speed lost to belt friction
    droop_per_kg: float = 0.04  # extra fraction lost per kg on the belt
    run_fb_delay: float = 0.05  # s, contactor aux / VFD run relay
    m2_fb_delay: float = 0.05  # s, M2 contactor auxiliary contact
    pe_delay: float = 0.004  # s, photo-eye response time
    loadcell_tau: float = 0.02  # s
    loadcell_noise_g: float = 1.5  # 1-sigma
    stroke_time: float = 0.20  # s, full pusher stroke
    chute_delay: float = 0.12  # s, item falls past the chute sensor
    chute_pulse: float = 0.15  # s, chute sensor blocked time
    heartbeat_period: float = 0.05  # s
    comm_watchdog: float = 0.5  # s without a master write -> outputs off
    feeder_clearance: float = 0.12  # m free belt needed behind the feed point


@dataclass
class Item:
    id: int
    x: float
    weight_g: float
    jammed: bool = False


class DelayedBool:
    """Boolean signal with a symmetric response delay (sensor dead time)."""

    def __init__(self, delay: float, value: bool = False):
        self.delay = delay
        self.out = value
        self._pending = value
        self._t = 0.0

    def update(self, raw: bool, dt: float) -> bool:
        if raw != self._pending:
            self._pending = raw
            self._t = 0.0
        if self._pending != self.out:
            self._t += dt
            if self._t >= self.delay - 1e-12:
                self.out = self._pending
        return self.out


@dataclass
class Faults:
    stuck: dict[str, bool] = field(default_factory=dict)  # sensor name -> forced value
    jam_x: float | None = None  # items stop when their front reaches jam_x
    overload: bool = False  # overload relay tripped (manual reset at the relay)
    analog_dropout: set[str] = field(default_factory=set)  # "weight_ua", "speed_ua"
    air_loss: bool = False
    io_freeze: bool = False  # remote I/O adapter hangs: heartbeat stops, outputs ignored
    feeder_empty: bool = False
    run_fb_broken: bool = False  # drive run-feedback wire broken (feedback stays FALSE)
    m2_overload: bool = False  # take-away M2 overload relay tripped
    m2_run_fb_broken: bool = False  # M2 auxiliary contact wire broken


@dataclass
class Panel:
    """Operator devices in the field (push buttons, E-stop, guard, air)."""

    start_pressed: bool = False
    stop_pressed: bool = False
    reset_pressed: bool = False
    estop_pressed: bool = False
    guard_open: bool = False
    bin_removed: bool = False  # reject bin pulled out (to be emptied)


# inputs that can be forced; pb_stop_ok forced FALSE is a broken stop button wire
STUCKABLE = ("pe_infeed", "pe_scan", "pe_divert", "pe_exit", "pe_reject", "div_extended", "div_retracted", "pb_stop_ok")


class PlantModel:
    def __init__(self, params: PlantParams | None = None, seed: int = 1):
        self.p = params or PlantParams()
        self.rng = random.Random(seed)
        self.reset()

    # ------------------------------------------------------------ state
    def reset(self) -> None:
        p = self.p
        self.t = 0.0
        self.items: list[Item] = []
        self._next_id = 1
        self.weight_queue: list[float] = []
        self.queue_only = False  # True: feeder is empty once weight_queue is used up
        self.accepted: list[Item] = []
        self.rejected: list[Item] = []
        self.speed = 0.0  # m/s
        self.drive_powered = False
        self._run_fb = DelayedBool(p.run_fb_delay)
        self.pusher_pos = 0.0  # 0 retracted .. 1 extended
        self._push_armed = True
        self._chute_events: list[float] = []  # times an item passes the chute sensor
        self._loadcell_g = 0.0
        self._pe = {n: DelayedBool(p.pe_delay) for n in ("pe_infeed", "pe_scan", "pe_divert", "pe_exit")}
        self.heartbeat = 0
        self._hb_t = 0.0
        self.faults = Faults()
        self.panel = Panel()
        self.loop_in = 0
        # actuator outputs as last written by the PLC
        self.coils = [False] * iomap.N_CO
        self.hregs = [0] * iomap.N_HR
        self.write_age = 0.0  # s since the master last wrote outputs
        self._feeder_prev = False
        # reject take-away M2 and reject bin
        self.m2_powered = False
        self._m2_fb = DelayedBool(p.m2_fb_delay)
        self.bin_count = 0  # items that dropped into the reject bin

    # ------------------------------------------------------ PLC side I/O
    def write_coils(self, start: int, values: list[bool]) -> None:
        if self.faults.io_freeze:
            return
        for i, v in enumerate(values):
            if 0 <= start + i < iomap.N_CO:
                self.coils[start + i] = bool(v)
        self.write_age = 0.0

    def write_hregs(self, start: int, values: list[int]) -> None:
        if self.faults.io_freeze:
            return
        for i, v in enumerate(values):
            if 0 <= start + i < iomap.N_HR:
                self.hregs[start + i] = int(v) & 0xFFFF
        self.write_age = 0.0

    def outputs_valid(self) -> bool:
        """Remote I/O watchdog: outputs only count while the master writes."""
        return self.write_age <= self.p.comm_watchdog and not self.faults.io_freeze

    def coil(self, name: str) -> bool:
        return self.outputs_valid() and self.coils[iomap.BY_NAME[name].index]

    def hreg(self, name: str) -> int:
        return self.hregs[iomap.BY_NAME[name].index] if self.outputs_valid() else 0

    # --------------------------------------------------------- helpers
    def add_item(self, weight_g: float, x: float | None = None) -> Item:
        it = Item(self._next_id, self.p.x_feed if x is None else x, weight_g)
        self._next_id += 1
        self.items.append(it)
        return it

    def next_weight(self) -> float:
        if self.weight_queue:
            return self.weight_queue.pop(0)
        r = self.rng.random()
        if r < 0.10:
            return self.rng.gauss(400.0, 15.0)
        if r < 0.20:
            return self.rng.gauss(610.0, 15.0)
        return min(max(self.rng.gauss(500.0, 12.0), 465.0), 535.0)

    def belt_load_kg(self) -> float:
        return sum(it.weight_g for it in self.items) / 1000.0

    def estop_chain_ok(self) -> bool:
        return not self.panel.estop_pressed

    def air_ok(self) -> bool:
        return not self.faults.air_loss

    def _blocked(self, x_sensor: float) -> bool:
        half = self.p.item_length / 2
        return any(abs(it.x - x_sensor) < half for it in self.items)

    # ------------------------------------------------------------ step
    def step(self, dt: float) -> None:
        p = self.p
        self.t += dt
        self.write_age += dt

        # --- hardwired safety: E-stop chain removes drive and valve power
        safety_ok = self.estop_chain_ok()
        ol_ok = not self.faults.overload

        # --- drive
        self.drive_powered = self.coil("m1_run") and safety_ok and ol_ok
        ref = self.hreg("speed_ref_mv") / iomap.SPEED_REF_FULL_SCALE_MV
        ref = min(max(ref, 0.0), 1.0)
        if self.drive_powered:
            droop = p.droop_base + p.droop_per_kg * self.belt_load_kg()
            target = ref * p.v_max * max(0.0, 1.0 - droop)
            self.speed += (target - self.speed) * min(1.0, dt / p.tau_drive)
        else:
            self.speed += (0.0 - self.speed) * min(1.0, dt / p.tau_coast)
            if self.speed < 1e-4:
                self.speed = 0.0
        self._run_fb.update(self.drive_powered, dt)
        if not self.drive_powered:  # run relay drops at once
            self._run_fb.out = False
            self._run_fb._pending = False

        # --- reject take-away M2: contactor through the safety relay
        self.m2_powered = self.coil("m2_run") and safety_ok and not self.faults.m2_overload
        self._m2_fb.update(self.m2_powered, dt)
        if not self.m2_powered:
            self._m2_fb.out = False
            self._m2_fb._pending = False
        if self.panel.bin_removed:
            self.bin_count = 0  # the operator empties the bin

        # --- items on the belt (front item first so queues stack up)
        self.items.sort(key=lambda it: -it.x)
        half = p.item_length / 2
        ahead_back: float | None = None
        for it in self.items:
            if not it.jammed and self.faults.jam_x is not None and it.x + half >= self.faults.jam_x and it.x - half < self.faults.jam_x:
                it.jammed = True
            if not it.jammed:
                it.x += self.speed * dt
            if ahead_back is not None and it.x + half > ahead_back:
                it.x = ahead_back - half  # cannot pass the item in front
            ahead_back = it.x - half
        for it in [i for i in self.items if i.x - half > p.belt_length]:
            self.items.remove(it)
            self.accepted.append(it)

        # --- feeder: one item per rising edge of the release output
        rel = self.coil("feeder_release")
        has_item = not self.faults.feeder_empty and not (self.queue_only and not self.weight_queue)
        if rel and not self._feeder_prev and has_item:
            clear = all(it.x > p.x_feed + p.item_length + p.feeder_clearance for it in self.items)
            if clear:
                self.add_item(self.next_weight())
        self._feeder_prev = rel

        # --- pusher (single acting, spring return; valve powered via safety relay)
        sol = self.coil("div_extend") and safety_ok
        if sol and self.air_ok():
            self.pusher_pos = min(1.0, self.pusher_pos + dt / p.stroke_time)
        else:
            self.pusher_pos = max(0.0, self.pusher_pos - dt / p.stroke_time)
        if self.pusher_pos >= 0.5 and self._push_armed:
            self._push_armed = False
            for it in [i for i in self.items if abs(i.x - p.pusher_center) <= p.pusher_half]:
                self.items.remove(it)
                self.rejected.append(it)
                self._chute_events.append(self.t + p.chute_delay)
                if not self.panel.bin_removed:
                    self.bin_count += 1
        if self.pusher_pos <= 0.1:
            self._push_armed = True

        # --- load cell: weight resting on the platform, first-order lag
        lo, hi = p.scale_center - p.scale_half, p.scale_center + p.scale_half
        load = 0.0
        for it in self.items:
            a, b = it.x - half, it.x + half
            overlap = max(0.0, min(b, hi) - max(a, lo))
            load += it.weight_g * overlap / p.item_length
        self._loadcell_g += (load - self._loadcell_g) * min(1.0, dt / p.loadcell_tau)

        # --- photo-eyes with response delay
        self._pe["pe_infeed"].update(self._blocked(p.x_pe_infeed), dt)
        self._pe["pe_scan"].update(self._blocked(p.x_pe_scan), dt)
        self._pe["pe_divert"].update(self._blocked(p.x_pe_divert), dt)
        self._pe["pe_exit"].update(self._blocked(p.x_pe_exit), dt)

        # --- remote I/O adapter heartbeat
        if not self.faults.io_freeze:
            self._hb_t += dt
            while self._hb_t >= p.heartbeat_period:
                self._hb_t -= p.heartbeat_period
                self.heartbeat = (self.heartbeat + 1) & 0x7FFF

        self._chute_events = [te for te in self._chute_events if self.t < te + p.chute_pulse]

    # -------------------------------------------------------- sensors
    def chute_blocked(self) -> bool:
        return any(te <= self.t < te + self.p.chute_pulse for te in self._chute_events)

    def sensor_values(self) -> dict[str, bool]:
        """Physical sensor states before stuck-sensor faults are applied."""
        return {
            "pb_start": self.panel.start_pressed,
            "pb_stop_ok": not self.panel.stop_pressed,
            "estop_ok": self.estop_chain_ok(),
            "pb_reset": self.panel.reset_pressed,
            "guard_closed": not self.panel.guard_open,
            "air_ok": self.air_ok(),
            "pe_infeed": self._pe["pe_infeed"].out,
            "pe_scan": self._pe["pe_scan"].out,
            "pe_divert": self._pe["pe_divert"].out,
            "pe_exit": self._pe["pe_exit"].out,
            "pe_reject": self.chute_blocked(),
            "m1_run_fb": self._run_fb.out and not self.faults.run_fb_broken,
            "m1_ol_ok": not self.faults.overload,
            "div_extended": self.pusher_pos >= 0.98,
            "div_retracted": self.pusher_pos <= 0.02,
            "m2_run_fb": self._m2_fb.out and not self.faults.m2_run_fb_broken,
            "m2_ol_ok": not self.faults.m2_overload,
            "bin_in_place": not self.panel.bin_removed,
        }

    def discrete_inputs(self) -> list[bool]:
        vals = self.sensor_values()
        vals.update(self.faults.stuck)
        di = [False] * iomap.N_DI
        for sig in iomap.DI:
            di[sig.index] = bool(vals[sig.name])
        return di

    def weight_g(self) -> float:
        return self._loadcell_g + self.rng.gauss(0.0, self.p.loadcell_noise_g)

    def input_registers(self) -> list[int]:
        ir = [0] * iomap.N_IR
        w = iomap.ua_from_value(self.weight_g(), iomap.WEIGHT_FULL_SCALE_G)
        v = iomap.ua_from_value(self.speed * 1000.0, iomap.SPEED_FULL_SCALE_MM_S)
        if "weight_ua" in self.faults.analog_dropout:
            w = 0
        if "speed_ua" in self.faults.analog_dropout:
            v = 0
        ir[iomap.BY_NAME["weight_ua"].index] = w
        ir[iomap.BY_NAME["speed_ua"].index] = v
        ir[iomap.BY_NAME["loop_in"].index] = self.loop_in & 0xFFFF
        ir[iomap.BY_NAME["io_heartbeat"].index] = self.heartbeat
        return ir

    # --------------------------------------------------------- status
    def snapshot(self) -> dict:
        return {
            "t": round(self.t, 4),
            "speed_mm_s": round(self.speed * 1000.0, 1),
            "drive_powered": self.drive_powered,
            "m2_powered": self.m2_powered,
            "bin_count": self.bin_count,
            "pusher_pos": round(self.pusher_pos, 3),
            "belt_load_kg": round(self.belt_load_kg(), 3),
            "items": [{"id": i.id, "x": round(i.x, 4), "weight_g": round(i.weight_g, 1), "jammed": i.jammed} for i in self.items],
            "accepted": [{"id": i.id, "weight_g": round(i.weight_g, 1)} for i in self.accepted],
            "rejected": [{"id": i.id, "weight_g": round(i.weight_g, 1)} for i in self.rejected],
            "sensors": self.sensor_values(),
            "di": self.discrete_inputs(),
            "ir": self.input_registers(),
            "coils": list(self.coils),
            "hregs": list(self.hregs),
            "outputs_valid": self.outputs_valid(),
            "panel": vars(self.panel).copy(),
            "faults": {
                "stuck": dict(self.faults.stuck),
                "jam_x": self.faults.jam_x,
                "overload": self.faults.overload,
                "analog_dropout": sorted(self.faults.analog_dropout),
                "air_loss": self.faults.air_loss,
                "io_freeze": self.faults.io_freeze,
                "feeder_empty": self.faults.feeder_empty,
                "run_fb_broken": self.faults.run_fb_broken,
                "m2_overload": self.faults.m2_overload,
                "m2_run_fb_broken": self.faults.m2_run_fb_broken,
            },
            "queue_only": self.queue_only,
            "weight_queue": list(self.weight_queue),
        }
