"""Modbus TCP client for the PLC's HMI interface (OpenPLC slave, port 502).

Used by the HMI backend, the system tests and the benchmark.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from pymodbus.client import ModbusTcpClient
from pymodbus.exceptions import ModbusException

from cell import iomap, tags
from cell.tags import to_int16

# pymodbus logs every timeout at ERROR level; this client handles them itself
logging.getLogger("pymodbus").setLevel(logging.CRITICAL)


class PlcError(RuntimeError):
    pass


class PlcClient:
    def __init__(self, host: str = "plc", port: int = 502, timeout: float = 1.0):
        self.client = ModbusTcpClient(host, port=port, timeout=timeout, retries=1)
        self._lock = threading.Lock()  # pymodbus sync client is not thread safe

    # ------------------------------------------------------------ basics
    def connect(self, wait_s: float = 0.0) -> bool:
        """Connect and prove the PLC answers (a TCP accept alone can come from
        a port proxy while the runtime is still starting)."""
        deadline = time.monotonic() + wait_s
        while True:
            try:
                if self.client.connect():
                    self.read_mw(tags.MW_STEP, 1)
                    return True
            except (PlcError, ModbusException, OSError):
                self.client.close()
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.25)

    def _call(self, fn, *args, **kw):
        """Run one Modbus request; on a broken connection reconnect and retry once."""
        with self._lock:
            for attempt in (0, 1):
                try:
                    if not self.client.connected:
                        self.client.connect()
                    rr = fn(*args, **kw)
                    if rr.isError():
                        raise PlcError(str(rr))
                    return rr
                except (ModbusException, OSError) as e:
                    self.client.close()
                    if attempt:
                        raise PlcError(str(e)) from e
        raise AssertionError("unreachable")

    def close(self) -> None:
        self.client.close()

    def read_mw(self, start: int = 0, count: int = tags.MW_BLOCK_LEN) -> list[int]:
        rr = self._call(self.client.read_holding_registers, tags.mw(start), count=count, slave=1)
        return list(rr.registers)

    def write_mw(self, n: int, value: int) -> None:
        self._call(self.client.write_register, tags.mw(n), value & 0xFFFF, slave=1)

    # ---------------------------------------------------------- commands
    def command(self, name: str, wait: bool = True, timeout: float = 1.0) -> float:
        """Send a one-shot command; return ms until the PLC consumed it.

        %MW0 is written as a whole word, so a write from another client before
        the next scan replaces it. Stop goes to its own word, where every
        client writes the same value, and cannot be overwritten.
        """
        word, value = (tags.MW_STOP_CMD, 1) if name == "stop" else (tags.MW_CMD, 1 << tags.CMD_BITS[name])
        t0 = time.perf_counter()
        self.write_mw(word, value)
        if not wait:
            return 0.0
        while time.perf_counter() - t0 < timeout:
            if self.read_mw(word, 1)[0] == 0:
                return (time.perf_counter() - t0) * 1000.0
        raise PlcError(f"command {name} not consumed within {timeout} s")

    def ack(self, alarm_names: list[str] | None = None) -> None:
        if alarm_names is None:
            self.command("ack_all")
            return
        mask = 0
        for n in alarm_names:
            mask |= 1 << tags.ALARM_BY_NAME[n].bit
        self.write_mw(tags.MW_ACK_MASK, mask)

    def jog(self, on: bool) -> None:
        self.write_mw(tags.MW_JOG, 1 << tags.JOG_CONVEYOR_BIT if on else 0)

    def set_speed_sp(self, mm_s: int) -> None:
        self.write_mw(tags.MW_SPEED_SP, int(mm_s))

    def set_bin_capacity(self, items: int) -> None:
        self.write_mw(tags.MW_BIN_CAP, int(items))

    def set_weight_window(self, lo_g: int, hi_g: int) -> None:
        self.write_mw(tags.MW_WEIGHT_MIN, int(lo_g))
        self.write_mw(tags.MW_WEIGHT_MAX, int(hi_g))

    # ------------------------------------------------------------- tags
    def tags(self) -> dict[str, Any]:
        return decode(self.read_mw())

    def field_io(self) -> dict[str, Any]:
        """Raw remote I/O image as the PLC sees it (%IX100.., %QX100.., %IW100.., %QW100..)."""
        c = self.client
        di = self._call(c.read_discrete_inputs, iomap.OPENPLC_DI_OFFSET, count=iomap.N_DI, slave=1).bits
        co = self._call(c.read_coils, iomap.OPENPLC_COIL_OFFSET, count=iomap.N_CO, slave=1).bits
        ir = self._call(c.read_input_registers, iomap.OPENPLC_IR_OFFSET, count=iomap.N_IR, slave=1).registers
        hr = self._call(c.read_holding_registers, iomap.OPENPLC_HR_QW_OFFSET, count=iomap.N_HR, slave=1).registers
        out: dict[str, Any] = {}
        for s in iomap.DI:
            out[s.name] = bool(di[s.index])
        for s in iomap.CO:
            out[s.name] = bool(co[s.index])
        for s in iomap.IR:
            out[s.name] = ir[s.index]
        for s in iomap.HR:
            out[s.name] = hr[s.index]
        return out


def decode(regs: list[int]) -> dict[str, Any]:
    """Turn the %MW0..%MW37 block into a readable dict."""
    active = regs[tags.MW_ALM_ACTIVE]
    unack = regs[tags.MW_ALM_UNACK]
    alarms = []
    for a in tags.ALARMS:
        is_active = bool(active >> a.bit & 1)
        is_unack = bool(unack >> a.bit & 1)
        if is_active or is_unack:
            state = ("ACTIVE" if is_active else "RTN") + ("_UNACK" if is_unack else "_ACK")
            alarms.append({"bit": a.bit, "name": a.name, "text": a.text, "trip": a.trip, "state": state, "active": is_active, "unacked": is_unack})
    step = to_int16(regs[tags.MW_STEP])
    return {
        "step": step,
        "step_name": tags.STEPS.get(step, f"STEP_{step}"),
        "mode": "AUTO" if regs[tags.MW_MODE] == 1 else "MANUAL",
        "status": tags.bits(regs[tags.MW_STATUS], tags.STATUS_BITS),
        "permissive": tags.bits(regs[tags.MW_PERMISSIVE], tags.PERMISSIVE_BITS),
        "alarm_active_word": active,
        "alarm_unack_word": unack,
        "alarms": alarms,
        "counts": {
            "total": to_int16(regs[tags.MW_CNT_TOTAL]),
            "pass": to_int16(regs[tags.MW_CNT_PASS]),
            "reject": to_int16(regs[tags.MW_CNT_REJECT]),
        },
        "weight_g": to_int16(regs[tags.MW_WEIGHT]),
        "last_weight_g": to_int16(regs[tags.MW_LAST_WEIGHT]),
        "last_result": {0: "-", 1: "ACCEPT", 2: "REJECT"}.get(regs[tags.MW_LAST_RESULT], "?"),
        "speed_mm_s": to_int16(regs[tags.MW_SPEED]),
        "speed_ref_pct": to_int16(regs[tags.MW_SPEED_REF]) / 100.0,
        "speed_sp_mm_s": to_int16(regs[tags.MW_SPEED_SP]),
        "weight_min_g": to_int16(regs[tags.MW_WEIGHT_MIN]),
        "weight_max_g": to_int16(regs[tags.MW_WEIGHT_MAX]),
        "jam_zone": tags.ZONES.get(regs[tags.MW_JAM_ZONE], "?"),
        "pe_fault_id": tags.ZONES.get(regs[tags.MW_PE_FAULT_ID], "?"),
        "takeaway": {
            **tags.bits(regs[tags.MW_TK_STATUS], tags.TK_STATUS_BITS),
            "bin_count": to_int16(regs[tags.MW_BIN_COUNT]),
            "bin_capacity": to_int16(regs[tags.MW_BIN_CAP]),
        },
        "diag": {
            "scan_count": regs[tags.MW_SCAN_COUNT],
            "exec_last_us": regs[tags.MW_EXEC_LAST_US],
            "exec_max_us": regs[tags.MW_EXEC_MAX_US],
            "lat_last_us": regs[tags.MW_LAT_LAST_US],
            "lat_max_us": regs[tags.MW_LAT_MAX_US],
        },
    }
