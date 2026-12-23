# P&ID and instrumentation notes

This branch adds a P&ID and instrumentation package for the simulated checkweigher / reject
conveyor cell: 4 P&ID sheets, 35 tagged instruments in 20 loops, 18 loop sheets, 25 wired I/O
points, 4 interlocks, 14 alarms, a cause-and-effect matrix and a control narrative, all built by
`python -m instr.build` and cross-checked by an 18-point consistency check.

## Data flow

```mermaid
flowchart LR
    yaml["instr/plant.yaml<br/>tags, services, ranges, I/O channels,<br/>junction boxes, pairs, interlock terms"]
    st["plc/st/*.st<br/>AT addresses, constants, PI tuning,<br/>permissives, FB_Alarm calls"]
    py["cell/iomap.py, cell/tags.py<br/>remote I/O map, HMI tags, alarms"]
    build["python -m instr.build"]
    out["docs/pid/<br/>P&IDs, loop sheets (DXF/PDF/SVG)<br/>lists (CSV/MD), narrative"]
    qa["python -m instr.qa<br/>18 cross-checks"]
    yaml --> build
    st --> build
    py --> build
    build --> out
    out --> qa
    st --> qa
    py --> qa
```

The check reads the finished drawings back (bubble attributes, interlock diamonds, equipment and
line number text in the P&ID DXFs; connection-table cells in the loop-sheet DXFs), so a sheet
that was edited or drawn wrong is caught, not only the data behind it.

## Identification (ISA-5.1 convention)

- Tag = function letters + loop number + optional suffix: `ST-101`, `ZSH-401`, `YL-506G`.
- Loop blocks: 1xx belt drive and speed, 2xx weighing, 3xx product detection, 4xx reject pusher
  and instrument air, 5xx operator station and safety, 6xx feeder, 9xx control system.
- Letters used: S speed, W weight, P pressure, Z position, Y event / presence, H hand, I current,
  X unclassified (defined at the tag: XS-501 safety relay status, XA-507 horn, XY solenoid output,
  XV on-off valve). Succeeding: E element, T transmit, I indicate, C control, S switch, L low /
  lamp, H high, A alarm, Y compute / relay, Q count, V valve, CV self-actuated valve.
- Bubbles: plain circle = plant mounted; double line = local station, operator accessible
  (LCS-501); double dashed line = inside a panel (CP-101); square with diamond and line = PLC
  function on the HMI. The legend sheet also shows the central-panel, DCS and computer symbols.
- Lines: heavy = product route and instrument air (air lines numbered `SIZE-IA-NNNN-A1`); thin =
  process connection / mechanical link; dashed = electrical signal; long dash and dot =
  hardwired safety circuit; small circles = software / data link (PLC internal, Modbus TCP).
- Interlocks are diamonds with an I: I-1 run permissive, I-2 auto start permissive, I-3 pusher
  permissive (all in the PLC) and I-4 the hardwired E-stop through SR-501.

The symbols are drawn for this set by `instr/symbols.py`; ISA-5.1 is the convention followed.

## Wiring rules behind the loop sheets

- Card channel = address in the remote I/O node's Modbus table, so the PLC address follows:
  DI channel n -> `%IX(100 + n div 8).(n mod 8)`, AI channel n -> `%IW(100 + n)`.
- Branch cable `C-<tag>` from the device to the junction box (or CP-101 / LCS-501), then a
  multicore `MC-<box>-A` (analogue, individually shielded) or `MC-<box>-D` (discrete) to the
  marshalling cabinet MC-901. JB terminals of pair p are 2p-1 / 2p; marshalling terminals of
  channel n are 2n+1 / 2n+2.
- Analogue shields are earthed at MC-901 only. 2-wire transmitters are loop powered from the AI
  card; discrete sensors take +24 V DI from fused terminals in MC-901.

## Consistency checks

| Id | Cross-check |
|---|---|
| C01 | Instrument index: tags valid, unique, loop column agrees with the tag |
| C02 | P&IDs -> index: no orphan or duplicate bubbles |
| C03 | Index -> P&IDs: each instrument on the sheet the index names |
| C04 | Bubble symbol matches the index location (P&IDs and loop sheets) |
| C05 | Equipment tags and line numbers on their sheets; line list = drawings |
| C06 | Interlock diamonds: each defined once on its sheet, none undefined |
| C07 | Loop sheets show exactly the members of their loop; every wired loop has one |
| C08 | Loop-sheet connection tables = I/O list (terminals, cables, card, tag, address) |
| C09 | I/O list = index; no duplicate address, channel, terminal, pair or cable |
| C10 | I/O list -> PLC program: `AT` address and BOOL / INT type |
| C11 | PLC program -> I/O list: no undocumented hardware I/O variable |
| C12 | I/O list = `cell/iomap.py` (the map the plant model and HMI use) |
| C13 | HMI words and status bits of each instrument exist in `cell/tags.py` and at the same `%MW` in ST |
| C14 | Function block instances exist; transmitter ranges = ST scaling = iomap full scale |
| C15 | Alarm set, bits, acknowledge bits and trip class agree across YAML, alarm list, tags.py, TRIP_MASK |
| C16 | Interlock terms = terms of the ST expression; the outputs really use the permissive |
| C17 | Committed lists, C&E matrix and narrative = a fresh build from the YAML and the ST code |
| C18 | Signal type, card slot, channel range and analogue / discrete cable class agree |

## Limits

- The plant is simulated, so the instruments, cables, junction boxes and terminals are a design
  for the simulated cell, not a record of installed equipment. Ranges, setpoints and logic are
  those of the plant model and the PLC program.
- A conveyor cell has no pumps or tanks; those symbols appear on the legend only.
- PCV-402 and PI-402 are drawn for completeness of the air supply; the plant model only models
  air present / lost (PSL-403).
- The E-stop chain and safety relay are shown as the hardwired function they would be on a real
  machine; in this repository they are simulated and are not safety-rated.
