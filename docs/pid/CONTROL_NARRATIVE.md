# Control narrative: checkweigher / reject conveyor cell

Simulated plant. This narrative describes what the PLC program `PRG_SortCell` (plc/st/10_prg_sort_cell.st) does. Every value in it is read from the ST source by `python -m instr.build`, so it changes when the code changes, and `python -m instr.qa` fails if the committed copy is out of date. Tags refer to the P&IDs CW-PID-001..003 and the instrument index (docs/pid/lists/instrument_index.md).

## 1. Process description

Items arrive from the feeder FD-601 one at a time and travel on the 1.60 m belt conveyor C-101, driven by M-101 through VFD-101. The photo-eyes YS-301 (infeed), YS-302 (weigh platform), YS-303 (pusher) and YS-304 (belt end) track each item. While the item is on the weigh platform WP-201, the load cell WE-201 and transmitter WT-201 give its weight. Items inside the accept window run off the head end into the accept bin BN-101. Items outside it are pushed into the reject chute CH-401 by the spring-return pneumatic cylinder CY-401 (solenoid valve XV-401), and the chute sensor YS-305 confirms the reject. The cell runs one item at a time on the belt (single-item tracking).

The control system is the soft PLC PLC-901 (10 ms task) with the remote I/O node RIO-901 (Modbus TCP, polled every 10 ms) and the web HMI HMI-901. The E-stop chain is hardwired through the safety relay SR-501, which removes power from VFD-101 and XV-401 by itself (interlock I-4); the PLC only reads its status XS-501.

## 2. Control loops

### 2.1 SIC-101 belt speed (loop sheet CW-LD-101)

- Measurement: ST-101, 0.0-1000.0 mm/s, 4-20 mA, scaled by `aiSpeed` (FB_ScaleAI).
- Setpoint: HMI word H_SpeedSp, clamped to 200-800 mm/s, default 500 mm/s.
- Output: SY-101, drive reference 0-100 % (0-10 V) to VFD-101. Feed-forward SP/10 % (100 % = 1000 mm/s unloaded) gives most of the reference; the PI trims the load-dependent droop.
- Algorithm: FB_PID, positional, Kp = 0.08 %/(mm/s), Ti = 0.3 s, Td = 0.0 s, output 0.0-100.0 %, sample time 10 ms. Derivative on measurement, conditional-integration anti-windup.
- Enabled when: `drvM1.Running AND AutoMode AND NOT aiSpeed.Fault`. While disabled the output tracks the feed-forward (`TrackValue`), so the first enabled scan is bumpless.
- Tach signal fault (SPEED_SIGNAL): the loop opens and the drive runs on feed-forward; the purge travel is then estimated from 80 % of the setpoint.
- Deviation alarm SPEED_DEVIATION: |SP - PV| > 15 % of SP from step 20 on, or output saturated, for 3 s (warning).
- Tuning result in the simulation (results/benchmark.json, step 400 -> 700 mm/s with product on the belt): rise time 10-90 % 0.876 s, settling (2 %) 1.321 s, steady-state error 0.63 mm/s. The README explains the 2.67 % overshoot figure (an item leaving the belt, not the step itself).

### 2.2 WT-201 / WY-201 weight classification (loop sheet CW-LD-201)

- Measurement: WT-201, 0.0-2000.0 g, 4-20 mA, scaled by `aiWeight`; live value on the HMI (WI-201, H_Weight).
- Accept window: H_WeightMin..H_WeightMax, default 450-550 g, adjustable on the HMI.
- Sampling: in step 50 while YS-302 is blocked, after 50 ms settle time, averaging every scan with a healthy signal; classified on the falling edge of YS-302.
- Fail-safe: an item is accepted only if it was weighed inside the window. A signal fault, no valid sample or a lost track means reject: `ItemReject := aiWeight.Fault OR (WeightN = 0) OR (ItemWeight < INT_TO_REAL(H_WeightMin)) OR (ItemWeight > INT_TO_REAL(H_WeightMax))`.
- Counters YQI-201: total, accepted, rejected (CTU), reset from the HMI.

## 3. Sequence (auto mode)

| Step | Name | Action | Next step when |
|---|---|---|---|
| 0 | STOPPED | idle, outputs off | start (HS-503 or HMI) AND I-2 start permissive -> 5 |
| 5 | PRESTART | horn XA-507 (start-up warning) | 1 s -> 10 |
| 10 | STARTING | drive run command | run feedback YS-102 -> 20 (no feedback in 1 s: M1_FEEDBACK trip) |
| 20 | PURGE | purge: items left on the belt are untrusted, anything reaching YS-303 is pushed off | at least 4 s AND 1.1 m belt travel, pusher retracted -> 30 |
| 30 | FEED_READY | belt known empty downstream | all eyes clear -> 32; cycle stop pending: 1 s run-out -> 0 |
| 32 | FEED_RELEASE | feeder pulse XY-601 (300 ms) | YS-301 rising -> 40; none in 3 s: NO_PRODUCT, -> 30 |
| 40 | TO_SCAN | item travelling to the scale | YS-302 rising -> 50; > 4 s: JAM |
| 50 | WEIGH | weigh (see 2.2) | YS-302 falling, item classified -> 60 |
| 60 | TO_DIVERT | item travelling to the pusher | YS-303 rising -> 70 (reject) or 80 (accept) |
| 70 | DIVERT_EXTEND | XV-401 energised, CY-401 extends | ZSH-401 made -> 72 |
| 72 | DIVERT_RETRACT | XV-401 off, CY-401 retracts | ZSL-401 made AND YS-305 seen -> 30; > 1.5 s: REJECT_NOT_CONFIRMED |
| 80 | TO_EXIT | item travelling to the belt end | YS-304 falling -> 30; > 4 s: JAM |
| 100 | FAULTED | faulted, outputs off | all trip causes cleared AND reset -> 0 (never straight to running) |

Any trip alarm sends every step to 100. A stop request (HS-504 or HMI stop) sends any running step to 0. A cycle stop finishes the current item and stops from step 30.

## 4. Modes and manual functions

- Auto / manual is selected on the HMI (HS-510) and can change only in step 0 or 100.
- Manual jog: hold-to-run at 30 % reference; the HMI refreshes the jog bit and a 300 ms off-delay stops the belt if the HMI stops writing.
- Manual pusher toggle and feed-one are allowed only in manual mode with the cell stopped. Jog, pusher and feeder still pass through I-1 and I-3.
- Stop applies in manual mode: `ManPermissive := (NOT AutoMode) AND (SeqStep = 0) AND NOT StopReq`. A stop request (HS-504 pressed, its wire broken, or HMI stop) stops the jog, cancels a feeder pulse and takes the pusher request away, so the spring returns the pusher home. A trip does the same. After the stop is released, the trip is reset or manual mode is selected, the jog button must be released before it moves the belt; pusher and feeder need a new command. A lost pusher permissive (I-3), even a short air loss, also takes the pusher request away.

## 5. Interlocks

### I-1 Run permissive, belt drive and feeder

`RunPermissive := I_EStopOk AND I_GuardClosed AND IoOk AND NOT TripActive`

| ST term | Meaning |
|---|---|
| I_EStopOk | XS-501 E-stop chain healthy |
| I_GuardClosed | ZS-502 guard closed |
| IoOk | RIO-901 heartbeat alive |
| NOT TripActive | no trip alarm active |

Acts on: XY-102 (through `drvM1`), XY-601 (through `Q_FeederRel`).

### I-2 Auto start permissive

`StartPermissive := RunPermissive AND AutoMode AND I_AirOk AND I_PbStop AND NOT drvM1.Faulted AND NOT divPusher.Fault`

| ST term | Meaning |
|---|---|
| RunPermissive | I-1 run permissive |
| AutoMode | auto mode selected |
| I_AirOk | PSL-403 air pressure healthy |
| I_PbStop | HS-504 stop button released |
| NOT drvM1.Faulted | M-101 drive not faulted |
| NOT divPusher.Fault | CY-401 pusher not faulted |

Acts on: HS-503 (through `StartReq`).

### I-3 Pusher permissive

`DivPermissive := I_AirOk AND I_EStopOk AND IoOk AND NOT TripActive`

| ST term | Meaning |
|---|---|
| I_AirOk | PSL-403 air pressure healthy |
| I_EStopOk | XS-501 E-stop chain healthy |
| IoOk | RIO-901 heartbeat alive |
| NOT TripActive | no trip alarm active |

Acts on: XV-401 (through `divPusher`).

### I-4 Hardwired E-stop (safety relay, independent of the PLC)

Hardwired: HS-501 opens the E-stop chain, SR-501 removes power from VFD-101 and the XV-401 solenoid supply regardless of the PLC. The PLC latches the ESTOP alarm from XS-501 and needs the chain healthy AND a reset before a new start.

## 6. Cause-and-effect matrix

| Cause | Class | FAULTED | STOPPED | M101 | FEED | PUSH | START | MANUAL | RED | HORN | AMBER | POWER |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ESTOP (XS-501) | trip | X |  | X | X | X | X | X | X | X | X | H |
| GUARD_OPEN (ZS-502) | trip | X |  | X | X | X | X | X | X | X | X |  |
| M1_OVERLOAD (ISH-102) | trip | X |  | X | X | X | X | X | X | X | X |  |
| M1_FEEDBACK (YS-102) | trip | X |  | X | X | X | X | X | X | X | X |  |
| JAM (C-101) | trip | X |  | X | X | X | X | X | X | X | X |  |
| PE_FAULT (YS-30x) | trip | X |  | X | X | X | X | X | X | X | X |  |
| WEIGHT_SIGNAL (WT-201) | warning |  |  |  |  |  |  |  |  |  | X |  |
| SPEED_SIGNAL (ST-101) | warning |  |  |  |  |  |  |  |  |  | X |  |
| DIVERTER (ZSH-401) | trip | X |  | X | X | X | X | X | X | X | X |  |
| AIR_LOW (PSL-403) | trip | X |  | X | X | X | X | X | X | X | X |  |
| REJECT_NOT_CONFIRMED (YS-305) | trip | X |  | X | X | X | X | X | X | X | X |  |
| IO_COMM (RIO-901) | trip | X |  | X | X | X | X | X | X | X | X |  |
| SPEED_DEVIATION (SIC-101) | warning |  |  |  |  |  |  |  |  |  | X |  |
| NO_PRODUCT (XY-601) | warning |  |  |  |  |  |  |  |  |  | X |  |
| NOT (auto mode selected) [AutoMode] | operator |  |  |  |  |  | X |  |  |  |  |  |
| NOT (HS-504 stop button released) [I_PbStop] | operator |  | X |  |  |  | X | X |  |  |  |  |

X = acts through the PLC interlock or alarm logic, H = hardwired, independent of the PLC.

Effect columns:

- **FAULTED**: Sequence to FAULTED (step 100)
- **STOPPED**: Sequence to STOPPED (step 0)
- **M101**: Drive M-101 stopped (XY-102 off)
- **FEED**: Feeder inhibited (XY-601 off)
- **PUSH**: Pusher retracted (XV-401 off)
- **START**: Auto start blocked
- **MANUAL**: Manual jog and feed off, pusher valve off and no new stroke
- **RED**: Red lamp YL-506R
- **HORN**: Horn XA-507 until ack
- **AMBER**: Amber lamp YL-506A
- **POWER**: Power removed by SR-501 (hardwired)

## 7. Alarms

14 alarms: 10 trips (stop the cell, latched until the cause is gone AND reset) and 4 warnings. States follow the ISA-18.2 model: unacknowledged (amber flashing, horn for trips), acknowledged, return-to-normal unacknowledged. Acknowledge and reset are separate.

| Bit | Alarm | Tag | Class | Priority | Condition | Delay |
|---|---|---|---|---|---|---|
| 0 | ESTOP | XS-501 | trip | High | XS-501 = 0 (E-stop chain open) | - |
| 1 | GUARD_OPEN | ZS-502 | trip | High | ZS-502 = 0 (guard open) | - |
| 2 | M1_OVERLOAD | ISH-102 | trip | High | ISH-102 = 0 (overload NC contact open) | - |
| 3 | M1_FEEDBACK | YS-102 | trip | High | run command without YS-102 feedback for 1 s | - |
| 4 | JAM | C-101 | trip | High | photo-eye blocked > 1.5 s with belt running, or no arrival within 4 s | - |
| 5 | PE_FAULT | YS-301 YS-302 YS-303 YS-304 | trip | High | YS-302/303/304 blocked > 500 ms in steps 30/32, or item seen past a silent eye | - |
| 6 | WEIGHT_SIGNAL | WT-201 | warning | Medium | WT-201 < 3.6 mA or > 21.0 mA for 100 ms | - |
| 7 | SPEED_SIGNAL | ST-101 | warning | Medium | ST-101 < 3.6 mA or > 21.0 mA for 100 ms | - |
| 8 | DIVERTER | ZSH-401 | trip | High | end switch not made within 1 s, or both made | - |
| 9 | AIR_LOW | PSL-403 | trip | High | PSL-403 = 0 (air pressure low) | 200 ms |
| 10 | REJECT_NOT_CONFIRMED | YS-305 | trip | High | YS-305 not made within 1.5 s in step 72 | - |
| 11 | IO_COMM | RIO-901 | trip | High | RIO-901 heartbeat unchanged for 500 ms | - |
| 12 | SPEED_DEVIATION | SIC-101 | warning | Medium | \|SP - PV\| > 15 % of SP (step >= 20) or PI output saturated, for 3 s | - |
| 13 | NO_PRODUCT | XY-601 | warning | Low | no item at YS-301 within 3 s of a feeder release | - |

Air low uses an on-delay of 200 ms so a short pressure dip does not trip the cell.

## 8. Behaviour on signal loss

- Stop (HS-504), overload (ISH-102), E-stop status (XS-501), guard (ZS-502) and air (PSL-403) are closed when healthy, so a broken wire reads as the safe state.
- 4-20 mA inputs: below 3.6 mA or above 21.0 mA (NAMUR NE43 limits) is a signal fault; the last good value is held and the warnings above apply.
- XV-401 is fail closed: de-energised or without air, the spring retracts the pusher.
- RIO-901 heartbeat unchanged for 500 ms: IO_COMM trip. The node also drops its outputs when the PLC stops writing.
