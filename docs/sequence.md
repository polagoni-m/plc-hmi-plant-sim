# Sequence, modes and alarm handling

## Step chain (`PRG_SortCell`, `CASE SeqStep OF`)

```mermaid
stateDiagram-v2
    [*] --> STOPPED
    STOPPED --> PRESTART: start AND start permissives (incl. take-away ready)
    PRESTART --> STARTING: horn 1 s AND take-away M2 running
    STARTING --> PURGE: drive run feedback
    PURGE --> FEED_READY: 4 s and 1.1 m belt travel, pusher home
    FEED_READY --> FEED_RELEASE: all photo-eyes clear
    FEED_READY --> STOPPED: cycle stop pending (HMI or bin full), 1 s run-out
    FEED_RELEASE --> TO_SCAN: PE_INFEED rising
    FEED_RELEASE --> FEED_READY: no item in 3 s (NO_PRODUCT warning)
    TO_SCAN --> WEIGH: PE_SCAN rising
    WEIGH --> TO_DIVERT: PE_SCAN falling, item classified
    TO_DIVERT --> DIVERT_EXTEND: PE_DIVERT rising, reject
    TO_DIVERT --> TO_EXIT: PE_DIVERT rising, accept
    DIVERT_EXTEND --> DIVERT_RETRACT: pusher extended
    DIVERT_RETRACT --> FEED_READY: retracted AND chute confirmed
    TO_EXIT --> FEED_READY: PE_EXIT falling
    STOPPED --> FAULTED: trip alarm
    PRESTART --> FAULTED: trip alarm
    STARTING --> FAULTED: trip alarm
    PURGE --> FAULTED: trip alarm
    TO_SCAN --> FAULTED: trip alarm
    TO_DIVERT --> FAULTED: trip alarm
    TO_EXIT --> FAULTED: trip alarm
    FAULTED --> STOPPED: reset with all causes cleared
```

Not drawn, to keep the diagram readable: every running step (5..80) also goes to
`STOPPED` on a stop request (field stop PB or HMI stop), and to `FAULTED` on any
trip alarm.

| Step | Name | Outputs on | Leaves when | Supervision |
|---|---|---|---|---|
| 0 | STOPPED | - | start + permissives | |
| 5 | PRESTART | horn; ladder starts M2 | 1 s **and** M2 run feedback (`G_TkRunning`) | ladder: no M2 feedback in 1 s -> `TAKEAWAY` trip; take-away permissive lost for 200 ms -> `TAKEAWAY` trip |
| 10 | STARTING | M1 run | run feedback | FB_Drive: no feedback in 1 s -> `M1_FEEDBACK` |
| 20 | PURGE | M1 run, pusher on any item at PE_DIVERT | at least 4 s and 1.1 m of belt travel (tach), pusher home | jam timers |
| 30 | FEED_READY | M1 run | all eyes clear | a downstream eye blocked > 0.5 s in step 30 or 32 = stuck sensor -> `PE_FAULT` |
| 32 | FEED_RELEASE | M1 run, feeder pulse 0.3 s | PE_INFEED rising | 3 s -> `NO_PRODUCT` warning, retry |
| 40 | TO_SCAN | M1 run | PE_SCAN rising | 4 s -> `JAM`; PE_DIVERT first -> `PE_FAULT` (scan eye) |
| 50 | WEIGH | M1 run | PE_SCAN falling | load cell averaged after 50 ms settle |
| 60 | TO_DIVERT | M1 run | PE_DIVERT rising | 4 s -> `JAM`; PE_EXIT first -> `PE_FAULT` (divert eye) |
| 70 | DIVERT_EXTEND | M1 run, pusher | extended switch | FB_Diverter: 1 s -> `DIVERTER` |
| 72 | DIVERT_RETRACT | M1 run | retracted AND chute sensor seen | 1.5 s -> `REJECT_NOT_CONFIRMED` |
| 80 | TO_EXIT | M1 run | PE_EXIT falling | 4 s -> `JAM` |
| 100 | FAULTED | lamps / horn only | trip alarms reset | |

Independently of the step, any photo-eye blocked for more than 1.5 s while the belt
runs raises `JAM` with the zone of that eye.

## Reject take-away M2 (ladder program `PRG_Takeaway`)

The take-away conveyor under the reject chute and the reject bin are controlled by
a separate Ladder Diagram program in the same task (`plc/ld/plc.xml`, rung list in
`plc/ld/takeaway.py`). The ST sequence and the ladder program exchange only the
globals declared in `plc/st/99_config.st`.

| Phase | ST sequence (`PRG_SortCell`) | Ladder (`PRG_Takeaway`) |
|---|---|---|
| Permissive | start permissive includes `G_TkReady` (permissive bit 8) | rung 1: E-stop chain, guard, M2 overload, bin in place, no latched fault -> `G_TkPerm`; rung 8: and bin not full -> `G_TkReady` |
| Start-up (downstream first) | step 5 sets `G_LineRun`; leaves step 5 only when `G_TkRunning` | rung 3: start on the rising edge of `G_LineRun`, seal-in; rung 9: command and feedback -> `G_TkRunning` |
| Running | M2 lost for 200 ms in steps 10..80 (or the take-away permissive lost for 200 ms in step 5) -> `TAKEAWAY` trip | rung 4: command without feedback 1 s -> fault (set coil); rung 5: overload -> fault |
| Bin full | `G_BinFull` -> cycle stop, `BIN_FULL` warning, start refused | rung 7: CTU counts chute-sensor pulses up to `%MW37`; reset when the bin is put back or from the HMI |
| Shut-down (upstream first) | step 0: `G_LineRun` drops, the belt stops at once | rung 2: TOF keeps M2 running 3 s so the chute is carried empty |
| Fault / reset | `TAKEAWAY` is a trip; reset sends `G_ResetReq` | rung 6: reset coil, only with the overload relay healthy; no automatic restart (seal-in broken) |

## Stop types

| Stop | Source | Behaviour |
|---|---|---|
| E-stop | field mushroom button | Hardwired: the safety relay removes drive, take-away M2 and valve power. The PLC latches `ESTOP`, goes to FAULTED, needs E-stop released **and** reset, then a new start. |
| Trip | any trip alarm | PLC drops all actuators, FAULTED, reset after the cause is gone. |
| Stop, auto mode | field stop PB (NC) or HMI | Immediate controlled stop, item tracking discarded. The next start purges the belt and sends unverified items to reject. |
| Stop, manual mode | field stop PB (NC) or HMI | Jog, feeder pulse and pusher request end in the same scan, see [Stop in manual mode](#stop-in-manual-mode). |
| Cycle stop | HMI, or the reject bin full | Finish the item in progress, then run the belt 1 s more so the last accepted item drops off, and stop from FEED_READY. |

## Modes

- **Auto**: the step chain above.
- **Manual** (only selectable while STOPPED or FAULTED): hold-to-run jog of the belt
  (dead-man: the HMI refreshes the jog bit every 100 ms, the PLC keeps it alive for
  300 ms with a TOF), pusher toggle, feed one item. All interlocks still apply, and
  so does Stop.

The take-away M2 has no manual function. The ladder program starts it only on the line
demand of the auto sequence, so its rungs need no stop contact: a stop drops
`G_LineRun`, and M2 runs on for 3 s (rung 2) also while the stop button is held.

### Stop in manual mode

The manual functions run in step 0, so the stop branch of the sequence does not reach
them. They have their own permissive, `ManPermissive`: manual mode, step 0 and no stop
request. A stop request is the stop button pressed, its wire broken (NC contact, the
input reads FALSE), or the HMI stop command.

| Function | While the stop input is open | After the stop is released |
|---|---|---|
| Jog | belt off | stays off until the jog button has been released, then jogs again |
| Pusher toggle | valve off, the spring returns the pusher home; a toggle is ignored | stays home until a new toggle |
| Feed one | pulse cancelled; a new command is ignored | the cancelled or ignored command is not made up for |

- **The pusher goes home on Stop, it is not held where it is.** Home is its de-energised
  position, the same one an E-stop, an air loss or a stop in auto mode leads to. No new
  stroke can begin.
- **Jog does not start by itself.** `JogInhibit` is set by any stop request or trip and
  whenever manual motion is not permitted, which includes auto mode. It clears when manual
  motion is permitted and the jog bit has been off for the 300 ms of the TOF. A gap that long in the HMI's
  refresh counts as a release too.
- **HMI stop** is one-shot. It does the same as a short press of the stop button: it stops
  the belt until the jog button is released, sends the pusher home and cancels a feeder
  pulse. It does not block the next manual command.
- **A trip acts the same way.** An E-stop, an open guard or any other trip ends all manual
  motion. The reset only clears the trip: a jog button still held does not move the belt
  until it has been released, the pusher stays home, and commands given during the trip
  are not stored.
- **An air loss drops the pusher request**, also one shorter than the 200 ms alarm delay.
  The pusher stays home when the air returns, until a new toggle.
- **A mode change needs a jog release too.** A jog button held while manual is selected
  does not move the belt until it has been released and pressed again.

## Alarm model (`FB_Alarm`)

```mermaid
stateDiagram-v2
    NORMAL --> UNACK_ACTIVE: condition (after on-delay)
    UNACK_ACTIVE --> ACK_ACTIVE: acknowledge
    UNACK_ACTIVE --> RTN_UNACK: condition clears (warning) / clears + reset (trip)
    ACK_ACTIVE --> NORMAL: condition clears (warning) / clears + reset (trip)
    RTN_UNACK --> NORMAL: acknowledge
    RTN_UNACK --> UNACK_ACTIVE: condition returns
```

Acknowledge and reset are separate on purpose: acknowledge silences the horn and
says "an operator has seen this"; reset is a deliberate action that re-arms the
machine and only works once the cause is gone.
