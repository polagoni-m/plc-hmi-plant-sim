# Instrument index

Built from instr/plant.yaml by `python -m instr.build`.

| tag | loop | service | type | location | range | units | signal | io_type | plc_tag | plc_address | rio_slot_ch | jb | pid_sheet | loop_sheet | fail_states | hmi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| SE-101 | 101 | Belt speed sensing element (tachogenerator on tail pulley) | Tachogenerator | Plant mounted |  |  |  |  |  |  |  |  | CW-PID-001 | CW-LD-101 |  |  |
| ST-101 | 101 | Belt speed transmitter | Speed transmitter, 2-wire | Plant mounted | 0-1000 | mm/s | 4-20 mA | AI | I_SpeedRaw | %IW101 | S3 CH1 | JB-101 | CW-PID-001 | CW-LD-101 |  |  |
| SIC-101 | 101 | Belt speed controller, PI with feed-forward (FB_PID pidSpeed) | PLC function block | PLC function on HMI | 0-1000 | mm/s |  |  | pidSpeed |  |  |  | CW-PID-001 | CW-LD-101 |  | H_SpeedSp H_Speed H_Status:pid_enabled |
| SY-101 | 101 | Drive speed reference to VFD-101 | PLC analogue output | PLC function on HMI | 0-100 | % | 0-10 V | AO | Q_M1SpeedRef | %QW100 | S4 CH0 | CP-101 | CW-PID-001 | CW-LD-101 |  | H_SpeedRef |
| XY-102 | 102 | Conveyor drive run command to VFD-101 | PLC discrete output | PLC function on HMI |  |  | 24 VDC | DO | Q_M1Run | %QX100.0 | S2 CH0 | CP-101 | CW-PID-001 | CW-LD-102 | 1 = run; de-energised = stop |  |
| YS-102 | 102 | Conveyor drive running feedback (VFD-101 relay RO1) | Drive status contact | Inside panel |  |  | 24 VDC | DI | I_M1RunFb | %IX101.3 | S1 CH11 | CP-101 | CW-PID-001 | CW-LD-102 | 1 = running | H_Status:motor_running |
| ISH-102 | 102 | Conveyor motor overload relay (NC) | Overload relay auxiliary contact | Inside panel |  |  | 24 VDC | DI | I_M1OlOk | %IX101.4 | S1 CH12 | CP-101 | CW-PID-001 | CW-LD-102 | 1 = healthy (NC); 0 = tripped or wire break |  |
| WE-201 | 201 | Load cell under weigh platform WP-201 | Strain gauge load cell | Plant mounted |  |  |  |  |  |  |  |  | CW-PID-001 | CW-LD-201 |  |  |
| WT-201 | 201 | Weight transmitter | Load cell amplifier, 2-wire | Plant mounted | 0-2000 | g | 4-20 mA | AI | I_WeightRaw | %IW100 | S3 CH0 | JB-101 | CW-PID-001 | CW-LD-201 |  |  |
| WI-201 | 201 | Live weight indication | PLC display | PLC function on HMI | 0-2000 | g |  |  |  |  |  |  | CW-PID-001 | CW-LD-201 |  | H_Weight H_Status:weight_signal_fault |
| WY-201 | 201 | Accept / reject classification against the weight window | PLC logic (sequence step 50) | PLC function on HMI |  | g |  |  |  |  |  |  | CW-PID-001 | CW-LD-201 |  | H_WeightMin H_WeightMax H_LastWeight H_LastResult |
| YQI-201 | 201 | Item counters, total / accepted / rejected (CTU) | PLC counters | PLC function on HMI |  |  |  |  |  |  |  |  | CW-PID-001 | CW-LD-201 |  | H_CntTotal H_CntPass H_CntReject |
| YS-301 | 301 | Photo-eye at infeed | Photo-eye, PNP | Plant mounted |  |  | 24 VDC | DI | I_PeInfeed | %IX100.6 | S1 CH6 | JB-102 | CW-PID-001 | CW-LD-301 | 1 = beam blocked |  |
| YS-302 | 302 | Photo-eye at weigh platform | Photo-eye, PNP | Plant mounted |  |  | 24 VDC | DI | I_PeScan | %IX100.7 | S1 CH7 | JB-102 | CW-PID-001 | CW-LD-302 | 1 = beam blocked |  |
| YS-303 | 303 | Photo-eye at pusher | Photo-eye, PNP | Plant mounted |  |  | 24 VDC | DI | I_PeDivert | %IX101.0 | S1 CH8 | JB-102 | CW-PID-001 | CW-LD-303 | 1 = beam blocked |  |
| YS-304 | 304 | Photo-eye at belt end | Photo-eye, PNP | Plant mounted |  |  | 24 VDC | DI | I_PeExit | %IX101.1 | S1 CH9 | JB-102 | CW-PID-001 | CW-LD-304 | 1 = beam blocked |  |
| YS-305 | 305 | Reject chute confirm sensor | Photo-eye, PNP | Plant mounted |  |  | 24 VDC | DI | I_PeReject | %IX101.2 | S1 CH10 | JB-103 | CW-PID-002 | CW-LD-305 | 1 = item passing |  |
| XV-401 | 401 | Pusher 3/2 solenoid valve, spring return | Solenoid valve 3/2, 24 VDC | Plant mounted |  |  | 24 VDC | DO | Q_DivExtend | %QX100.1 | S2 CH1 | JB-103 | CW-PID-002 | CW-LD-401 | Fail FC 1 = extend; de-energised = port P closed, cylinder vented, spring retracts | H_Status:pusher_extended |
| ZSH-401 | 401 | Pusher extended reed switch | Reed switch, PNP | Plant mounted |  |  | 24 VDC | DI | I_DivExtended | %IX101.5 | S1 CH13 | JB-103 | CW-PID-002 | CW-LD-401 | 1 = extended |  |
| ZSL-401 | 401 | Pusher retracted reed switch | Reed switch, PNP | Plant mounted |  |  | 24 VDC | DI | I_DivRetracted | %IX101.6 | S1 CH14 | JB-103 | CW-PID-002 | CW-LD-401 | 1 = retracted |  |
| PCV-402 | 402 | Instrument air filter regulator, self-acting | Filter regulator | Plant mounted |  |  |  |  |  |  |  |  | CW-PID-002 |  |  |  |
| PI-402 | 402 | Regulated air pressure gauge | Pressure gauge | Plant mounted |  | bar(g) |  |  |  |  |  |  | CW-PID-002 |  |  |  |
| PSL-403 | 403 | Air pressure switch low | Pressure switch | Plant mounted |  |  | 24 VDC | DI | I_AirOk | %IX100.5 | S1 CH5 | JB-103 | CW-PID-002 | CW-LD-403 | 1 = pressure healthy; 0 = low or wire break |  |
| HS-501 | 501 | Emergency stop push button (hardwired to SR-501, no PLC input) | Mushroom head push button, 2 NC | Local station, accessible |  |  |  |  |  |  |  |  | CW-PID-003 | CW-LD-501 |  |  |
| XS-501 | 501 | Safety relay SR-501 status contact (X = safety relay status) | Safety relay auxiliary contact | Inside panel |  |  | 24 VDC | DI | I_EStopOk | %IX100.2 | S1 CH2 | CP-101 | CW-PID-003 | CW-LD-501 | 1 = E-stop chain healthy | H_Status:estop_latched |
| ZS-502 | 502 | Guard door interlock switch | Coded safety switch, status contact | Plant mounted |  |  | 24 VDC | DI | I_GuardClosed | %IX100.4 | S1 CH4 | JB-102 | CW-PID-003 | CW-LD-502 | 1 = guard closed |  |
| HS-503 | 503 | Start push button (NO) | Push button, green | Local station, accessible |  |  | 24 VDC | DI | I_PbStart | %IX100.0 | S1 CH0 | LCS-501 | CW-PID-003 | CW-LD-503 | 1 = pressed |  |
| HS-504 | 504 | Stop push button (NC) | Push button, red | Local station, accessible |  |  | 24 VDC | DI | I_PbStop | %IX100.1 | S1 CH1 | LCS-501 | CW-PID-003 | CW-LD-504 | 1 = released (NC); 0 = pressed or wire break |  |
| HS-505 | 505 | Reset push button (NO) | Push button, blue | Local station, accessible |  |  | 24 VDC | DI | I_PbReset | %IX100.3 | S1 CH3 | LCS-501 | CW-PID-003 | CW-LD-505 | 1 = pressed |  |
| YL-506G | 506 | Stack light green, running | Stack light module | Local station, accessible |  |  | 24 VDC | DO | Q_LampGreen | %QX100.3 | S2 CH3 | LCS-501 | CW-PID-003 | CW-LD-506 |  | H_Status:lamp_green |
| YL-506A | 506 | Stack light amber, alarm | Stack light module | Local station, accessible |  |  | 24 VDC | DO | Q_LampAmber | %QX100.4 | S2 CH4 | LCS-501 | CW-PID-003 | CW-LD-506 |  | H_Status:lamp_amber |
| YL-506R | 506 | Stack light red, trip | Stack light module | Local station, accessible |  |  | 24 VDC | DO | Q_LampRed | %QX100.5 | S2 CH5 | LCS-501 | CW-PID-003 | CW-LD-506 |  | H_Status:lamp_red |
| XA-507 | 507 | Horn, start-up warning and trip alarm (X = horn) | Horn, 24 VDC | Local station, accessible |  |  | 24 VDC | DO | Q_Horn | %QX100.6 | S2 CH6 | LCS-501 | CW-PID-003 | CW-LD-507 |  | H_Status:horn |
| HS-510 | 510 | HMI operator commands (start, stop, cycle stop, reset, ack, mode, jog) | HMI command words | PLC function on HMI |  |  |  |  |  |  |  |  | CW-PID-003 |  |  | H_Cmd H_StopCmd H_Jog H_AckMask H_Mode |
| XY-601 | 601 | Feeder release solenoid (one item per pulse) | Solenoid, 24 VDC | Plant mounted |  |  | 24 VDC | DO | Q_FeederRel | %QX100.2 | S2 CH2 | JB-102 | CW-PID-001 | CW-LD-601 | 1 = release pulse; de-energised = hold |  |
