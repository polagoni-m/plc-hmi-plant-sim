# I/O list

Wired points of RIO-901, from the instrument index.

| plc_address | plc_tag | io_type | rio_slot | rio_ch | card_terms | tag | service | signal | range_or_state | marshalling | jb_terms | multicore_pair | branch_cable | loop_sheet |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| %IX100.0 | I_PbStart | DI | 1 | 0 | +24V DI/1 | HS-503 | Start push button (NO) | 24 VDC | 1 = pressed | MC-901:X-DI:1/2 | LCS-501:X1:1/2 | MC-LCS501-D PR1 | C-HS503 | CW-LD-503 |
| %IX100.1 | I_PbStop | DI | 1 | 1 | +24V DI/2 | HS-504 | Stop push button (NC) | 24 VDC | 1 = released (NC); 0 = pressed or wire break | MC-901:X-DI:3/4 | LCS-501:X1:3/4 | MC-LCS501-D PR2 | C-HS504 | CW-LD-504 |
| %IX100.2 | I_EStopOk | DI | 1 | 2 | +24V DI/3 | XS-501 | Safety relay SR-501 status contact (X = safety relay status) | 24 VDC | 1 = E-stop chain healthy | MC-901:X-DI:5/6 | CP-101:X1:7/8 | MC-CP101-D PR4 | C-XS501 | CW-LD-501 |
| %IX100.3 | I_PbReset | DI | 1 | 3 | +24V DI/4 | HS-505 | Reset push button (NO) | 24 VDC | 1 = pressed | MC-901:X-DI:7/8 | LCS-501:X1:5/6 | MC-LCS501-D PR3 | C-HS505 | CW-LD-505 |
| %IX100.4 | I_GuardClosed | DI | 1 | 4 | +24V DI/5 | ZS-502 | Guard door interlock switch | 24 VDC | 1 = guard closed | MC-901:X-DI:9/10 | JB-102:X1:9/10 | MC-JB102-D PR5 | C-ZS502 | CW-LD-502 |
| %IX100.5 | I_AirOk | DI | 1 | 5 | +24V DI/6 | PSL-403 | Air pressure switch low | 24 VDC | 1 = pressure healthy; 0 = low or wire break | MC-901:X-DI:11/12 | JB-103:X1:9/10 | MC-JB103-D PR5 | C-PSL403 | CW-LD-403 |
| %IX100.6 | I_PeInfeed | DI | 1 | 6 | +24V DI/7 | YS-301 | Photo-eye at infeed | 24 VDC | 1 = beam blocked | MC-901:X-DI:13/14 | JB-102:X1:1/2 | MC-JB102-D PR1 | C-YS301 | CW-LD-301 |
| %IX100.7 | I_PeScan | DI | 1 | 7 | +24V DI/8 | YS-302 | Photo-eye at weigh platform | 24 VDC | 1 = beam blocked | MC-901:X-DI:15/16 | JB-102:X1:3/4 | MC-JB102-D PR2 | C-YS302 | CW-LD-302 |
| %IX101.0 | I_PeDivert | DI | 1 | 8 | +24V DI/9 | YS-303 | Photo-eye at pusher | 24 VDC | 1 = beam blocked | MC-901:X-DI:17/18 | JB-102:X1:5/6 | MC-JB102-D PR3 | C-YS303 | CW-LD-303 |
| %IX101.1 | I_PeExit | DI | 1 | 9 | +24V DI/10 | YS-304 | Photo-eye at belt end | 24 VDC | 1 = beam blocked | MC-901:X-DI:19/20 | JB-102:X1:7/8 | MC-JB102-D PR4 | C-YS304 | CW-LD-304 |
| %IX101.2 | I_PeReject | DI | 1 | 10 | +24V DI/11 | YS-305 | Reject chute confirm sensor | 24 VDC | 1 = item passing | MC-901:X-DI:21/22 | JB-103:X1:7/8 | MC-JB103-D PR4 | C-YS305 | CW-LD-305 |
| %IX101.3 | I_M1RunFb | DI | 1 | 11 | +24V DI/12 | YS-102 | Conveyor drive running feedback (VFD-101 relay RO1) | 24 VDC | 1 = running | MC-901:X-DI:23/24 | CP-101:X1:3/4 | MC-CP101-D PR2 | C-YS102 | CW-LD-102 |
| %IX101.4 | I_M1OlOk | DI | 1 | 12 | +24V DI/13 | ISH-102 | Conveyor motor overload relay (NC) | 24 VDC | 1 = healthy (NC); 0 = tripped or wire break | MC-901:X-DI:25/26 | CP-101:X1:5/6 | MC-CP101-D PR3 | C-ISH102 | CW-LD-102 |
| %IX101.5 | I_DivExtended | DI | 1 | 13 | +24V DI/14 | ZSH-401 | Pusher extended reed switch | 24 VDC | 1 = extended | MC-901:X-DI:27/28 | JB-103:X1:3/4 | MC-JB103-D PR2 | C-ZSH401 | CW-LD-401 |
| %IX101.6 | I_DivRetracted | DI | 1 | 14 | +24V DI/15 | ZSL-401 | Pusher retracted reed switch | 24 VDC | 1 = retracted | MC-901:X-DI:29/30 | JB-103:X1:5/6 | MC-JB103-D PR3 | C-ZSL401 | CW-LD-401 |
| %QX100.0 | Q_M1Run | DO | 2 | 0 | 1/0V DO | XY-102 | Conveyor drive run command to VFD-101 | 24 VDC | 1 = run; de-energised = stop | MC-901:X-DO:1/2 | CP-101:X1:1/2 | MC-CP101-D PR1 | C-XY102 | CW-LD-102 |
| %QX100.1 | Q_DivExtend | DO | 2 | 1 | 2/0V DO | XV-401 | Pusher 3/2 solenoid valve, spring return | 24 VDC | 1 = extend; de-energised = port P closed, cylinder vented, spring retracts | MC-901:X-DO:3/4 | JB-103:X1:1/2 | MC-JB103-D PR1 | C-XV401 | CW-LD-401 |
| %QX100.2 | Q_FeederRel | DO | 2 | 2 | 3/0V DO | XY-601 | Feeder release solenoid (one item per pulse) | 24 VDC | 1 = release pulse; de-energised = hold | MC-901:X-DO:5/6 | JB-102:X1:11/12 | MC-JB102-D PR6 | C-XY601 | CW-LD-601 |
| %QX100.3 | Q_LampGreen | DO | 2 | 3 | 4/0V DO | YL-506G | Stack light green, running | 24 VDC |  | MC-901:X-DO:7/8 | LCS-501:X1:7/8 | MC-LCS501-D PR4 | C-YL506G | CW-LD-506 |
| %QX100.4 | Q_LampAmber | DO | 2 | 4 | 5/0V DO | YL-506A | Stack light amber, alarm | 24 VDC |  | MC-901:X-DO:9/10 | LCS-501:X1:9/10 | MC-LCS501-D PR5 | C-YL506A | CW-LD-506 |
| %QX100.5 | Q_LampRed | DO | 2 | 5 | 6/0V DO | YL-506R | Stack light red, trip | 24 VDC |  | MC-901:X-DO:11/12 | LCS-501:X1:11/12 | MC-LCS501-D PR6 | C-YL506R | CW-LD-506 |
| %QX100.6 | Q_Horn | DO | 2 | 6 | 7/0V DO | XA-507 | Horn, start-up warning and trip alarm (X = horn) | 24 VDC |  | MC-901:X-DO:13/14 | LCS-501:X1:13/14 | MC-LCS501-D PR7 | C-XA507 | CW-LD-507 |
| %IW100 | I_WeightRaw | AI | 3 | 0 | 1/2 | WT-201 | Weight transmitter | 4-20 mA | 0-2000 g | MC-901:X-AI:1/2 | JB-101:X2:3/4 | MC-JB101-A PR2 | C-WT201 | CW-LD-201 |
| %IW101 | I_SpeedRaw | AI | 3 | 1 | 3/4 | ST-101 | Belt speed transmitter | 4-20 mA | 0-1000 mm/s | MC-901:X-AI:3/4 | JB-101:X2:1/2 | MC-JB101-A PR1 | C-ST101 | CW-LD-101 |
| %QW100 | Q_M1SpeedRef | AO | 4 | 0 | 1/2 | SY-101 | Drive speed reference to VFD-101 | 0-10 V | 0-100 % | MC-901:X-AO:1/2 | CP-101:X2:1/2 | MC-CP101-A PR1 | C-SY101 | CW-LD-101 |

## Remote I/O node registers (not wired to an instrument)

| plc_address | plc_tag | table | index | desc |
|---|---|---|---|---|
| %IW103 | I_IoHeartbeat | ir | 3 | RIO-901 heartbeat counter, watched by tonIoWd (IO_COMM alarm) |
| %IW102 | I_LoopIn | ir | 2 | Latency test word written by the test bench |
| %QW101 | Q_LoopOut | hr | 1 | Latency test word echoed by the PLC |
