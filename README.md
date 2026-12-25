# plc-hmi-plant-sim

A checkweigher / reject conveyor cell controlled by an **IEC 61131-3 Structured Text**
program on the **OpenPLC v3** soft-PLC runtime. The PLC talks **Modbus TCP** to a
**simulated plant**, a Python remote-I/O node that models the belt, photo-eyes, load cell,
pusher and drive, and can inject faults. A web **HMI** shows live tags and alarms, and a
**pytest** suite drives the whole stack in Docker. It checks the sequence, every
interlock, the E-stop, the injected faults and recovery, and measures the scan cycle
and I/O latency.

> The plant is simulated and the PLC is a soft PLC in a container. The E-stop logic
> here is a monitoring and sequencing function, not a safety function, see
> [Limits](#limits).

![HMI demo: start, sorting, E-stop, acknowledge, reset, restart](docs/img/hmi_demo.gif)

## What the cell does

Items arrive from a feeder one at a time and cross four photo-eyes on a 1.6 m belt:
infeed, scale, pusher and exit. The PLC weighs each item while it is on the weigh
platform and classifies it against an accept window (450–550 g by default). A
pneumatic pusher removes rejects into a chute, whose sensor confirms the reject.
Accepted items run off the end of the belt. A speed PI loop holds the belt speed
against load-dependent drive droop.

PLC program (`plc/st/`, about 1200 lines of ST, split into function blocks):

| Feature | Where |
|---|---|
| Start / stop / cycle stop, start-up warning horn | `PRG_SortCell` sequence, steps 0, 5, 30 |
| E-stop latched until released **and** reset, no automatic restart | `almEStop` (`FB_Alarm`), step 100 |
| Interlocks / permissives: guard door, air, drive healthy, remote I/O healthy, stop PB, auto mode | section 4 of `PRG_SortCell` |
| Sequence as a `CASE` state machine with a step timer | 13 steps, [docs/sequence.md](docs/sequence.md) |
| `TON` / `TOF` / `TP` / `R_TRIG` / `F_TRIG` / `CTU` | jam timers, dead-man jog (`TOF`), feeder pulse (`TP`), counters |
| 14 alarms with on-delay, latching, acknowledge, return-to-normal | `FB_Alarm`, ISA-18.2 style states |
| Manual / auto mode, hold-to-run jog, manual pusher, feed one; Stop blocks all manual motion | section 6 |
| 4–20 mA scaling with NAMUR NE43 wire-break / over-range detection | `FB_ScaleAI` |
| PID (PI used) with tracking, anti-windup and derivative filter | `FB_PID`, belt speed loop |
| Drive and diverter device FBs with feedback and stroke monitoring | `FB_Drive`, `FB_Diverter` |
| Remote I/O heartbeat watchdog | `tonIoWd`, alarm `IO_COMM` |

## Architecture

```mermaid
flowchart LR
    subgraph plc["plc container: OpenPLC v3 runtime (headless)"]
        st["PRG_SortCell<br/>ST compiled by matiec<br/>10 ms task"]
        mbm["Modbus TCP master<br/>polls every 10 ms"]
        mbs["Modbus TCP slave :502<br/>%MW HMI tags, %IX/%QX image"]
        st --- mbm
        st --- mbs
    end
    subgraph plant["plant container: Python simulator"]
        io["remote I/O node<br/>Modbus TCP server :502"]
        phys["physics, 5 ms step<br/>belt, eyes, load cell,<br/>drive, pusher, faults"]
        api["control API :8000<br/>panel, faults, items"]
        io --- phys --- api
    end
    hmi["hmi container<br/>FastAPI + JS page :8080"]
    tests["tests / bench<br/>pytest, measurements"]
    mbm -- "DI, IR read / coils, HR write" --> io
    hmi -- "%MW read / command word" --> mbs
    hmi -- "sim panel (marked SIMULATION ONLY)" --> api
    tests --> mbs
    tests --> api
    tests --> hmi
```

The plant takes the role of a remote I/O adapter, like an Ethernet coupler with I/O
cards. OpenPLC polls it as a Modbus slave device and maps its tables into the PLC image
from `%IX100.0` / `%QX100.0` / `%IW100` / `%QW100`. The HMI never touches field
I/O. It writes a command word (`%MW0`, one-shot bits cleared by the PLC each scan) and a
separate stop word (`%MW6`), and reads status words, as an HMI on a real line would.

The plant also models the hardwired safety circuit. When the E-stop chain opens, the
safety relay removes power from the drive and the pusher valve, whatever the PLC
commands. The PLC only sees the relay's status contact (`I_EStopOk`).

## I/O map

The full map with all HMI tags is in [docs/io_map.md](docs/io_map.md). It is generated
from `cell/iomap.py`, and a unit test checks it against the `AT` declarations in the ST
source.

| PLC address | ST variable | Remote I/O | Plant signal |
|---|---|---|---|
| `%IX100.0` | `I_PbStart` | DI 0 | Start push button (NO) |
| `%IX100.1` | `I_PbStop` | DI 1 | Stop push button (NC, TRUE = released) |
| `%IX100.2` | `I_EStopOk` | DI 2 | Safety relay status (TRUE = E-stop chain healthy) |
| `%IX100.3` | `I_PbReset` | DI 3 | Reset push button (NO) |
| `%IX100.4` | `I_GuardClosed` | DI 4 | Guard door interlock switch |
| `%IX100.5` | `I_AirOk` | DI 5 | Air pressure switch |
| `%IX100.6` | `I_PeInfeed` | DI 6 | Photo-eye at infeed (TRUE = blocked) |
| `%IX100.7` | `I_PeScan` | DI 7 | Photo-eye at weigh platform |
| `%IX101.0` | `I_PeDivert` | DI 8 | Photo-eye at pusher |
| `%IX101.1` | `I_PeExit` | DI 9 | Photo-eye at belt end |
| `%IX101.2` | `I_PeReject` | DI 10 | Reject chute confirm sensor |
| `%IX101.3` | `I_M1RunFb` | DI 11 | Conveyor drive running feedback |
| `%IX101.4` | `I_M1OlOk` | DI 12 | Motor overload relay (NC, TRUE = healthy) |
| `%IX101.5` | `I_DivExtended` | DI 13 | Pusher extended reed switch |
| `%IX101.6` | `I_DivRetracted` | DI 14 | Pusher retracted reed switch |
| `%QX100.0` | `Q_M1Run` | coil 0 | Conveyor drive run command |
| `%QX100.1` | `Q_DivExtend` | coil 1 | Pusher solenoid valve |
| `%QX100.2` | `Q_FeederRel` | coil 2 | Feeder release (one item per rising edge) |
| `%QX100.3`–`.5` | `Q_LampGreen/Amber/Red` | coils 3–5 | Stack light |
| `%QX100.6` | `Q_Horn` | coil 6 | Horn |
| `%IW100` | `I_WeightRaw` | IR 0 | Load cell 4–20 mA, in µA (0..2000 g) |
| `%IW101` | `I_SpeedRaw` | IR 1 | Belt tachometer 4–20 mA, in µA (0..1000 mm/s) |
| `%IW102` | `I_LoopIn` | IR 2 | Latency test word (the PLC echoes it) |
| `%IW103` | `I_IoHeartbeat` | IR 3 | Remote I/O heartbeat counter |
| `%QW100` | `Q_M1SpeedRef` | HR 0 | Drive speed reference 0–10 V, in mV |
| `%QW101` | `Q_LoopOut` | HR 1 | Latency test word echo |

Normally closed contacts are used for stop, overload and the E-stop status, so a broken
wire reads as the safe state.

## Sequence

```mermaid
stateDiagram-v2
    [*] --> STOPPED
    STOPPED --> PRESTART: start AND permissives
    PRESTART --> STARTING: horn 1 s
    STARTING --> PURGE: drive run feedback
    PURGE --> FEED_READY: 4 s and 1.1 m belt travel, pusher home
    FEED_READY --> FEED_RELEASE: all photo-eyes clear
    FEED_READY --> STOPPED: cycle stop, 1 s run-out
    FEED_RELEASE --> TO_SCAN: PE_INFEED rising
    FEED_RELEASE --> FEED_READY: no item in 3 s (warning)
    TO_SCAN --> WEIGH: PE_SCAN rising
    WEIGH --> TO_DIVERT: PE_SCAN falling, classified
    TO_DIVERT --> DIVERT_EXTEND: reject
    TO_DIVERT --> TO_EXIT: accept
    DIVERT_EXTEND --> DIVERT_RETRACT: pusher extended
    DIVERT_RETRACT --> FEED_READY: retracted AND chute confirmed
    TO_EXIT --> FEED_READY: PE_EXIT falling
    FEED_READY --> FAULTED: trip (from any step)
    FAULTED --> STOPPED: causes cleared AND reset
```

The step table, the stop types (E-stop, stop, cycle stop), the modes and the alarm state
model are in [docs/sequence.md](docs/sequence.md). A few rules matter for safety and
product quality:

- **Fail-safe classification.** An item is accepted only when it was positively weighed
  inside the window. A load-cell fault, no valid samples or a lost item track all mean
  reject.
- **Stop discards tracking.** After any stop or trip, items left on the belt are not
  trusted. The next start runs a purge that sends everything reaching the pusher to
  reject. The purge lasts at least 4 s **and** 1.1 m of belt travel (integrated from
  the tachometer), so it also clears the belt at the lowest speed setpoint.
- **No automatic restart.** Clearing a fault and pressing reset returns the cell to
  STOPPED. The sequence needs a new start command and the 1 s warning horn.
- **Stop applies in manual mode too.** An open stop input (button pressed or wire broken)
  or an HMI stop ends jog and feeding and sends the pusher home. Jog works again only
  after the jog button has been released. The same holds after a trip and its reset,
  and when manual mode is selected with the jog button held.

## Run it

Requirements: Docker with Compose v2. The first build compiles OpenPLC from source and
takes a few minutes.

```bash
docker compose up -d --build --wait plant plc hmi
# HMI:              http://localhost:8080
# plant API (sim):  http://localhost:8001/docs
# PLC Modbus slave: localhost:5020 (%MWn = holding register 1024+n)
docker compose down
```

Tests and measurements run in containers on the same compose network:

```bash
docker compose run --rm tests    # unit + system tests, writes results/junit.xml
docker compose run --rm bench    # measurements, writes results/BENCHMARK.md, *.json, *.csv, *.png
```

Without Docker for the Python side, the unit tests need only the requirements:

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
python -m pytest tests/unit
# with the stack up, the system tests reach it through the published ports:
python -m pytest tests/system
```

CI (`.github/workflows/ci.yml`) runs the unit tests, then builds both images on
`ubuntu-latest`. It starts the stack, runs the full suite and a shorter benchmark inside
Docker, and uploads `results/` as an artifact.

## Tests

The last full run inside Docker was 93 passed, 0 failed, 2 skipped (36 unit, 57 system):
[results/pytest_docker.txt](results/pytest_docker.txt) and
[results/junit.xml](results/junit.xml). The 2 test files in `tests/cad/` are skipped in that
run, because the Docker test image has no CadQuery or ezdxf. They run separately with
`python -m pytest tests/cad`, and in the `cad` job in CI.

| File | Tests | What it checks |
|---|---|---|
| `tests/unit/test_model.py` | 26 | plant physics: drive dynamics and droop, photo-eye delays and geometry, load cell and tacho scaling, feeder, pusher and chute, safety relay power cut, each fault mode, output watchdog |
| `tests/unit/test_iomap.py` | 9 | Python I/O and tag maps against the ST `AT` declarations, trip mask and alarm bits |
| `tests/unit/test_docs.py` | 1 | `docs/io_map.md` is up to date with the code |
| `tests/system/test_sequence.py` | 7 | sorting by weight with the full step chain, prestart warning, cycle stop, immediate stop plus purge of unverified items, purge at the minimum speed, speed loop under load, counters |
| `tests/system/test_interlocks.py` | 11 | start refused with guard open, no air, stop PB held, manual mode; mode change refused while running; guard opened while running; dead-man jog; manual feed (infeed eye checked again after a cancelled pulse) and pusher interlocks (no new stroke after a short air loss) |
| `tests/system/test_manual_stop.py` | 13 | Stop, trips and mode changes with the manual functions: stop PB, broken stop wire and HMI stop end the jog, a held jog button does not restart the belt; manual feed refused and a started feeder pulse cancelled; pusher goes home and does not extend; after an E-stop or guard trip the reset moves nothing: a held jog button must be released first, pusher and feeder need a new command; selecting manual mode with the jog button held does not start the belt; in auto mode a broken stop wire stops the sequence without a trip |
| `tests/system/test_commands.py` | 3 | a stop is not lost when a second client writes a command in the same scan, stop wins over start, the stop bit in `%MW0` still works |
| `tests/system/test_estop.py` | 4 | E-stop while running (outputs off, hardwired power cut), reset needs release **and** reset with no restart, ack silences the horn but keeps the alarm, field push buttons |
| `tests/system/test_faults.py` | 15 | jams (between eyes, on an eye), scan eye stuck off, exit eye stuck on (two cases), motor overload, missing drive feedback, load-cell dropout (fail-safe reject), tachometer dropout (loop opens to feed-forward; a start with a bad tach still purges and runs), air loss, remote I/O freeze, pusher end switch, reject not confirmed, feeder empty; each checks the alarm, the safe state and recovery after reset |
| `tests/system/test_hmi.py` | 4 | HMI API: live tags, commands, per-alarm acknowledge, setpoint validation |

## Results

All values below come from [results/BENCHMARK.md](results/BENCHMARK.md) and
[results/benchmark.json](results/benchmark.json), produced by `bench/measure.py`. They
were measured on a desktop PC under WSL2 with Docker. This is a soft PLC on a
general-purpose OS, so these are not hard real-time numbers.

| Metric | Measured |
|---|---|
| PLC task interval (configured) | 10 ms |
| Mean scan period (scan counter over 60 s) | 10.0013 ms |
| Scan execution time, sampled p50 / p99 | 54 / 422 µs |
| Scan execution time, max over all scans in the window | 8598 µs |
| Task wake-up latency, sampled p50 / p99 | 32 / 2940 µs |
| Task wake-up latency, max over all scans in the window | 20625 µs |
| Remote I/O round trip, plant input -> PLC -> plant output (n=500), p50 / p95 / p99 / max | 20.405 / 29.145 / 35.159 / 55.548 ms |
| PE_DIVERT input -> pusher valve output (n=8), p50 / max | 28.133 / 50.178 ms |
| E-stop status input -> drive run output off, while jogging in manual mode (n=20), p50 / max | 17.2 / 24.262 ms |
| HMI command write -> consumed by the PLC (n=200), p50 / p99 | 4.903 / 5.957 ms |
| Speed step 400 -> 700 mm/s: rise time 10–90 % | 0.876 s |
| Speed step: overshoot / settling time (2 % band) | 2.67 % / 1.321 s (see note) |
| Speed step: steady-state error | 0.63 mm/s |
| Throughput at 500 mm/s with single-item tracking | 20 items/min |

This run was made while other heavy jobs (compilers, test suites) were running on the
same machine, so the tails are wide. `results/` holds this run only. Two earlier runs are
in the git history of that folder (`git show 33d7a55:results/BENCHMARK.md`, and the same
for `a6fd5f1`). Over the three, the scan-execution p50 was 43–54 µs, the I/O round-trip
p50 18.4–20.4 ms and the E-stop reaction p50 15.9–17.2 ms, while the max wake-up latency
ranged from 1.4 to 20.6 ms. The medians stay close between runs; the tails do not.

The E-stop reaction was measured in manual mode with the belt jogging, not during
automatic sorting. In both modes the E-stop input is part of the drive's run permissive.

The three runs were made before Stop was added to the manual functions and got its own
command word. That change adds a few Boolean operations to each scan; the timings were
not measured again after it.

The speed step runs with product on the belt: the 2.67 % "overshoot" in this run is an
item leaving the belt 3.7 s after the step (less load, less droop), not the step
response itself, which reaches 700 mm/s without exceeding it before that; the two
earlier runs measured 0 %.

The I/O round trip is dominated by the 10 ms Modbus polling of the remote I/O node. An
input change waits up to one poll to be read, then up to one scan, then up to one poll
to be written back. The median scan execution takes about 0.5 % of the 10 ms task interval.

| | |
|---|---|
| ![scan cycle](results/scan_cycle.png) | ![speed step](results/speed_step.png) |
| ![I/O round trip](results/io_round_trip_hist.png) | ![E-stop on the HMI](docs/img/hmi_estop.png) |

## Design decisions and trade-offs

- **OpenPLC core run headless.** The runtime's web UI is not needed. The container
  builds OpenPLC v3 from source at a pinned commit, compiles the ST with OpenPLC's own
  pipeline (matiec `iec2c` to C, then g++), and starts the `openplc` binary directly. A
  small entrypoint writes the Modbus master config and enables the Modbus slave. The
  runtime image keeps only the binary and six shared libraries.
- **The plant is a Modbus server and the PLC is the master.** That is how a PLC talks to
  a remote I/O coupler, and it keeps the PLC in charge of the I/O update rate. The
  plant's own watchdog drops its outputs when the PLC stops polling, and the PLC watches
  a heartbeat word from the plant, so a dead link is detected on both sides.
- **HMI through a command word, not by writing PLC variables directly.** One-shot bits
  in `%MW0` are read and cleared by the PLC in the same scan. The runtime holds its
  buffer lock for the whole scan, so a write cannot fall between the read and the clear.
  The PLC decides what to accept: commands are ignored when their permissives are not met.
- **Stop has its own word.** `%MW0` is written as a whole, so when two clients write it
  within one 10 ms scan the last write counts and the other command is lost. The HMI
  sends Stop to `%MW6`, where nothing else is written, so a stop sent there is not
  overwritten. Bit 1 of `%MW0` still works as a stop, but another client can overwrite it
  like any other command in that word; only `%MW6` gives the guarantee. An overwritten
  command has to be given again. Stop also wins over a start in the same scan.
- **Single-item tracking.** One item on the belt between the feeder and the exit at a
  time. It is simple to verify, and every photo-eye transition is checked against the
  expected position, so a stuck sensor is detected and not just tolerated. The cost is
  throughput (20 items/min measured); a FIFO shift register is the next step.
- **Alarms as an FB with ISA-18.2-like states.** The states are active/unacked,
  active/acked, and return-to-normal/unacked. Trips (stop the line) and warnings (keep
  running, for example a load-cell fault that makes every item a reject) are separated
  by a mask, and latching trips need the cause gone **and** a reset.
- **PI with feed-forward for belt speed.** Feed-forward gives most of the reference.
  The PI trims the load-dependent droop modelled in the drive, with tracking for a
  bumpless start and conditional-integration anti-windup. When the tacho signal is bad,
  the loop opens to feed-forward only instead of tripping the line.
- **Fault injection lives in the plant, not in the PLC.** The tests break the field
  (a stuck sensor, a jam, an overload, a signal dropout, air loss, an I/O freeze) and
  check only what the PLC does about it, through the same interfaces an operator would
  use.

## Limits

- **The plant is simulated.** The physics are simple models (first-order drive with
  droop, ideal belt, photo-eyes with a fixed delay, first-order load cell with noise).
  No real conveyor, sensors or drive were used.
- **Soft PLC, not a hardware PLC.** OpenPLC runs as a Linux process in Docker on a
  desktop OS. The scan is periodic and fast here, but with no hard real-time guarantee:
  the max values in the table are worst cases seen over one window, not bounds.
- **Not safety-rated.** The E-stop logic in this program only monitors and sequences.
  On a real machine the E-stop and the guard door must be hardwired through a safety
  relay or safety PLC (category / PL according to the risk assessment, for example
  ISO 13849). That circuit removes power by itself, and the standard PLC only reads its
  status. The simulator models that split, but the simulation itself is not safety
  evidence.
- **Modbus TCP has no security.** That is acceptable on an isolated cell network, but
  not on anything routed.
- **The E-stop reset here is the PLC's alarm reset.** It can come from the field reset
  button or the HMI. On a real machine the safety relay has its own manual reset at the
  machine, and the PLC reset only re-arms the sequence after it.
- **Timing comes from WSL2 and Docker on a shared desktop.** Medians stay close from run to
  run, but the tails (p99, max) depend on what else the host is doing: with other heavy
  jobs running the max wake-up latency was 20.6 ms, against 1.4 and 1.5 ms in the two
  earlier runs. CI on GitHub runners checks behaviour, not these numbers.
- Single-item tracking limits throughput, see above.

## Next steps

- Port the FBs to CODESYS or TwinCAT and compare scan jitter on a real-time target.
- Add an OPC UA server in front of the PLC tags for the HMI and historian.
- Run on a real PLC with a small physical rig (a belt, two photo-eyes, a solenoid).
- Item FIFO (shift register) tracking for several items on the belt.
- Alarm shelving and an alarm-flood test.

## CAD / panel design

> **Design files only.** Nothing in `cad/` was fabricated or printed, and no panel exists:
> no part was made, wired, powered or load tested. The panel set is concept-level, the
> E-stop circuit is **not safety-rated**, and nothing here was reviewed by a licensed
> engineer or designed or checked to NFPA 79 / UL 508A. It is not certified to either.
> Footprints, enclosure size, loads and material values are stated assumptions.

Everything is generated by scripts and can be regenerated with `python -m cad.build`
(after `pip install -r requirements-cad.txt`). CadQuery models the parts. The drawings are
DXF files written with ezdxf (they open in AutoCAD, DraftSight, LibreCAD or QCAD) and
rendered to PDF/SVG with matplotlib. I tried QElectroTech 0.100 (AppImage) for the
schematics, but its command line has no export option, so it cannot regenerate drawings
headless in CI. The schematic sheets are drawn by `cad/panel/sheets.py` instead.

### Sensor mounts (`cad/mech/`)

| File | What it is |
|---|---|
| [pe_bracket.step](cad/mech/out/pe_bracket.step) / [.stl](cad/mech/out/pe_bracket.stl) | M18 photo-eye bracket for the four conveyor eyes (emitter and receiver): slotted M4 base for ±5 mm trim along the belt, two edge gussets, teardrop roofs so it prints on its side without supports |
| [lc_jig.step](cad/mech/out/lc_jig.step) / [.stl](cad/mech/out/lc_jig.stl) | Pilot-drill / marking jig for the load cell's fixed-end holes (hole pitch is a placeholder parameter) |
| [pe_bracket_drawing.svg](cad/mech/out/pe_bracket_drawing.svg), [lc_jig_drawing.svg](cad/mech/out/lc_jig_drawing.svg), [mech_drawings.pdf](cad/mech/out/mech_drawings.pdf) | Third-angle A3 drawings with a title block, toleranced key features (Ø18.5 +0.3/0 sensor bore, 4.5 +0.2/0 M4 slots, 42 ±0.2 sensor axis), fit notes, PETG print settings and orientation, and an isometric view with hidden lines removed |
| [design_check.md](cad/mech/out/design_check.md) / [.json](cad/mech/out/design_check.json) | Design check from `cad/mech/check.py` |

STEP files are in the as-mounted frame; the STL files are already in print orientation.

![photo-eye bracket drawing](cad/mech/out/pe_bracket_drawing.svg)

Design check of the bracket ([design_check.md](cad/mech/out/design_check.md); 18 of 18
checks pass). This is a hand calculation with a variable-section cantilever integrated
numerically, not FEA. Every load and material value is an assumption listed in
`cad/mech/params.py`, for example E = 1400 MPa after a print knock-down and a 0.1 kg
sensor.

| Quantity | Value |
|---|---|
| Thinnest wall / ligament | 4.0 mm (gussets), limit 2.0 mm |
| Max overhang in print orientation (from the STL) | 45.02° (0 mm² over the 45° limit) |
| Solid volume / solid mass (upper bound, PETG 1.27 g/cm³) | 22509.8 mm³ / 28.6 g |
| Static sensor weight: tilt and beam offset at 500 mm | 0.0999° / 0.872 mm (limit 1 mm) |
| 10 N push on the sensor: deflection | 0.1019 mm |
| 10 N push: peak stress with Kt = 2 / safety factor on 25 MPa allowable | 3.698 MPa / 6.76 |
| Tightest clearance: M4 washer to the 45° gusset support at full slot travel | 1.953 mm |

The check changed the design twice. Rev A had no gussets and failed the alignment
criterion: 0.1841° tilt, 1.607 mm at the beam span. The first gussets then failed the
overhang check, because the upper gusset is a flat ceiling when the part prints on its
side. A 45° support under that gusset fixed it.

### Control panel (`cad/panel/`)

[panel_drawings.pdf](cad/panel/out/panel_drawings.pdf) has 14 A3 sheets (one DXF per sheet
in [cad/panel/out/sheets/](cad/panel/out/sheets/)):

| Sheet | Content |
|---|---|
| 1 | Cover, sheet index, conventions (IEC 81346 device tags, wire numbering, NFPA 79-style colours, sheet.column cross-references) |
| 2, 3 | AC power distribution (disconnect, branch protection, contactor, VFD, overload, motor) and 24 VDC distribution (5 protected branches, 0 V–PE bond through a link terminal) |
| 4 | E-stop safety relay circuit, **concept, not safety-rated**: dual-channel E-stop, monitored manual reset with contactor EDM, safety outputs to the drive contactor, the pusher valve and the PLC status input |
| 5 | Remote I/O station: Modbus TCP coupler, card order, network, the node's process-data words |
| 6–9 | One wiring sheet per I/O card (DI16, DO8, AI4, AO2), with the tag names and addresses of `cell/iomap.py` |
| 10–12 | Terminal plan, wire list, cable list |
| 13 | Backplate layout (DIN rails, wire duct, assumed footprints) |
| 14 | BOM: generic part categories, no manufacturer part numbers |

The same lists are in CSV: [terminal_plan.csv](cad/panel/out/terminal_plan.csv) (76 rows),
[wire_list.csv](cad/panel/out/wire_list.csv) (112 rows),
[cable_list.csv](cad/panel/out/cable_list.csv), [bom.csv](cad/panel/out/bom.csv) and
[io_assignment.csv](cad/panel/out/io_assignment.csv).

`cad/panel/check.py` is the consistency checker. It compares `cell/iomap.py` with the panel
I/O assignment, the I/O texts in the generated DXF sheets, the terminal plan and the wire
list, and it fails on any mismatch. The rules: every tag appears on exactly one wiring
sheet (its card's sheet), with the right address. Every field signal sits on exactly one
terminal. Signals wired inside the panel and the node's process-data words sit on none.
No tag appears that is not in the map. Result
([panel_check.json](cad/panel/out/panel_check.json)): pass. All 28 signals are on the
drawings exactly once: 20 on field terminals, 5 wired inside the panel, and 3 node words
with no wiring. Rail fill is 77.4 % at most, against an 80 % target. `tests/cad/` has 22
tests: the checker passes on the committed set and fails on each kind of injected
mismatch, and the design check is recomputed against its committed results.

CI has a `cad` job on `ubuntu-24.04` that regenerates all of it headless and runs the
checker and `tests/cad`.

## Repository layout

```
plc/st/            ST source: utilities, FB_Alarm, FB_ScaleAI, FB_PID, device FBs, PRG_SortCell, task config
plc/Dockerfile     builds OpenPLC v3 from source, compiles the ST program, slim runtime image
cell/plant/        plant model (physics + faults) and the Modbus TCP remote I/O server + control API
cell/hmi/          FastAPI HMI backend and static page
cell/              I/O map, HMI tag map, Modbus client used by the HMI, tests and bench
tests/unit/        plant model, I/O map vs ST, docs
tests/system/      full-stack tests against the running containers
bench/             measurement script
results/           measured results (only numbers from here are quoted above)
docs/              I/O map, sequence and alarm model, HMI screenshots
cad/mech/          CadQuery sensor mounts, design check, drawings (outputs in cad/mech/out)
cad/panel/         control panel design table, drawing set generator, consistency checker (outputs in cad/panel/out)
tests/cad/         panel checker and design check tests
```

## License

The code in this repository (ST program, Python, tests, docs) is MIT, see
[LICENSE](LICENSE).

Third-party software, not included in this repository: `plc/Dockerfile` downloads
[OpenPLC Runtime v3](https://github.com/thiagoralves/OpenPLC_v3) by Thiago Alves
(GPL-3.0) at a pinned commit when the image is built, and builds it from source together
with the [matiec](https://github.com/thiagoralves/OpenPLC_v3/tree/master/utils/matiec_src)
IEC 61131-3 compiler (GPL-3.0) and its dependencies (libmodbus, OpenDNP3, snap7) through
OpenPLC's own installer. The resulting `plc` Docker image therefore contains GPL-3.0
software. If you redistribute that image, the GPL-3.0 terms apply to it.
