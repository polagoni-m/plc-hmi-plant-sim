"""PRG_Takeaway - reject take-away conveyor M2 and reject bin, in ladder (LD).

Rejected items drop through the chute onto a short take-away conveyor (M2)
that carries them into a reject bin. This program runs in the same 10 ms
task as PRG_SortCell (ST), after it. The two programs exchange data only
through the global variables declared in plc/st/99_config.st.

This file is the rung list; ``python tools/gen_ladder.py`` writes it as
PLCopen XML to plc/ld/plc.xml, the file the PLC build compiles.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from ladder import NC, NO, PC, Block, Coil, Par, ResetCoil, Rung, Ser, SetCoil, Var  # noqa: E402

POU = "PRG_Takeaway"
INSTANCE = "Takeaway"
TASK = ("MainTask", "T#10ms", 0)

DESCRIPTION = (
    "Reject take-away conveyor M2 and reject bin. Starts with the line and "
    "proves it runs before the main sequence may move (downstream first), runs "
    "on 3 s after the line stops, latches its faults until reset, counts the "
    "rejects in the bin and reports ready / running / fault / bin full."
)

# Globals shared with PRG_SortCell (same declarations as in plc/st/99_config.st)
GLOBALS = [
    Var("I_EStopOk", "BOOL", "%IX100.2", doc="safety relay: E-stop chain healthy"),
    Var("I_GuardClosed", "BOOL", "%IX100.4", doc="guard door switch"),
    Var("I_PeReject", "BOOL", "%IX101.2", doc="reject chute confirm sensor"),
    Var("H_BinCap", "INT", "%MW37", doc="HMI: reject bin capacity, items"),
    Var("G_LineRun", "BOOL", doc="ST -> LD: main sequence wants the line running (steps 5..80)"),
    Var("G_ResetReq", "BOOL", doc="ST -> LD: reset request (field PB or HMI), one scan"),
    Var("G_ResetCnt", "BOOL", doc="ST -> LD: HMI reset counters, one scan"),
    Var("G_TkPerm", "BOOL", doc="LD -> ST: take-away permissive chain made"),
    Var("G_TkReady", "BOOL", doc="LD -> ST: take-away ready (permissive and bin not full)"),
    Var("G_TkRunning", "BOOL", doc="LD -> ST: M2 commanded and run feedback present"),
    Var("G_TkFault", "BOOL", doc="LD -> ST: latched take-away fault"),
    Var("G_BinFull", "BOOL", doc="LD -> ST: reject bin full"),
]

VARS = [Var(g.name, g.type, kind="external") for g in GLOBALS] + [
    Var("I_M2RunFb", "BOOL", "%IX101.7", doc="M2 contactor auxiliary contact (run feedback)"),
    Var("I_M2OlOk", "BOOL", "%IX102.0", doc="M2 overload relay, NC (TRUE = healthy)"),
    Var("I_BinInPlace", "BOOL", "%IX102.1", doc="reject bin in place (proximity switch)"),
    Var("Q_M2Run", "BOOL", "%QX100.7", doc="M2 contactor coil"),
    Var("Q_BinLamp", "BOOL", "%QX101.0", doc="beacon at the reject bin"),
    Var("H_BinCount", "INT", "%MW36", doc="HMI: rejects in the bin"),
    Var("M2RunCmd", "BOOL", doc="M2 run command (sealed in)"),
    Var("RunOn", "BOOL", doc="run-on timer output"),
    Var("BlinkA", "BOOL"),
    Var("BlinkB", "BOOL"),
    Var("tofRunOn", "TOF"),
    Var("tonM2Fb", "TON"),
    Var("ctuBin", "CTU"),
    Var("tonBlinkA", "TON"),
    Var("tonBlinkB", "TON"),
]

RUNGS = [
    Rung(
        "Take-away permissive chain: E-stop chain healthy, guard closed, M2 overload relay healthy, bin in place, no latched fault",
        Ser(NO("I_EStopOk"), NO("I_GuardClosed"), NO("I_M2OlOk"), NO("I_BinInPlace"), NC("G_TkFault")),
        [Coil("G_TkPerm")],
    ),
    Rung(
        "Run-on timer (TOF): M2 keeps running 3 s after the line stops, so the chute is carried empty",
        block=Block("TOF", "tofRunOn", {"IN": NO("G_LineRun"), "PT": "T#3s"}, {"Q": [Coil("RunOn")]}),
    ),
    Rung(
        "M2 start / stop with seal-in: starts on the line start edge, holds itself, drops at the end of the run-on or when the permissive breaks (no automatic restart)",
        Ser(Par(PC("G_LineRun"), NO("M2RunCmd")), NO("RunOn"), NO("G_TkPerm")),
        [Coil("M2RunCmd")],
    ),
    Rung(
        "Run feedback monitor (TON): run command without feedback for 1 s = fail to start or lost feedback, latch the fault",
        block=Block(
            "TON", "tonM2Fb", {"IN": Ser(NO("M2RunCmd"), NC("I_M2RunFb")), "PT": "T#1s"}, {"Q": [SetCoil("G_TkFault")]}
        ),
    ),
    Rung("M2 overload relay tripped: latch the fault", NC("I_M2OlOk"), [SetCoil("G_TkFault")]),
    Rung(
        "Fault reset: only accepted once the overload relay is healthy again",
        Ser(NO("G_ResetReq"), NO("I_M2OlOk")),
        [ResetCoil("G_TkFault")],
    ),
    Rung(
        "Reject bin counter (CTU): one count per item seen by the chute sensor; reset when the bin is put back (emptied) or from the HMI",
        block=Block(
            "CTU",
            "ctuBin",
            {"CU": NO("I_PeReject"), "R": Par(PC("I_BinInPlace"), NO("G_ResetCnt")), "PV": "H_BinCap"},
            {"Q": [Coil("G_BinFull")], "CV": "H_BinCount"},
        ),
    ),
    Rung(
        "Take-away ready for the main sequence: permissive made and bin not full",
        Ser(NO("G_TkPerm"), NC("G_BinFull")),
        [Coil("G_TkReady")],
    ),
    Rung("Running proven: run command and run feedback", Ser(NO("M2RunCmd"), NO("I_M2RunFb")), [Coil("G_TkRunning")]),
    Rung(
        "Flasher, part 1 (TON): 0.5 s off",
        block=Block("TON", "tonBlinkA", {"IN": NC("BlinkB"), "PT": "T#500ms"}, {"Q": [Coil("BlinkA")]}),
    ),
    Rung(
        "Flasher, part 2 (TON): 0.5 s on",
        block=Block("TON", "tonBlinkB", {"IN": NO("BlinkA"), "PT": "T#500ms"}, {"Q": [Coil("BlinkB")]}),
    ),
    Rung(
        "Bin beacon: steady = bin full, flashing = take-away fault",
        Par(NO("G_BinFull"), Ser(NO("G_TkFault"), NO("BlinkA"))),
        [Coil("Q_BinLamp")],
    ),
    Rung("M2 contactor output", NO("M2RunCmd"), [Coil("Q_M2Run")]),
]
