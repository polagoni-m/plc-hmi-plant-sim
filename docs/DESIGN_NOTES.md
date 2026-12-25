# Design notes

## What it does

`plc-hmi-plant-sim` is a checkweigher / reject conveyor cell controlled by an IEC 61131-3
Structured Text program running on the OpenPLC v3 soft-PLC runtime in a container. The PLC polls a
simulated plant (a Python Modbus TCP remote I/O node modelling the belt, photo-eyes, load cell,
pusher, drive and the E-stop relay) and a FastAPI web HMI reads and commands it through PLC
memory words. A pytest suite drives the whole Docker stack to check the sequence, interlocks,
E-stop, injected faults and recovery, and a bench script measures scan timing and I/O latency.
The plant is simulated, the PLC is a soft PLC on a desktop OS under WSL2, and the E-stop logic is
a monitoring and sequencing function, not a safety function.

## How it works

```mermaid
flowchart LR
  subgraph plc["plc container (OpenPLC v3, headless)"]
    ST["plc/st/*.st<br/>PRG_SortCell, 10 ms task"]
    MBM["Modbus TCP master<br/>10 ms poll"]
    MBS["Modbus TCP slave<br/>%MW HMI tags"]
  end
  subgraph plant["plant container"]
    IO["cell/plant/server.py<br/>remote I/O server"]
    PH["cell/plant/model.py<br/>5 ms physics + faults"]
    API["control API<br/>panel, faults, items"]
  end
  HMI["cell/hmi/app.py<br/>FastAPI + static page"]
  T["tests/system + bench/measure.py"]
  ST --- MBM
  ST --- MBS
  MBM -- "DI, IR read / coils, HR write" --> IO
  IO --- PH --- API
  HMI -- "command word %MW0, status words" --> MBS
  T --> MBS
  T --> API
  T --> HMI
```

1. **PLC program.** [plc/st/](../plc/st/) is split into utilities
   ([01_util.st](../plc/st/01_util.st)), the alarm FB ([02_fb_alarm.st](../plc/st/02_fb_alarm.st)),
   4-20 mA scaling ([03_fb_scale_ai.st](../plc/st/03_fb_scale_ai.st)), PID
   ([04_fb_pid.st](../plc/st/04_fb_pid.st)), drive and diverter FBs
   ([05_fb_devices.st](../plc/st/05_fb_devices.st)) and the main program
   [10_prg_sort_cell.st](../plc/st/10_prg_sort_cell.st), a `CASE` state machine with a step
   timer (sequence in [docs/sequence.md](sequence.md)). [99_config.st](../plc/st/99_config.st)
   sets the 10 ms task.
2. **PLC build.** [plc/Dockerfile](../plc/Dockerfile) builds OpenPLC v3 from source at a pinned
   commit, compiles the ST through matiec and g++, and [plc/entrypoint.sh](../plc/entrypoint.sh)
   writes the Modbus master config from [plc/mbconfig.cfg.in](../plc/mbconfig.cfg.in) and starts
   the runtime binary without its web UI.
3. **Plant.** [cell/plant/model.py](../cell/plant/model.py) is pure Python: `PlantModel.step(dt)`
   advances belt position, drive speed, photo-eye delays, load cell, pusher stroke, safety relay
   and fault states. [cell/plant/server.py](../cell/plant/server.py) exposes it as a Modbus TCP
   server (the PLC is the master) plus a control API for the simulated panel and fault injection.
4. **I/O and tag maps.** [cell/iomap.py](../cell/iomap.py) and [cell/tags.py](../cell/tags.py)
   define the address map; [tools/gen_io_doc.py](../tools/gen_io_doc.py) generates
   [docs/io_map.md](io_map.md), and [tests/unit/test_iomap.py](../tests/unit/test_iomap.py)
   checks it against the `AT` declarations in the ST source.
5. **HMI.** [cell/hmi/app.py](../cell/hmi/app.py) reads status words and writes one-shot bits in
   the command word `%MW0`, and stop to its own word `%MW6`, through
   [cell/plcclient.py](../cell/plcclient.py); the PLC reads and clears both words in the same scan
   and ignores commands whose permissives are not met.
6. **Tests and measurements.** [tests/unit/](../tests/unit/) checks the plant model, maps and docs;
   [tests/system/](../tests/system/) runs against the live containers;
   [bench/measure.py](../bench/measure.py) records scan statistics, I/O round trip, E-stop
   reaction (while jogging in manual mode), HMI command latency and a belt speed step into [results/](../results/).

## Key equations

**Positional PID with filtered derivative on measurement** ([plc/st/04_fb_pid.st](../plc/st/04_fb_pid.st),
`FB_PID`). With $e = SP - PV$ and sample time $T_s$:

$$u = K_p e + I + D, \qquad I_{k} = I_{k-1} + \frac{K_p T_s}{T_i} e_k$$

$$D_k = D_{k-1} + \frac{T_s}{T_d/10 + T_s}\left(-K_p T_d \frac{PV_k - PV_{k-1}}{T_s} - D_{k-1}\right)$$

Conditional-integration anti-windup: $I_k$ is accepted only if the unsaturated output does not
push further into the limit in the direction of $e$. While disabled, $I = \text{TrackValue} - K_p e$
so enabling is bumpless. The belt loop uses $K_p = 0.08$, $T_i = 0.3$ s, $T_d = 0$ (PI).

**Speed feed-forward** ([plc/st/10_prg_sort_cell.st](../plc/st/10_prg_sort_cell.st), section 7):
$u_{ff} = v_{sp}/10$ (% of drive reference, since 100 % = 1000 mm/s unloaded), used as the PID
track value; the PI trims the load-dependent droop.

**4-20 mA scaling with NE43 range check** ([plc/st/03_fb_scale_ai.st](../plc/st/03_fb_scale_ai.st),
`FB_ScaleAI`):

$$EU = EU_{min} + \frac{\text{clamp}(i, 4, 20) - 4}{16}(EU_{max} - EU_{min}), \qquad
\text{bad} = (i < 3.6\ \text{mA}) \lor (i > 21\ \text{mA})$$

with $i$ the loop current in mA; a bad signal raises the fault after a 100 ms on-delay.

**Purge travel** ([plc/st/10_prg_sort_cell.st](../plc/st/10_prg_sort_cell.st), purge step):

$$x_{purge} \mathrel{+}= v\,T_s, \qquad \text{exit when } t \ge 4\ \text{s} \land x_{purge} \ge 1.1\ \text{m}$$

$v$ is the tachometer speed, or $0.8\,v_{sp}$ when the tach signal is faulted.

**Drive with load-dependent droop** ([cell/plant/model.py](../cell/plant/model.py), `PlantModel.step`):

$$v_{tgt} = r\,v_{max}\,\max\big(0,\,1 - (d_0 + d_{kg}\,m)\big), \qquad
v \mathrel{+}= (v_{tgt} - v)\min\!\left(1, \frac{\Delta t}{\tau_{drive}}\right)$$

$r$ is the speed reference fraction, $m$ the load on the belt in kg, $d_0 = 0.06$,
$d_{kg} = 0.04$ per kg, $\tau_{drive} = 0.25$ s. With power removed the speed decays with
$\tau_{coast} = 0.15$ s. The load cell is first order with $\tau = 0.02$ s.

## Design choices

- **Ran the OpenPLC core headless instead of using its web UI**, because the stack is driven by
  tests; the runtime image keeps only the binary and its shared libraries.
- **Plant as Modbus server, PLC as master, instead of the reverse**, because that is how a PLC
  scans a remote I/O coupler and it keeps the PLC in charge of the update rate; a plant-side output
  watchdog and a PLC-side heartbeat alarm detect a dead link from both ends.
- **HMI writes a command word instead of PLC variables**, because the PLC then decides which
  commands to accept. The bits are read and cleared in the same scan, so no write falls in between.
- **Stop in a separate word (`%MW6`)**, because `%MW0` is written as a whole: of two clients writing
  it within one scan, the last one counts. Only stops are written to `%MW6`, so a stop sent there is
  never overwritten. Everything in `%MW0` can be, including its own stop bit, and then has to be
  repeated.
- **Manual motion has its own permissive with the stop request in it**, because the manual functions
  run in step 0, where the stop branch of the sequence has nothing to do. On Stop the pusher returns
  to its de-energised home position. After a stop, a trip or a change to manual mode, jog needs its
  button released before it moves the belt.
- **Single-item tracking instead of a FIFO shift register**, because every photo-eye transition
  can be checked against one expected position, so stuck sensors are detected; the cost is
  20 items/min measured throughput.
- **Fail-safe classification**: an item is accepted only if it was positively weighed inside the
  window; load-cell fault, no samples or lost tracking all mean reject.
- **Alarms as an FB with ISA-18.2-like states** (active/unacked, active/acked, return-to-normal
  unacked) and a trip/warning mask instead of plain booleans, so latching trips need the cause
  gone and a reset, and there is no automatic restart.
- **PI plus feed-forward instead of PI alone**, because feed-forward gives most of the reference
  and keeps the belt running on feed-forward only when the tach signal is bad.
- **Fault injection in the plant instead of in the PLC**, so the tests observe only what the PLC
  does through the interfaces an operator would use.

## Limits and assumptions

- The plant is simulated with simple models: first-order drive with droop, ideal belt, photo-eyes
  with a fixed delay, first-order load cell with noise. No physical conveyor, sensors or drive.
- OpenPLC runs as a Linux process in Docker on a desktop under WSL2. There is no hard real-time
  guarantee; max values are worst cases seen in one window, not bounds.
- Timing tails depend on host load. The recorded run was made with other heavy jobs on the same
  machine; the README notes max wake-up latency from 1.4 to 20.6 ms over three runs.
- Some latency samples are small: PE_DIVERT to pusher n = 8, E-stop reaction n = 20.
- The E-stop reaction was measured while jogging in manual mode, not during automatic sorting.
- The timings were measured before Stop was added to the manual functions and got its own command
  word, a few Boolean operations per scan, and were not measured again after that change.
- The E-stop logic is not safety-rated. The plant models a hardwired safety relay that cuts drive
  and valve power by itself, but the simulation is not safety evidence.
- Modbus TCP has no authentication or encryption; acceptable only on an isolated cell network.
- The speed-step "overshoot" of 2.67 % in the recorded run is an item leaving the belt (less
  load, less droop), not overshoot of the step response itself.
- CI checks behaviour, not the timing numbers.

## Where the numbers come from

Measurements: `docker compose run --rm bench` runs [bench/measure.py](../bench/measure.py).
Tests: `docker compose run --rm tests`.

| Result | Value | Producing script | Output file |
|---|---|---|---|
| Test suite in Docker | 90 passed (36 unit, 54 system) | `docker compose run --rm tests` | [results/pytest_docker.txt](../results/pytest_docker.txt), [results/junit.xml](../results/junit.xml) |
| Mean scan period (10 ms task) | 10.0013 ms | [bench/measure.py](../bench/measure.py) `measure_scan` | [results/benchmark.json](../results/benchmark.json) |
| Scan execution p50 / p99 / max | 54 / 422 / 8598 us | `measure_scan` | [results/benchmark.json](../results/benchmark.json), [results/scan_samples.csv](../results/scan_samples.csv) |
| Wake-up latency p50 / p99 / max (all scans) | 32 / 2939.9 / 20625 us | `measure_scan` | [results/benchmark.json](../results/benchmark.json) |
| Remote I/O round trip p50 / p95 / p99 / max (n=500) | 20.405 / 29.145 / 35.159 / 55.548 ms | `measure_loopback` | [results/BENCHMARK.md](../results/BENCHMARK.md), [results/io_loopback_ms.csv](../results/io_loopback_ms.csv) |
| PE_DIVERT to pusher output p50 / max (n=8) | 28.133 / 50.178 ms | [bench/measure.py](../bench/measure.py) | [results/BENCHMARK.md](../results/BENCHMARK.md) |
| E-stop input to drive off while jogging in manual mode, p50 / max (n=20) | 17.2 / 24.262 ms | `measure_estop_reaction` | [results/BENCHMARK.md](../results/BENCHMARK.md) |
| HMI command to PLC p50 / p99 (n=200) | 4.903 / 5.957 ms | `measure_hmi` | [results/BENCHMARK.md](../results/BENCHMARK.md) |
| Speed step 400 to 700 mm/s | rise 0.876 s, settling 1.321 s, SSE 0.63 mm/s | `measure_speed_step` | [results/benchmark.json](../results/benchmark.json), [results/speed_step.csv](../results/speed_step.csv) |
| Throughput at 500 mm/s | 20 items/min | `measure_scan` | [results/benchmark.json](../results/benchmark.json) |
