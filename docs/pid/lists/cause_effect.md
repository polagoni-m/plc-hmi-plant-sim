# Cause-and-effect matrix

Computed from the interlock expressions, alarm calls and output logic of PRG_SortCell.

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
