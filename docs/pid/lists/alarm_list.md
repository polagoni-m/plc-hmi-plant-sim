# Alarm list

Alarm set, bits and class from cell/tags.py; condition values, latching and on-delays read from the PLC program.

| bit | name | text | tag | class | priority | latching | on_delay | condition | response |
|---|---|---|---|---|---|---|---|---|---|
| 0 | ESTOP | Emergency stop pressed | XS-501 | trip | High | yes | - | XS-501 = 0 (E-stop chain open) | TRIP: sequence to FAULTED, drive, feeder and pusher off, red lamp, horn until ack; reset needed |
| 1 | GUARD_OPEN | Guard door opened | ZS-502 | trip | High | yes | - | ZS-502 = 0 (guard open) | TRIP: sequence to FAULTED, drive, feeder and pusher off, red lamp, horn until ack; reset needed |
| 2 | M1_OVERLOAD | Conveyor motor overload tripped | ISH-102 | trip | High | yes | - | ISH-102 = 0 (overload NC contact open) | TRIP: sequence to FAULTED, drive, feeder and pusher off, red lamp, horn until ack; reset needed |
| 3 | M1_FEEDBACK | Conveyor drive: no run feedback | YS-102 | trip | High | in device FB | - | run command without YS-102 feedback for 1 s | TRIP: sequence to FAULTED, drive, feeder and pusher off, red lamp, horn until ack; reset needed |
| 4 | JAM | Conveyor jam | C-101 | trip | High | yes | - | photo-eye blocked > 1.5 s with belt running, or no arrival within 4 s | TRIP: sequence to FAULTED, drive, feeder and pusher off, red lamp, horn until ack; reset needed |
| 5 | PE_FAULT | Photo-eye fault (stuck / missed item) | YS-301 YS-302 YS-303 YS-304 | trip | High | yes | - | YS-302/303/304 blocked > 500 ms in steps 30/32, or item seen past a silent eye | TRIP: sequence to FAULTED, drive, feeder and pusher off, red lamp, horn until ack; reset needed |
| 6 | WEIGHT_SIGNAL | Load cell signal fault - rejecting all items | WT-201 | warning | Medium | no | - | WT-201 < 3.6 mA or > 21.0 mA for 100 ms | WARNING: amber lamp; WY-201 rejects every item until the signal is healthy |
| 7 | SPEED_SIGNAL | Tachometer signal fault - speed loop open | ST-101 | warning | Medium | no | - | ST-101 < 3.6 mA or > 21.0 mA for 100 ms | WARNING: amber lamp; SIC-101 disabled, drive runs on feed-forward; purge travel estimated |
| 8 | DIVERTER | Pusher end-position timeout | ZSH-401 | trip | High | in device FB | - | end switch not made within 1 s, or both made | TRIP: sequence to FAULTED, drive, feeder and pusher off, red lamp, horn until ack; reset needed |
| 9 | AIR_LOW | Air pressure low | PSL-403 | trip | High | yes | 200 ms | PSL-403 = 0 (air pressure low) | TRIP: sequence to FAULTED, drive, feeder and pusher off, red lamp, horn until ack; reset needed |
| 10 | REJECT_NOT_CONFIRMED | Reject not confirmed by chute sensor | YS-305 | trip | High | yes | - | YS-305 not made within 1.5 s in step 72 | TRIP: sequence to FAULTED, drive, feeder and pusher off, red lamp, horn until ack; reset needed |
| 11 | IO_COMM | Remote I/O communication lost | RIO-901 | trip | High | yes | - | RIO-901 heartbeat unchanged for 500 ms | TRIP: sequence to FAULTED, drive, feeder and pusher off, red lamp, horn until ack; reset needed |
| 12 | SPEED_DEVIATION | Belt speed deviation | SIC-101 | warning | Medium | no | - | \|SP - PV\| > 15 % of SP (step >= 20) or PI output saturated, for 3 s | WARNING: amber lamp; warning only, the cell keeps running |
| 13 | NO_PRODUCT | Feeder empty - no item at infeed | XY-601 | warning | Low | no | - | no item at YS-301 within 3 s of a feeder release | WARNING: amber lamp; sequence returns to FEED_READY and releases again |
