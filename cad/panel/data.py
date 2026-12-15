"""Control panel design data for the checkweigher cell (concept level).

This is the panel designer's input: which card and channel each signal is
wired to, through which terminal, from which field device, in which cable.
It is written out by hand, not derived from cell/iomap.py, so that
cad/panel/check.py can cross-check the two (and the generated drawings) and
catch a wiring-design error the way a design review would.

Conventions (see also the cover sheet):
  device tags   IEC 81346-2 letter codes with a leading dash: -A module,
                -B sensor, -F protective device, -G supply, -K relay/contactor,
                -M motor, -P signalling, -Q switch, -S push button, -T/U
                converter (VFD), -W cable, -X terminal strip, -Y valve.
  wire numbers  I/O wires carry the PLC address without the '%' (I100.6,
                Q100.1, IW100); power and control wires carry the sheet
                number and a running index (301, 302, ...); supply potentials
                have names (L1, N, PE, 24V1..24V5, 0V).
  terminals     strip:number, e.g. X3:7. Sensor terminals are 3-level
                (signal / +24 V / 0 V), output and analog terminals 2- or
                3-level; one terminal number per field signal.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Card:
    tag: str  # -A2
    kind: str  # DI / DO / AI / AO
    channels: int
    desc: str
    table: str  # Modbus table on the remote I/O node: di / co / ir / hr
    first_index: int  # Modbus index of channel 0


CARDS = [
    Card("-A2", "DI", 16, "Digital input module, 16 ch, 24 VDC, sinking (for PNP sensors)", "di", 0),
    Card("-A3", "DO", 8, "Digital output module, 8 ch, 24 VDC, sourcing, 0.5 A per channel", "co", 0),
    Card("-A4", "AI", 4, "Analog input module, 4 ch, 4-20 mA, single-ended", "ir", 0),
    Card("-A5", "AO", 2, "Analog output module, 2 ch, 0-10 V", "hr", 0),
]
CARD_BY_TAG = {c.tag: c for c in CARDS}


@dataclass(frozen=True)
class IOPoint:
    plc_var: str  # tag name in the ST program
    address: str  # IEC address, must match cell/iomap.py
    card: str | None  # card tag; None = process data word, not wired
    channel: int | None
    device: str  # source / destination device tag
    device_terms: str  # device terminals on the signal path
    short: str  # short function text for the drawing
    location: str  # "field" (through a terminal), "panel" (internal wiring), "none"
    terminal: str | None  # strip:number for field signals
    cable: str | None
    kind: str  # NO, NC, PNP, 4-20mA, 0-10V, coil, lamp, word


IO = [
    # ---- -A2 digital inputs
    IOPoint("I_PbStart", "%IX100.0", "-A2", 0, "-S1", "13-14", "START PB (NO)", "field", "X3:1", "-W10", "NO"),
    IOPoint("I_PbStop", "%IX100.1", "-A2", 1, "-S2", "11-12", "STOP PB (NC)", "field", "X3:2", "-W10", "NC"),
    IOPoint("I_EStopOk", "%IX100.2", "-A2", 2, "-K1", "33-34", "SAFETY RELAY OK", "panel", None, None, "NO"),
    IOPoint("I_PbReset", "%IX100.3", "-A2", 3, "-S3", "13-14", "RESET PB (NO)", "field", "X3:4", "-W10", "NO"),
    IOPoint("I_GuardClosed", "%IX100.4", "-A2", 4, "-B1", "11-12", "GUARD CLOSED", "field", "X3:5", "-W11", "NC"),
    IOPoint("I_AirOk", "%IX100.5", "-A2", 5, "-B2", "1-4", "AIR PRESSURE OK", "field", "X3:6", "-W12", "NO"),
    IOPoint("I_PeInfeed", "%IX100.6", "-A2", 6, "-B10", "BN/BK/BU", "PE INFEED", "field", "X3:7", "-W13", "PNP"),
    IOPoint("I_PeScan", "%IX100.7", "-A2", 7, "-B11", "BN/BK/BU", "PE SCALE", "field", "X3:8", "-W14", "PNP"),
    IOPoint("I_PeDivert", "%IX101.0", "-A2", 8, "-B12", "BN/BK/BU", "PE PUSHER", "field", "X3:9", "-W15", "PNP"),
    IOPoint("I_PeExit", "%IX101.1", "-A2", 9, "-B13", "BN/BK/BU", "PE EXIT", "field", "X3:10", "-W16", "PNP"),
    IOPoint("I_PeReject", "%IX101.2", "-A2", 10, "-B14", "BN/BK/BU", "CHUTE SENSOR", "field", "X3:11", "-W17", "PNP"),
    IOPoint("I_M1RunFb", "%IX101.3", "-A2", 11, "-U1", "RO1", "VFD RUNNING", "panel", None, None, "NO"),
    IOPoint("I_M1OlOk", "%IX101.4", "-A2", 12, "-F20", "95-96", "OVERLOAD OK", "panel", None, None, "NC"),
    IOPoint("I_DivExtended", "%IX101.5", "-A2", 13, "-B20", "BN/BK/BU", "PUSHER EXT", "field", "X3:14", "-W18", "PNP"),
    IOPoint("I_DivRetracted", "%IX101.6", "-A2", 14, "-B21", "BN/BK/BU", "PUSHER RET", "field", "X3:15", "-W19", "PNP"),
    # ---- -A3 digital outputs
    IOPoint("Q_M1Run", "%QX100.0", "-A3", 0, "-U1", "DI1", "VFD RUN", "panel", None, None, "coil"),
    IOPoint("Q_DivExtend", "%QX100.1", "-A3", 1, "-Y1", "A1-A2", "PUSHER VALVE", "field", "X4:2", "-W20", "coil"),
    IOPoint("Q_FeederRel", "%QX100.2", "-A3", 2, "-Y2", "A1-A2", "FEEDER RELEASE", "field", "X4:3", "-W21", "coil"),
    IOPoint("Q_LampGreen", "%QX100.3", "-A3", 3, "-P1", "X1", "LAMP GREEN", "field", "X4:4", "-W22", "lamp"),
    IOPoint("Q_LampAmber", "%QX100.4", "-A3", 4, "-P1", "X2", "LAMP AMBER", "field", "X4:5", "-W22", "lamp"),
    IOPoint("Q_LampRed", "%QX100.5", "-A3", 5, "-P1", "X3", "LAMP RED", "field", "X4:6", "-W22", "lamp"),
    IOPoint("Q_Horn", "%QX100.6", "-A3", 6, "-P2", "X1", "HORN", "field", "X4:7", "-W23", "lamp"),
    # ---- -A4 analog inputs
    IOPoint("I_WeightRaw", "%IW100", "-A4", 0, "-A20", "OUT+/OUT-", "WEIGHT 4-20 mA", "field", "X5:1", "-W30", "4-20mA"),
    IOPoint("I_SpeedRaw", "%IW101", "-A4", 1, "-B31", "OUT+/OUT-", "BELT SPEED 4-20 mA", "field", "X5:2", "-W31", "4-20mA"),
    # ---- -A5 analog outputs
    IOPoint("Q_M1SpeedRef", "%QW100", "-A5", 0, "-U1", "AI1/GND", "VFD SPEED REF", "panel", None, None, "0-10V"),
    # ---- process data words of the remote I/O node: no field wiring
    IOPoint("I_LoopIn", "%IW102", None, None, "-A1", "-", "LATENCY TEST WORD", "none", None, None, "word"),
    IOPoint("I_IoHeartbeat", "%IW103", None, None, "-A1", "-", "NODE HEARTBEAT", "none", None, None, "word"),
    IOPoint("Q_LoopOut", "%QW101", None, None, "-A1", "-", "LATENCY ECHO", "none", None, None, "word"),
]


@dataclass(frozen=True)
class Cable:
    tag: str
    frm: str
    to: str
    desc: str
    cores: str


CABLES = [
    Cable("-W1", "Site supply", "-X1", "Incoming supply, 1~ AC, 3-core + PE as per site", "L, N, PE"),
    Cable("-W2", "-X1", "-M1", "Motor cable, VFD output, shielded 4-core", "U, V, W, PE + shield"),
    Cable("-W10", "-X3 / -X6", "-A10 operator station", "Control cable, 12-core, 18 AWG", "12 numbered cores"),
    Cable("-W11", "-X3", "-B1 guard switch", "Control cable, 4-core", "4"),
    Cable("-W12", "-X3", "-B2 pressure switch", "Control cable, 4-core", "4"),
    Cable("-W13", "-X3", "-B10 PE infeed receiver", "Sensor cable, M12 A-coded, 4-core 0.34 mm2", "BN, WH, BU, BK"),
    Cable("-W14", "-X3", "-B11 PE scale receiver", "Sensor cable, M12 A-coded, 4-core 0.34 mm2", "BN, WH, BU, BK"),
    Cable("-W15", "-X3", "-B12 PE pusher receiver", "Sensor cable, M12 A-coded, 4-core 0.34 mm2", "BN, WH, BU, BK"),
    Cable("-W16", "-X3", "-B13 PE exit receiver", "Sensor cable, M12 A-coded, 4-core 0.34 mm2", "BN, WH, BU, BK"),
    Cable("-W17", "-X3", "-B14 chute sensor", "Sensor cable, M12 A-coded, 4-core 0.34 mm2", "BN, WH, BU, BK"),
    Cable("-W18", "-X3", "-B20 reed switch", "Sensor cable, M8 3-pin, 0.25 mm2", "BN, BU, BK"),
    Cable("-W19", "-X3", "-B21 reed switch", "Sensor cable, M8 3-pin, 0.25 mm2", "BN, BU, BK"),
    Cable("-W20", "-X4", "-Y1 pusher valve", "Valve connector cable, 3-core", "1, 2, PE"),
    Cable("-W21", "-X4", "-Y2 feeder release", "Valve connector cable, 3-core", "1, 2, PE"),
    Cable("-W22", "-X4", "-P1 stack light", "Control cable, 7-core", "3 signal + 3 return + PE"),
    Cable("-W23", "-X4", "-P2 horn", "Control cable, 3-core", "1, 2, PE"),
    Cable("-W24", "-X7", "-B10E..-B13E emitters", "Sensor cables, M12, 4-core 0.34 mm2 (4 off)", "BN, BU"),
    Cable("-W30", "-X5", "-A20 weight transmitter", "Instrument cable, shielded, 2-pair", "pair 1: supply, pair 2: signal"),
    Cable("-W31", "-X5", "-B31 speed transmitter", "Instrument cable, shielded, 2-pair", "pair 1: supply, pair 2: signal"),
    Cable("-W40", "-X0", "PLC / HMI network", "Ethernet patch cable, Cat 6, shielded", "RJ45"),
]


@dataclass(frozen=True)
class Item:
    tag: str
    qty: int
    category: str
    desc: str
    location: str  # panel rail / backplate / door / field
    width_mm: float = 0.0  # ASSUMED footprint width for the layout, replace from datasheets
    height_mm: float = 0.0  # ASSUMED footprint height


# Generic part descriptions only. No manufacturer part numbers are given on
# purpose: selection (and the exact footprints) comes after a load and
# protection calculation and a supplier choice.
BOM = [
    Item("-U0", 1, "Enclosure", "Wall-mount steel enclosure with mounting backplate, IP54 or better, 600 x 600 x 250 mm", "-"),
    Item("-Q1", 1, "Disconnect", "Main disconnect switch, 2-pole, lockable, door-interlocked handle", "rail 1", 54, 90),
    Item("-F1", 1, "Protection", "Miniature circuit breaker, 2-pole, power supply primary", "rail 1", 36, 90),
    Item("-F2", 1, "Protection", "Branch protection for the VFD, type and rating per VFD manual", "rail 1", 36, 90),
    Item("-KM1", 1, "Contactor", "Contactor, 24 VDC coil, 1 NO + 1 NC auxiliary (NC used for EDM)", "rail 1", 45, 85),
    Item("-F20", 1, "Protection", "Thermal motor overload relay with 95-96 NC auxiliary, set to motor FLA", "rail 1", 45, 80),
    Item("-G1", 1, "Power supply", "Power supply 24 VDC, DIN rail, sized from the 24 VDC load budget", "rail 1", 60, 125),
    Item("-F10..-F14", 5, "Protection", "24 VDC branch protection: fuse terminals or electronic circuit-breaker channels", "rail 1", 10, 70),
    Item("-K1", 1, "Safety", "Safety relay, dual-channel E-stop input, monitored manual reset, 3 NO safety + 1 NC aux", "rail 2", 22.5, 100),
    Item("-A7", 1, "Network", "Unmanaged Ethernet switch, 5 port, DIN rail", "rail 2", 30, 100),
    Item("-U1", 1, "Drive", "VFD, 1~ in / 3~ out, run relay output, 0-10 V speed input, enable input", "backplate", 100, 150),
    Item("-A1", 1, "Remote I/O", "Modbus TCP Ethernet bus coupler for I/O modules", "rail 3", 50, 100),
    Item("-A2", 1, "Remote I/O", "Digital input module, 16 ch, 24 VDC", "rail 3", 15, 100),
    Item("-A3", 1, "Remote I/O", "Digital output module, 8 ch, 24 VDC, 0.5 A", "rail 3", 15, 100),
    Item("-A4", 1, "Remote I/O", "Analog input module, 4 ch, 4-20 mA", "rail 3", 15, 100),
    Item("-A5", 1, "Remote I/O", "Analog output module, 2 ch, 0-10 V", "rail 3", 15, 100),
    Item("-A1E", 1, "Remote I/O", "Bus end module / end cover for the I/O station", "rail 3", 12, 100),
    Item("-X1", 7, "Terminals", "Feed-through and PE terminal blocks, 4 mm2 (AC supply and motor)", "rail 4", 6.2, 50),
    Item("-X2", 2, "Terminals", "Disconnect-link terminal (0 V) and PE terminal for the 0 V / PE bond", "rail 4", 6.2, 60),
    Item("-X3", 16, "Terminals", "3-level sensor terminal blocks (signal / +24 V / 0 V), 1.5 mm2", "rail 4", 5.2, 70),
    Item("-X4", 8, "Terminals", "2-level terminal blocks (output / 0 V), 1.5 mm2", "rail 4", 5.2, 60),
    Item("-X5", 4, "Terminals", "3-level terminal blocks for 4-20 mA loops, with shield clamp", "rail 4", 5.2, 70),
    Item("-X6", 6, "Terminals", "Feed-through terminal blocks for the safety circuit, marked", "rail 4", 5.2, 50),
    Item("-X7", 4, "Terminals", "2-level terminal blocks, emitter supply (+24 V / 0 V)", "rail 4", 5.2, 60),
    Item("-", 6, "Terminals", "End plates, end clamps and marker strips for the strips above", "rail 4", 0, 0),
    Item("-", 4, "Mounting", "DIN rail 35 x 7.5 mm, cut to length", "backplate"),
    Item("-", 1, "Mounting", "Slotted wire duct with covers (horizontal and vertical runs)", "backplate"),
    Item("-", 1, "Mounting", "PE bar and backplate / door bonding straps", "backplate"),
    Item("-", 2, "Mounting", "Cable glands and EMC shield clamps for -W2, -W30, -W31", "enclosure"),
    Item("-A10", 1, "Operator station", "Operator station enclosure at the conveyor", "field"),
    Item("-S0", 1, "Operator station", "Emergency stop, mushroom head, 2 NC positive-opening, latching", "field"),
    Item("-S1", 1, "Operator station", "Push button green, 1 NO (start)", "field"),
    Item("-S2", 1, "Operator station", "Push button red, 1 NC (stop)", "field"),
    Item("-S3", 1, "Operator station", "Push button blue, 1 NO (PLC reset)", "field"),
    Item("-S4", 1, "Operator station", "Push button blue, illuminated, 1 NO (safety relay reset)", "field"),
    Item("-B1", 1, "Sensor", "Guard door interlock switch, NC contact closed when the guard is closed", "field"),
    Item("-B2", 1, "Sensor", "Pressure switch, adjustable, NO contact closed above setpoint", "field"),
    Item("-B10..-B13", 4, "Sensor", "Through-beam photoelectric sensor pair, M18 barrel, PNP NO, 24 VDC (emitter + receiver)", "field"),
    Item("-B14", 1, "Sensor", "Diffuse photoelectric sensor, M18, PNP, chute confirm", "field"),
    Item("-B20, -B21", 2, "Sensor", "Cylinder reed / magnetic switch, PNP, M8", "field"),
    Item("-Y1", 1, "Pneumatics", "Solenoid valve 24 VDC, single solenoid, spring return (pusher)", "field"),
    Item("-Y2", 1, "Actuator", "Feeder release solenoid 24 VDC", "field"),
    Item("-P1", 1, "Signalling", "Stack light, 3 segments (green / amber / red), 24 VDC", "field"),
    Item("-P2", 1, "Signalling", "Horn / buzzer, 24 VDC", "field"),
    Item("-A20", 1, "Weighing", "Single-point load cell with weight transmitter, 4-20 mA output", "field"),
    Item("-B31", 1, "Sensor", "Belt speed sensor with 4-20 mA transmitter", "field"),
    Item("-M1", 1, "Motor", "Conveyor gear motor, 3~, size per conveyor calculation", "field"),
    Item("-BRK", 8, "Mounting", "Photo-eye bracket P9-MECH-001 (3D-print design, PETG), 4 eyes x emitter + receiver", "field"),
]


# Supply potentials and their fuses (sheet 3)
SUPPLIES = [
    ("24V1", "-F10", "Remote I/O coupler and module logic (-A1..-A5), Ethernet switch -A7"),
    ("24V2", "-F11", "Digital inputs: field contacts and sensors (-X3, -X7)"),
    ("24V3", "-F12", "Digital outputs: -A3 output supply"),
    ("24V4", "-F13", "Analog loops: transmitter supply (-X5)"),
    ("24V5", "-F14", "Safety relay -K1, contactor coil -KM1, overload chain"),
]


def by_var() -> dict[str, IOPoint]:
    return {p.plc_var: p for p in IO}
