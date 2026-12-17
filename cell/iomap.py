"""Field I/O map: plant signals <-> remote I/O Modbus addresses <-> PLC addresses.

The plant simulator is a Modbus TCP *server* (a remote I/O node). The OpenPLC
runtime is the Modbus *client* (master): its "slave device" polling maps the
node's tables into the PLC address space starting at %IX100.0 / %QX100.0 /
%IW100 / %QW100 (that offset is fixed by OpenPLC's modbus_master.cpp).

This module is the single source of truth for that map. The plant, the HMI,
the tests and docs/io_map.md all use it, and tests/unit/test_iomap.py checks
it against the AT declarations in the PLC sources: plc/st/*.st (ST program
and the located globals in 99_config.st) and plc/ld/plc.xml (ladder program).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Signal:
    name: str  # identifier used in Python
    plc_var: str  # variable name in the ST program
    table: str  # "di", "co", "ir", "hr" (Modbus table on the remote I/O node)
    index: int  # address inside that table (0-based)
    desc: str

    @property
    def plc_address(self) -> str:
        """IEC address the OpenPLC Modbus master maps this signal to."""
        if self.table in ("di", "co"):
            byte, bit = divmod(self.index, 8)
            prefix = "%IX" if self.table == "di" else "%QX"
            return f"{prefix}{100 + byte}.{bit}"
        prefix = "%IW" if self.table == "ir" else "%QW"
        return f"{prefix}{100 + self.index}"

    @property
    def direction(self) -> str:
        return "plant -> PLC" if self.table in ("di", "ir") else "PLC -> plant"


# Discrete inputs (plant -> PLC)
DI = [
    Signal("pb_start", "I_PbStart", "di", 0, "Start push button (NO)"),
    Signal("pb_stop_ok", "I_PbStop", "di", 1, "Stop push button (NC, TRUE = released)"),
    Signal("estop_ok", "I_EStopOk", "di", 2, "Safety relay status (TRUE = E-stop chain healthy)"),
    Signal("pb_reset", "I_PbReset", "di", 3, "Reset push button (NO)"),
    Signal("guard_closed", "I_GuardClosed", "di", 4, "Guard door interlock switch"),
    Signal("air_ok", "I_AirOk", "di", 5, "Air pressure switch"),
    Signal("pe_infeed", "I_PeInfeed", "di", 6, "Photo-eye at infeed (TRUE = blocked)"),
    Signal("pe_scan", "I_PeScan", "di", 7, "Photo-eye at weigh platform"),
    Signal("pe_divert", "I_PeDivert", "di", 8, "Photo-eye at pusher"),
    Signal("pe_exit", "I_PeExit", "di", 9, "Photo-eye at belt end"),
    Signal("pe_reject", "I_PeReject", "di", 10, "Reject chute confirm sensor"),
    Signal("m1_run_fb", "I_M1RunFb", "di", 11, "Conveyor drive running feedback"),
    Signal("m1_ol_ok", "I_M1OlOk", "di", 12, "Motor overload relay (NC, TRUE = healthy)"),
    Signal("div_extended", "I_DivExtended", "di", 13, "Pusher extended reed switch"),
    Signal("div_retracted", "I_DivRetracted", "di", 14, "Pusher retracted reed switch"),
    Signal("m2_run_fb", "I_M2RunFb", "di", 15, "Reject take-away M2: contactor auxiliary contact (run feedback)"),
    Signal("m2_ol_ok", "I_M2OlOk", "di", 16, "Reject take-away M2: overload relay (NC, TRUE = healthy)"),
    Signal("bin_in_place", "I_BinInPlace", "di", 17, "Reject bin in place (proximity switch)"),
]

# Coils (PLC -> plant)
CO = [
    Signal("m1_run", "Q_M1Run", "co", 0, "Conveyor drive run command"),
    Signal("div_extend", "Q_DivExtend", "co", 1, "Pusher solenoid valve"),
    Signal("feeder_release", "Q_FeederRel", "co", 2, "Feeder release (one item per rising edge)"),
    Signal("lamp_green", "Q_LampGreen", "co", 3, "Stack light green"),
    Signal("lamp_amber", "Q_LampAmber", "co", 4, "Stack light amber"),
    Signal("lamp_red", "Q_LampRed", "co", 5, "Stack light red"),
    Signal("horn", "Q_Horn", "co", 6, "Horn"),
    Signal("m2_run", "Q_M2Run", "co", 7, "Reject take-away M2 contactor"),
    Signal("bin_lamp", "Q_BinLamp", "co", 8, "Beacon at the reject bin (steady = full, flashing = take-away fault)"),
]

# Input registers (plant -> PLC)
IR = [
    Signal("weight_ua", "I_WeightRaw", "ir", 0, "Load cell 4-20 mA, in uA (0..2000 g)"),
    Signal("speed_ua", "I_SpeedRaw", "ir", 1, "Belt tachometer 4-20 mA, in uA (0..1000 mm/s)"),
    Signal("loop_in", "I_LoopIn", "ir", 2, "Latency test word (PLC echoes it)"),
    Signal("io_heartbeat", "I_IoHeartbeat", "ir", 3, "Remote I/O heartbeat counter (+1 every 50 ms)"),
]

# Holding registers written by the PLC (PLC -> plant)
HR = [
    Signal("speed_ref_mv", "Q_M1SpeedRef", "hr", 0, "Drive speed reference 0-10 V, in mV (0..100 %)"),
    Signal("loop_out", "Q_LoopOut", "hr", 1, "Latency test word echo"),
]

ALL = DI + CO + IR + HR
BY_NAME = {s.name: s for s in ALL}

N_DI = 18
N_CO = 9
N_IR = 4
N_HR = 2

# Analog conventions (shared by plant and PLC)
UA_AT_4MA = 4000
UA_AT_20MA = 20000
WEIGHT_FULL_SCALE_G = 2000.0
SPEED_FULL_SCALE_MM_S = 1000.0
SPEED_REF_FULL_SCALE_MV = 10000


def ua_from_value(value: float, full_scale: float) -> int:
    """Engineering value -> 4-20 mA loop current in uA."""
    frac = min(max(value / full_scale, 0.0), 1.0)
    return int(round(UA_AT_4MA + frac * (UA_AT_20MA - UA_AT_4MA)))


def value_from_ua(ua: int, full_scale: float) -> float:
    return (ua - UA_AT_4MA) / (UA_AT_20MA - UA_AT_4MA) * full_scale


# OpenPLC Modbus slave (HMI side) addressing of the remote I/O image,
# used by the HMI to display raw field I/O.
OPENPLC_DI_OFFSET = 800  # %IX100.0 -> discrete input 800
OPENPLC_COIL_OFFSET = 800  # %QX100.0 -> coil 800
OPENPLC_IR_OFFSET = 100  # %IW100 -> input register 100
OPENPLC_HR_QW_OFFSET = 100  # %QW100 -> holding register 100
