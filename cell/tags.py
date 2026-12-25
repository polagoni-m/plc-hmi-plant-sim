"""HMI tag map of the PLC program (OpenPLC Modbus slave side).

OpenPLC exposes %MWn as holding register 1024 + n. These definitions must
match the AT %MW declarations in the PLC sources (plc/st/*.st and the ladder
program plc/ld/plc.xml), checked by tests/unit/test_iomap.py.
"""

from __future__ import annotations

from dataclasses import dataclass

MW_BASE = 1024  # holding register address of %MW0


def mw(n: int) -> int:
    """Holding register address of %MWn."""
    return MW_BASE + n


# ---------------------------------------------------------------- %MW words
MW_CMD = 0
MW_JOG = 1
MW_SPEED_SP = 2
MW_WEIGHT_MIN = 3
MW_WEIGHT_MAX = 4
MW_ACK_MASK = 5
MW_STOP_CMD = 6  # stop has its own word, see PlcClient.command
MW_STEP = 10
MW_STATUS = 11
MW_ALM_ACTIVE = 12
MW_ALM_UNACK = 13
MW_CNT_TOTAL = 14
MW_CNT_PASS = 15
MW_CNT_REJECT = 16
MW_WEIGHT = 17
MW_LAST_WEIGHT = 18
MW_SPEED = 19
MW_SPEED_REF = 20
MW_PERMISSIVE = 21
MW_JAM_ZONE = 22
MW_PE_FAULT_ID = 23
MW_LAST_RESULT = 24
MW_MODE = 25
MW_SCAN_COUNT = 30
MW_EXEC_LAST_US = 31
MW_EXEC_MAX_US = 32
MW_LAT_LAST_US = 33
MW_LAT_MAX_US = 34
MW_TK_STATUS = 35  # reject take-away status bits (ST packs them)
MW_BIN_COUNT = 36  # rejects in the bin (ladder program, CTU.CV)
MW_BIN_CAP = 37  # reject bin capacity setpoint (ladder program, CTU.PV)

MW_BLOCK_LEN = 38  # %MW0..%MW37 are read in one request

# (word, ST variable) pairs, checked against the ST source
MW_VARS = {
    MW_CMD: "H_Cmd",
    MW_JOG: "H_Jog",
    MW_SPEED_SP: "H_SpeedSp",
    MW_WEIGHT_MIN: "H_WeightMin",
    MW_WEIGHT_MAX: "H_WeightMax",
    MW_ACK_MASK: "H_AckMask",
    MW_STOP_CMD: "H_StopCmd",
    MW_STEP: "H_Step",
    MW_STATUS: "H_Status",
    MW_ALM_ACTIVE: "H_AlmActive",
    MW_ALM_UNACK: "H_AlmUnack",
    MW_CNT_TOTAL: "H_CntTotal",
    MW_CNT_PASS: "H_CntPass",
    MW_CNT_REJECT: "H_CntReject",
    MW_WEIGHT: "H_Weight",
    MW_LAST_WEIGHT: "H_LastWeight",
    MW_SPEED: "H_Speed",
    MW_SPEED_REF: "H_SpeedRef",
    MW_PERMISSIVE: "H_Permissive",
    MW_JAM_ZONE: "H_JamZone",
    MW_PE_FAULT_ID: "H_PeFaultId",
    MW_LAST_RESULT: "H_LastResult",
    MW_MODE: "H_Mode",
    MW_SCAN_COUNT: "H_ScanCount",
    MW_EXEC_LAST_US: "H_ExecLastUs",
    MW_EXEC_MAX_US: "H_ExecMaxUs",
    MW_LAT_LAST_US: "H_LatLastUs",
    MW_LAT_MAX_US: "H_LatMaxUs",
    MW_TK_STATUS: "H_TkStatus",
    MW_BIN_COUNT: "H_BinCount",
    MW_BIN_CAP: "H_BinCap",
}

# ------------------------------------------------------- command bits (%MW0)
CMD_BITS = {
    "start": 0,
    "stop": 1,
    "cycle_stop": 2,
    "reset": 3,
    "ack_all": 4,
    "auto": 5,
    "manual": 6,
    "reset_counters": 7,
    "divert_toggle": 8,
    "reset_stats": 9,
    "feed_one": 10,
}

JOG_CONVEYOR_BIT = 0

# ------------------------------------------------------- status bits (%MW11)
STATUS_BITS = {
    "auto": 0,
    "motor_running": 1,
    "estop_latched": 2,
    "tripped": 3,
    "cycle_stop_pending": 4,
    "ready": 5,
    "horn": 6,
    "lamp_green": 7,
    "lamp_amber": 8,
    "lamp_red": 9,
    "io_ok": 10,
    "warning": 11,
    "pid_enabled": 12,
    "pusher_extended": 13,
    "weight_signal_fault": 14,
    "jogging": 15,
}

# --------------------------------------------------- permissive bits (%MW21)
PERMISSIVE_BITS = {
    "estop_ok": 0,
    "guard_closed": 1,
    "air_ok": 2,
    "drive_ok": 3,
    "no_trip": 4,
    "io_ok": 5,
    "auto_mode": 6,
    "stop_released": 7,
    "takeaway_ready": 8,
}

# ------------------------------------- reject take-away status bits (%MW35)
TK_STATUS_BITS = {
    "permissive": 0,  # E-stop, guard, M2 overload, bin in place, no fault
    "ready": 1,  # permissive and bin not full
    "running": 2,  # M2 commanded and run feedback present
    "fault": 3,  # latched in the ladder program
    "bin_full": 4,
    "line_run": 5,  # main sequence demands the line (steps 5..80)
}


# ---------------------------------------------------------------- alarms
@dataclass(frozen=True)
class AlarmDef:
    bit: int
    name: str
    text: str
    trip: bool  # stops the cell and needs a reset


ALARMS = [
    AlarmDef(0, "ESTOP", "Emergency stop pressed", True),
    AlarmDef(1, "GUARD_OPEN", "Guard door opened", True),
    AlarmDef(2, "M1_OVERLOAD", "Conveyor motor overload tripped", True),
    AlarmDef(3, "M1_FEEDBACK", "Conveyor drive: no run feedback", True),
    AlarmDef(4, "JAM", "Conveyor jam", True),
    AlarmDef(5, "PE_FAULT", "Photo-eye fault (stuck / missed item)", True),
    AlarmDef(6, "WEIGHT_SIGNAL", "Load cell signal fault - rejecting all items", False),
    AlarmDef(7, "SPEED_SIGNAL", "Tachometer signal fault - speed loop open", False),
    AlarmDef(8, "DIVERTER", "Pusher end-position timeout", True),
    AlarmDef(9, "AIR_LOW", "Air pressure low", True),
    AlarmDef(10, "REJECT_NOT_CONFIRMED", "Reject not confirmed by chute sensor", True),
    AlarmDef(11, "IO_COMM", "Remote I/O communication lost", True),
    AlarmDef(12, "SPEED_DEVIATION", "Belt speed deviation", False),
    AlarmDef(13, "NO_PRODUCT", "Feeder empty - no item at infeed", False),
    AlarmDef(14, "TAKEAWAY", "Reject take-away M2 fault (overload / no run feedback / stopped)", True),
    AlarmDef(15, "BIN_FULL", "Reject bin full - cycle stop, empty the bin", False),
]
ALARM_BY_NAME = {a.name: a for a in ALARMS}
TRIP_MASK = sum(1 << a.bit for a in ALARMS if a.trip)  # must equal TRIP_MASK in ST

# ------------------------------------------------------- sequence steps
STEPS = {
    0: "STOPPED",
    5: "PRESTART",
    10: "STARTING",
    20: "PURGE",
    30: "FEED_READY",
    32: "FEED_RELEASE",
    40: "TO_SCAN",
    50: "WEIGH",
    60: "TO_DIVERT",
    70: "DIVERT_EXTEND",
    72: "DIVERT_RETRACT",
    80: "TO_EXIT",
    100: "FAULTED",
}

ZONES = {0: "-", 1: "infeed", 2: "scale", 3: "divert", 4: "exit"}


def bits(word: int, table: dict[str, int]) -> dict[str, bool]:
    return {name: bool(word >> bit & 1) for name, bit in table.items()}


def to_int16(v: int) -> int:
    return v - 0x10000 if v >= 0x8000 else v
