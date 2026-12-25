# plc-hmi-plant-sim

A checkweigher / reject conveyor cell controlled by an **IEC 61131-3 Structured Text**
program and a **Ladder Diagram** program (reject take-away, see
[Ladder logic + HMI](#ladder-logic--hmi)) on the **OpenPLC v3** soft-PLC runtime. The PLC talks **Modbus TCP** to a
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

PLC programs: `PRG_SortCell` (`plc/st/`, about 1300 lines of ST, split into function
blocks) and `PRG_Takeaway` (`plc/ld/plc.xml`, 13 ladder rungs) in the same 10 ms task:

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
| Reject take-away M2 and reject bin in **ladder logic**: permissive chain, seal-in, TOF run-on, TON feedback monitor, set/reset fault latch, CTU bin counter, flasher | `PRG_Takeaway` (LD), [Ladder logic + HMI](#ladder-logic--hmi) |
| Downstream-first start-up / upstream-first shut-down between the ST sequence and the ladder program | step 5, globals in `99_config.st` |

## Architecture

```mermaid
flowchart LR
    subgraph plc["plc container: OpenPLC v3 runtime (headless)"]
        st["PRG_SortCell (ST)<br/>+ PRG_Takeaway (LD, via xml2st)<br/>compiled by matiec, 10 ms task"]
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
| `%IX101.7` | `I_M2RunFb` | DI 15 | Reject take-away M2 run feedback (contactor aux.) |
| `%IX102.0` | `I_M2OlOk` | DI 16 | M2 overload relay (NC, TRUE = healthy) |
| `%IX102.1` | `I_BinInPlace` | DI 17 | Reject bin in place |
| `%QX100.0` | `Q_M1Run` | coil 0 | Conveyor drive run command |
| `%QX100.1` | `Q_DivExtend` | coil 1 | Pusher solenoid valve |
| `%QX100.2` | `Q_FeederRel` | coil 2 | Feeder release (one item per rising edge) |
| `%QX100.3`–`.5` | `Q_LampGreen/Amber/Red` | coils 3–5 | Stack light |
| `%QX100.6` | `Q_Horn` | coil 6 | Horn |
| `%QX100.7` | `Q_M2Run` | coil 7 | Reject take-away M2 contactor |
| `%QX101.0` | `Q_BinLamp` | coil 8 | Beacon at the reject bin |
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
    PRESTART --> STARTING: horn 1 s AND take-away M2 running
    STARTING --> PURGE: drive run feedback
    PURGE --> FEED_READY: 4 s and 1.1 m belt travel, pusher home
    FEED_READY --> FEED_RELEASE: all photo-eyes clear
    FEED_READY --> STOPPED: cycle stop (HMI or bin full), 1 s run-out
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
`ubuntu-24.04` (the PLC image build converts and compiles the ladder program too, and
the log shows the converted ST). It starts the stack, runs the full suite and a shorter
benchmark inside Docker, and uploads `results/` as an artifact.

## Tests

The last full run inside Docker was 118 passed, 0 failed (44 unit, 74 system):
[results/pytest_docker.txt](results/pytest_docker.txt) and
[results/junit.xml](results/junit.xml).

| File | Tests | What it checks |
|---|---|---|
| `tests/unit/test_model.py` | 30 | plant physics: drive dynamics and droop, photo-eye delays and geometry, load cell and tacho scaling, feeder, pusher and chute, safety relay power cut, each fault mode, output watchdog, take-away M2 and reject bin |
| `tests/unit/test_iomap.py` | 9 | Python I/O and tag maps against the `AT` declarations in the ST files and the ladder XML (no address declared twice), trip mask and alarm bits |
| `tests/unit/test_ladder_source.py` | 4 | ladder XML is what the rung list generates; LD body with rails, contacts, coils, set/reset coils, edge contact, TON/TOF/CTU; every wire resolves; externals equal the configuration globals |
| `tests/unit/test_docs.py` | 1 | `docs/io_map.md` is up to date with the code |
| `tests/system/test_sequence.py` | 7 | sorting by weight with the full step chain, prestart warning, cycle stop, immediate stop plus purge of unverified items, purge at the minimum speed, speed loop under load, counters |
| `tests/system/test_interlocks.py` | 11 | start refused with guard open, no air, stop PB held, manual mode; mode change refused while running; guard opened while running; dead-man jog; manual feed (infeed eye checked again after a cancelled pulse) and pusher interlocks (no new stroke after a short air loss) |
| `tests/system/test_manual_stop.py` | 13 | Stop, trips and mode changes with the manual functions: stop PB, broken stop wire and HMI stop end the jog, a held jog button does not restart the belt; manual feed refused and a started feeder pulse cancelled; pusher goes home and does not extend; after an E-stop or guard trip the reset moves nothing: a held jog button must be released first, pusher and feeder need a new command; selecting manual mode with the jog button held does not start the belt; in auto mode a broken stop wire stops the sequence without a trip |
| `tests/system/test_commands.py` | 3 | a stop is not lost when a second client writes a command in the same scan, stop wins over start, the stop bit in `%MW0` still works |
| `tests/system/test_estop.py` | 4 | E-stop while running (outputs off, hardwired power cut), reset needs release **and** reset with no restart, ack silences the horn but keeps the alarm, field push buttons |
| `tests/system/test_faults.py` | 15 | jams (between eyes, on an eye), scan eye stuck off, exit eye stuck on (two cases), motor overload, missing drive feedback, load-cell dropout (fail-safe reject), tachometer dropout (loop opens to feed-forward; a start with a bad tach still purges and runs), air loss, remote I/O freeze, pusher end switch, reject not confirmed, feeder empty; each checks the alarm, the safe state and recovery after reset |
| `tests/system/test_hmi.py` | 4 | HMI API: live tags, commands, per-alarm acknowledge, setpoint validation |
| `tests/system/test_ladder.py` | 17 | ladder program on the running PLC: start order M2 -> M2 feedback -> M1, TOF run-on, each take-away interlock blocks the start, E-stop drops M2, seal-in without automatic restart (also after a permissive dip shorter than the 200 ms take-away monitor), take-away permissive lost during the start-up horn trips, fault latch needs reset, CTU bin full -> cycle stop, beacon, HMI start feedback and trend |

## Results

All values below come from [results/BENCHMARK.md](results/BENCHMARK.md) and
[results/benchmark.json](results/benchmark.json), produced by `bench/measure.py`. They
were measured on a desktop PC under WSL2 with Docker. This is a soft PLC on a
general-purpose OS, so these are not hard real-time numbers.

| Metric | Measured |
|---|---|
| PLC task interval (configured) | 10 ms |
| Mean scan period (scan counter over 60 s) | 10.0013 ms |
| Scan execution time (ST + LD program), sampled p50 / p99 | 40 / 131 µs |
| Scan execution time, max over all scans in the window | 396 µs |
| Task wake-up latency, sampled p50 / p99 | 29 / 200 µs |
| Task wake-up latency, max over all scans in the window | 2982 µs |
| Remote I/O round trip, plant input -> PLC -> plant output (n=500), p50 / p95 / p99 / max | 18.011 / 22.767 / 23.946 / 31.751 ms |
| PE_DIVERT input -> pusher valve output (n=5), p50 / max | 24.845 / 33.159 ms |
| E-stop status input -> drive run output off, while jogging in manual mode (n=20), p50 / max | 17.839 / 23.532 ms |
| HMI command write -> consumed by the PLC (n=200), p50 / p99 | 4.927 / 5.135 ms |
| Speed step 400 -> 700 mm/s: rise time 10–90 % | 0.879 s |
| Speed step: overshoot / settling time (2 % band) | 0.0 % / 1.277 s |
| Speed step: steady-state error | -0.72 mm/s |
| Throughput at 500 mm/s with single-item tracking | 20 items/min |

This run was made on the current program (ST and ladder program, 18 discrete inputs
and 9 coils polled) on a quiet host. `results/` holds this run only. Three runs on the
program before the ladder program are in the git history of that folder
(`git show 33d7a55:results/BENCHMARK.md`, and the same for `a6fd5f1` and `7ccb121`).
Over those three, the scan-execution p50 was 43–54 µs, the I/O round-trip p50
18.4–20.4 ms and the E-stop reaction p50 15.9–17.2 ms, while the max wake-up latency
ranged from 1.4 to 20.6 ms. The medians stay close between runs; the tails do not, and
the shorter tails above mostly reflect the quieter host. A later run of `bench.measure` on
a busier host reached a max wake-up latency of 26.6 ms, the worst value seen; the output of
that run is not in `results/`.

The E-stop reaction was measured in manual mode with the belt jogging, not during
automatic sorting. In both modes the E-stop input is part of the drive's run permissive.

All these runs were made before Stop was added to the manual functions and got its own
command word. That change adds a few Boolean operations to each scan; the timings were
not measured again after it.

The speed step runs with product on the belt; an item leaving the belt during the step
can show up as a small overshoot (the three earlier runs measured 0 %, 0 % and 2.67 %).

The I/O round trip is dominated by the 10 ms Modbus polling of the remote I/O node. An
input change waits up to one poll to be read, then up to one scan, then up to one poll
to be written back. The median scan execution takes about 0.4 % of the 10 ms task interval.

| | |
|---|---|
| ![scan cycle](results/scan_cycle.png) | ![speed step](results/speed_step.png) |
| ![I/O round trip](results/io_round_trip_hist.png) | ![E-stop on the HMI](docs/img/hmi_estop.png) |

## Ladder logic + HMI

Rejects fall through the chute onto a short take-away conveyor **M2** that carries them
into a **reject bin**. M2 and the bin are controlled by `PRG_Takeaway`, an IEC 61131-3
**Ladder Diagram** program that runs in the same 10 ms OpenPLC task as the ST program,
after it.

Tools and versions:

| Step | Tool |
|---|---|
| Rungs | `plc/ld/takeaway.py` (rung list) + `tools/ladder.py` (grid layout); `tools/gen_ladder.py` writes **PLCopen XML** TC6 v2.01 with an `<LD>` body (`plc/ld/plc.xml`), the OpenPLC Editor's project format, with element positions and wire polylines |
| LD -> ST | **xml2st** (Autonomy-Logic, the OpenPLC Editor's PLCopen XML -> ST generator), commit `a880b86e`, run in the PLC image build |
| ST -> binary | **matiec** `iec2c` + g++ through OpenPLC's `compile_program.sh` |
| Runtime | **OpenPLC Runtime v3**, commit `b5d41356`, headless in Docker |
| Diagrams | `tools/render_ladder.py` draws the rungs from the XML (matplotlib) |
| HMI | the project's own web HMI (FastAPI + JavaScript) over Modbus TCP |

The rungs were written with the generator, not drawn in the OpenPLC Editor GUI, and the
XML was not opened in the editor. The converted ST is printed in the CI log
(`docker run --rm --entrypoint cat plc-hmi-plant-sim/plc:dev /opt/openplc/takeaway_ld.st`).

![ladder rungs 1-7](docs/img/ladder_rungs_1-7.png)
![ladder rungs 8-13](docs/img/ladder_rungs_8-13.png)

| Rung | Function |
|---|---|
| 1 | Permissive chain: E-stop chain, guard closed, M2 overload relay healthy, bin in place, no latched fault -> `G_TkPerm` |
| 2 | TOF 3 s run-on: M2 keeps running after the line stops, so the chute is carried empty |
| 3 | Start/stop seal-in: start on the rising edge of the line demand, hold, drop at the end of the run-on or on a broken permissive; no automatic restart |
| 4 | TON 1 s run-feedback monitor -> set coil `G_TkFault` (fail to start / lost feedback) |
| 5 | Overload relay tripped -> set coil `G_TkFault` |
| 6 | Reset -> reset coil `G_TkFault`, only with the overload relay healthy |
| 7 | CTU bin counter: chute sensor pulses, PV = capacity `%MW37`, CV -> `%MW36`, Q -> bin full; reset when the bin is put back (rising edge) or by HMI reset counters |
| 8 | Ready to the main sequence: permissive made and bin not full |
| 9 | Running proven: command and run feedback |
| 10–11 | Two-TON 1 Hz flasher |
| 12 | Bin beacon: steady = full, flashing = take-away fault |
| 13 | M2 contactor output |

Sequence and interlocks with the ST program (details in [docs/sequence.md](docs/sequence.md)):

- **Permissive chain**: "take-away ready" is start permissive bit 8. A start with a
  missing permissive is refused, and the HMI start command reports which ones.
- **Start-up downstream first**: PRESTART (horn 1 s) sets the line demand, the ladder
  starts M2, and the belt only starts once M2's run feedback is back.
- **Shut-down upstream first**: the belt stops, M2 runs on 3 s.
- **Safe state on fault**: an M2 fault, M2 lost while the belt runs (bin pulled), or
  the take-away permissive lost during the start-up horn, is the `TAKEAWAY` trip: FAULTED, all outputs off, reset after the cause is gone, then
  a new start. A full bin is the `BIN_FULL` warning and a cycle stop.
- The two programs share only the globals in `plc/st/99_config.st`. Inputs both read
  are located globals there, because matiec rejects two declarations of one address.

Ladder I/O: `%IX101.7` M2 run feedback, `%IX102.0` M2 overload OK, `%IX102.1` bin in
place, `%QX100.7` M2 contactor, `%QX101.0` bin beacon. It also reads the located
globals `%IX100.2` E-stop status, `%IX100.4` guard and `%IX101.2` chute sensor. HMI
words: `%MW35` take-away status bits, `%MW36` bin count, `%MW37` bin capacity (full map
in [docs/io_map.md](docs/io_map.md)).

The HMI got a take-away panel, a bin capacity setpoint, a 2-minute trend (speed
setpoint, speed, drive reference, weight) and start feedback. The alarm list with
per-alarm acknowledge shows the two new alarms.

![HMI: start refused, reject take-away not ready](docs/img/hmi_takeaway_interlock.png)

Test results: the 17 tests in `tests/system/test_ladder.py` and the 4 in
`tests/unit/test_ladder_source.py` are part of the 118 passed in the last full Docker
run (see [Tests](#tests)).

Not done: no Rockwell (Studio 5000) or Siemens (TIA Portal) tools, no physical PLC, and
the plant is simulated. FUXA, Ignition and ScadaBR were not used; the HMI is the
project's own.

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
  run, but the tails (p99, max) depend on what else the host is doing: the max wake-up
  latency was 3.0 ms in this run, up to 20.6 ms in the earlier ones and 26.6 ms in a later
  one whose output is not in `results/`. CI on GitHub runners checks behaviour, not these
  numbers.
- Single-item tracking limits throughput, see above.
- **The ladder program was authored as PLCopen XML through a script**, not drawn in
  the OpenPLC Editor; it is compiled through xml2st and matiec but was not opened in
  the editor GUI. No Rockwell or Siemens ladder tools were used.

## Next steps

- Port the FBs to CODESYS or TwinCAT and compare scan jitter on a real-time target.
- Add an OPC UA server in front of the PLC tags for the HMI and historian.
- Run on a real PLC with a small physical rig (a belt, two photo-eyes, a solenoid).
- Item FIFO (shift register) tracking for several items on the belt.
- Alarm shelving and an alarm-flood test.

## Repository layout

```
plc/st/            ST source: utilities, FB_Alarm, FB_ScaleAI, FB_PID, device FBs, PRG_SortCell, globals and task config
plc/ld/            ladder program PRG_Takeaway: rung list (takeaway.py) and PLCopen XML (plc.xml)
plc/Dockerfile     builds OpenPLC v3 from source, converts the LD program (xml2st), compiles both programs, slim runtime image
cell/plant/        plant model (physics + faults) and the Modbus TCP remote I/O server + control API
cell/hmi/          FastAPI HMI backend and static page
cell/              I/O map, HMI tag map, Modbus client used by the HMI, tests and bench
tests/unit/        plant model, I/O map vs ST and LD, ladder XML, docs
tests/system/      full-stack tests against the running containers
bench/             measurement script
results/           measured results (only numbers from here are quoted above)
docs/              I/O map, sequence and alarm model, HMI screenshots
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
software. If you redistribute that image, the GPL-3.0 terms apply to it. The build
also downloads [xml2st](https://github.com/Autonomy-Logic/xml2st) (GPL-2.0-or-later, a
Beremiz fork) at a pinned commit to convert the ladder program; it runs at build time
only and is not copied into the runtime image. No OpenPLC, matiec or xml2st source is
committed here. The HMI screenshots and GIF were recorded with
[Playwright](https://github.com/microsoft/playwright-python) (Apache-2.0) and Pillow
(MIT-CMU) by `tools/capture_hmi.py`, a dev tool that is not part of any image.
