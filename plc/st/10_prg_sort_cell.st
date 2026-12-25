(* ==========================================================================
   File    : 10_prg_sort_cell.st
   Content : PRG_SortCell - main program of the checkweigher / reject cell

   Process
   -------
   A feeder releases one item at a time onto a belt conveyor (M1). The item
   passes a weigh platform (load cell + photo-eye PE_SCAN). Items inside the
   accept window [WeightMin, WeightMax] run off the end of the belt (PE_EXIT);
   items outside the window are pushed into a reject chute by a pneumatic
   pusher at PE_DIVERT, and the chute sensor PE_REJECT confirms the reject.

     feeder   PE_INFEED     PE_SCAN        PE_DIVERT        PE_EXIT
       |  -->    |    -->  [ scale ]  -->  [pusher]   -->     |  --> accept
                                               |
                                               v  reject chute (PE_REJECT)

   Program layout (one section per block, executed top to bottom each scan)
     1. input conditioning     analog scaling, edges, command decode
     2. alarms                 FB_Alarm instances, trip summary
     3. mode handling          auto / manual
     4. interlocks             permissives for start / run / divert
     5. sequence               CASE step machine (auto mode)
     6. manual functions       jog, manual divert, feed one
     7. devices                drive, diverter, speed PID
     8. counters, lamps, horn
     9. outputs and HMI status words, diagnostics

   I/O
   ---
   Field I/O is a remote I/O node (the plant simulator) polled by the OpenPLC
   Modbus master, so it appears at %IX100.0 / %QX100.0 / %IW100 / %QW100.
   HMI tags are %MW words served by the OpenPLC Modbus slave
   (holding register 1024 + n = %MWn). See docs/io_map.md.

   Reject take-away
   ----------------
   The reject take-away conveyor M2 and the reject bin are controlled by
   PRG_Takeaway, a ladder (LD) program in the same task (plc/ld/plc.xml).
   Inputs both programs read and the signals they exchange are globals,
   declared in 99_config.st (VAR_EXTERNAL here). This program starts M2
   first and waits for its run feedback before the belt moves, includes
   "take-away ready" in the start permissive, trips on a take-away fault
   and cycle-stops when the bin is full.
   ========================================================================== *)
PROGRAM PRG_SortCell
  VAR
    (* ------------------------------------------------ remote I/O: inputs *)
    I_PbStart      AT %IX100.0 : BOOL;  (* start push button, NO              *)
    I_PbStop       AT %IX100.1 : BOOL;  (* stop push button, NC (TRUE = released) *)
    I_PbReset      AT %IX100.3 : BOOL;  (* reset push button, NO              *)
    I_AirOk        AT %IX100.5 : BOOL;  (* air pressure switch                *)
    I_PeInfeed     AT %IX100.6 : BOOL;  (* photo-eyes: TRUE = beam blocked    *)
    I_PeScan       AT %IX100.7 : BOOL;
    I_PeDivert     AT %IX101.0 : BOOL;
    I_PeExit       AT %IX101.1 : BOOL;
    I_M1RunFb      AT %IX101.3 : BOOL;  (* drive running feedback            *)
    I_M1OlOk       AT %IX101.4 : BOOL;  (* overload relay NC, TRUE = healthy  *)
    I_DivExtended  AT %IX101.5 : BOOL;  (* pusher extended reed switch        *)
    I_DivRetracted AT %IX101.6 : BOOL;  (* pusher retracted reed switch       *)
    I_WeightRaw    AT %IW100   : INT;   (* load cell, uA, 4..20 mA = 0..2000 g    *)
    I_SpeedRaw     AT %IW101   : INT;   (* tachometer, uA, 4..20 mA = 0..1000 mm/s *)
    I_LoopIn       AT %IW102   : INT;   (* latency test word (echoed)         *)
    I_IoHeartbeat  AT %IW103   : INT;   (* remote I/O adapter heartbeat       *)

    (* ----------------------------------------------- remote I/O: outputs *)
    Q_M1Run        AT %QX100.0 : BOOL;  (* drive run command                  *)
    Q_DivExtend    AT %QX100.1 : BOOL;  (* pusher solenoid                    *)
    Q_FeederRel    AT %QX100.2 : BOOL;  (* feeder release (rising edge)       *)
    Q_LampGreen    AT %QX100.3 : BOOL;
    Q_LampAmber    AT %QX100.4 : BOOL;
    Q_LampRed      AT %QX100.5 : BOOL;
    Q_Horn         AT %QX100.6 : BOOL;
    Q_M1SpeedRef   AT %QW100   : INT;   (* VFD reference, mV, 0..10000 = 0..100 % *)
    Q_LoopOut      AT %QW101   : INT;   (* latency test word (echo)           *)

    (* ------------------------------------------- HMI interface: commands *)
    H_Cmd          AT %MW0  : WORD;     (* one-shot commands, cleared by PLC  *)
    H_Jog          AT %MW1  : WORD;     (* hold-to-run bits, refreshed by HMI *)
    H_SpeedSp      AT %MW2  : INT;      (* belt speed setpoint, mm/s          *)
    H_WeightMin    AT %MW3  : INT;      (* accept window low, g               *)
    H_WeightMax    AT %MW4  : INT;      (* accept window high, g              *)
    H_AckMask      AT %MW5  : WORD;     (* per-alarm acknowledge, cleared by PLC *)
    H_StopCmd      AT %MW6  : WORD;     (* stop, any value <> 0, cleared by PLC *)

    (* --------------------------------------------- HMI interface: status *)
    H_Step         AT %MW10 : INT;      (* sequence step                      *)
    H_Status       AT %MW11 : WORD;     (* status bits                        *)
    H_AlmActive    AT %MW12 : WORD;     (* alarm active bits                  *)
    H_AlmUnack     AT %MW13 : WORD;     (* alarm unacknowledged bits          *)
    H_CntTotal     AT %MW14 : INT;
    H_CntPass      AT %MW15 : INT;
    H_CntReject    AT %MW16 : INT;
    H_Weight       AT %MW17 : INT;      (* live weight, g                     *)
    H_LastWeight   AT %MW18 : INT;      (* weight of last classified item, g  *)
    H_Speed        AT %MW19 : INT;      (* belt speed, mm/s                   *)
    H_SpeedRef     AT %MW20 : INT;      (* speed reference, 0.01 %            *)
    H_Permissive   AT %MW21 : WORD;     (* start permissive bits              *)
    H_JamZone      AT %MW22 : INT;      (* 1 infeed, 2 scan, 3 divert, 4 exit *)
    H_PeFaultId    AT %MW23 : INT;      (* 1 infeed, 2 scan, 3 divert, 4 exit *)
    H_LastResult   AT %MW24 : INT;      (* 0 none, 1 accepted, 2 rejected     *)
    H_Mode         AT %MW25 : INT;      (* 1 auto, 2 manual                   *)
    H_TkStatus     AT %MW35 : WORD;     (* reject take-away status bits       *)

    (* ------------------------------------------------------ diagnostics *)
    H_ScanCount    AT %MW30 : UINT;     (* +1 per scan, wraps                 *)
    H_ExecLastUs   AT %MW31 : UINT;     (* last scan execution time, us       *)
    H_ExecMaxUs    AT %MW32 : UINT;     (* max since stats reset, us          *)
    H_LatLastUs    AT %MW33 : UINT;     (* last task wake-up latency, us      *)
    H_LatMaxUs     AT %MW34 : UINT;     (* max since stats reset, us          *)
    S_CycleUs      AT %ML1028 : LINT;   (* OpenPLC special: cycle time, us    *)
    S_SleepLatUs   AT %ML1029 : LINT;   (* OpenPLC special: sleep latency, us *)
  END_VAR

  VAR_EXTERNAL
    (* field inputs read by both programs (located globals, 99_config.st) *)
    I_EStopOk      : BOOL;              (* %IX100.2 safety relay: E-stop chain healthy *)
    I_GuardClosed  : BOOL;              (* %IX100.4 guard door switch          *)
    I_PeReject     : BOOL;              (* %IX101.2 reject chute confirm       *)
    H_BinCap       : INT;               (* %MW37 reject bin capacity, items    *)
    (* to the ladder program PRG_Takeaway *)
    G_LineRun      : BOOL;              (* sequence wants the line (steps 5..80) *)
    G_ResetReq     : BOOL;              (* reset request, one scan            *)
    G_ResetCnt     : BOOL;              (* HMI reset counters, one scan       *)
    (* from the ladder program *)
    G_TkPerm       : BOOL;              (* take-away permissive chain made    *)
    G_TkReady      : BOOL;              (* permissive and bin not full        *)
    G_TkRunning    : BOOL;              (* M2 commanded and running           *)
    G_TkFault      : BOOL;              (* latched take-away fault            *)
    G_BinFull      : BOOL;              (* reject bin full                    *)
  END_VAR

  VAR CONSTANT
    TS_TASK        : REAL := 0.01;      (* task interval, s (see 99_config.st) *)
    T_JAM_BLOCKED  : TIME := T#1500ms;  (* a photo-eye blocked longer = jam    *)
    T_TRAVEL       : TIME := T#4s;      (* max travel time between photo-eyes *)
    T_PURGE        : TIME := T#4s;      (* min. belt run-out after a (re)start *)
    PURGE_DIST     : REAL := 1.1;       (* m of belt travel the purge needs:
                                           feed point to PE_DIVERT is 0.95 m  *)
    T_RUNOUT       : TIME := T#1s;      (* cycle stop: run-out after last item *)
    T_PRESTART     : TIME := T#1s;      (* start-up warning horn               *)
    T_FEED_PULSE   : TIME := T#300ms;
    T_FEED_WAIT    : TIME := T#3s;      (* no item at infeed after release     *)
    T_REJECT_CONF  : TIME := T#1500ms;  (* reject chute must confirm           *)
    T_WEIGH_SETTLE : TIME := T#50ms;    (* ignore load cell right after entry  *)
    T_IO_WATCHDOG  : TIME := T#500ms;
    TRIP_MASK      : WORD := 16#4F3F;   (* alarms that stop the cell           *)
    JOG_SPEED_PCT  : REAL := 30.0;
  END_VAR

  VAR
    (* ------------------------------------------------ conditioned inputs *)
    aiWeight   : FB_ScaleAI;
    aiSpeed    : FB_ScaleAI;
    rtStartPb  : R_TRIG;
    rtResetPb  : R_TRIG;
    rtPeScan   : R_TRIG;
    ftPeScan   : F_TRIG;
    rtPeDivert : R_TRIG;
    ftPeExit   : F_TRIG;
    rtPeInfeed : R_TRIG;

    CmdStart, CmdStop, CmdCycleStop, CmdReset, CmdAckAll : BOOL;
    CmdAuto, CmdManual, CmdResetCnt, CmdDivToggle, CmdResetStats, CmdFeedOne : BOOL;
    StartReq, StopReq, ResetReq : BOOL;

    (* ------------------------------------------------------- alarms *)
    almEStop      : FB_Alarm;   (* bit 0  *)
    almGuard      : FB_Alarm;   (* bit 1  *)
    almOverload   : FB_Alarm;   (* bit 2  *)
    almDriveFb    : FB_Alarm;   (* bit 3  *)
    almJam        : FB_Alarm;   (* bit 4  *)
    almPeFault    : FB_Alarm;   (* bit 5  *)
    almWeightSig  : FB_Alarm;   (* bit 6  *)
    almSpeedSig   : FB_Alarm;   (* bit 7  *)
    almDiverter   : FB_Alarm;   (* bit 8  *)
    almAirLow     : FB_Alarm;   (* bit 9  *)
    almRejectConf : FB_Alarm;   (* bit 10 *)
    almIoComm     : FB_Alarm;   (* bit 11 *)
    almSpeedDev   : FB_Alarm;   (* bit 12 *)
    almNoProduct  : FB_Alarm;   (* bit 13 *)
    almTakeaway   : FB_Alarm;   (* bit 14 *)
    almBinFull    : FB_Alarm;   (* bit 15 *)
    AlmActive, AlmUnack : WORD;
    TripActive, WarnActive, UnackTrip : BOOL;

    (* detection events feeding the alarms *)
    JamEvent, PeFaultEvent, RejectConfEvent, NoProductEvent : BOOL;
    tonJamInfeed : TON;
    tonJamScan   : TON;
    tonJamDivert : TON;
    tonJamExit   : TON;
    tonPeStuck : TON;
    tonTkLost  : TON;   (* take-away stopped while the line runs *)
    TkLost     : BOOL;

    (* I/O watchdog *)
    HbPrev  : INT;
    tonIoWd : TON;
    IoOk    : BOOL;

    (* ---------------------------------------------------- interlocks *)
    RunPermissive, StartPermissive, DivPermissive : BOOL;
    ManPermissive : BOOL;            (* manual motion may be commanded       *)

    (* ---------------------------------------------------------- mode *)
    AutoMode : BOOL := TRUE;

    (* ------------------------------------------------------ sequence *)
    SeqStep     : INT := 0;
    SeqStepPrev : INT := 0;
    tonStep    : TON;                (* time in current step (ET)            *)
    CycleStop  : BOOL;
    ItemReject : BOOL;
    RejectSeen : BOOL;
    WeightSum  : REAL;
    WeightN    : INT;
    ItemWeight : REAL;
    SeqRunReq, SeqExtendReq, SeqFeed : BOOL;
    PurgeDivert : BOOL;
    PurgeDist   : REAL;              (* belt travel since the purge began, m *)
    CountPass, CountReject : BOOL;

    (* ------------------------------------------------ manual functions *)
    tofJog     : TOF;
    JogActive  : BOOL;
    JogInhibit : BOOL;               (* jog button must be released first   *)
    ManDivert  : BOOL;
    ManFeed    : BOOL;
    tpFeedOne  : TP;

    (* ------------------------------------------------------- devices *)
    drvM1      : FB_Drive;
    divPusher  : FB_Diverter;
    pidSpeed   : FB_PID;
    SpeedSp    : REAL;
    SpeedFf    : REAL;
    SpeedRefPct : REAL;
    tonSpeedDev : TON;

    (* ------------------------------------------- counters, lamps, horn *)
    ctuTotal  : CTU;   (* note: matiec cannot declare several FB instances
                          in one line, so they are declared one by one *)
    ctuPass   : CTU;
    ctuReject : CTU;
    flash : FB_Flasher;
    Horn  : BOOL;

    (* -------------------------------------------------------- misc *)
    FirstScan : BOOL := TRUE;
    Status, Perm : WORD;
    ExecUs, LatUs : UINT;
  END_VAR

  (* ======================================================================
     0. FIRST SCAN - default HMI setpoints (memory words start at 0)
     ====================================================================== *)
  IF FirstScan THEN
    IF H_SpeedSp <= 0 THEN H_SpeedSp := 500; END_IF;
    IF H_WeightMin <= 0 THEN H_WeightMin := 450; END_IF;
    IF H_WeightMax <= 0 THEN H_WeightMax := 550; END_IF;
    IF H_BinCap <= 0 THEN H_BinCap := 40; END_IF;
    FirstScan := FALSE;
  END_IF;

  (* ======================================================================
     1. INPUT CONDITIONING
     ====================================================================== *)
  aiWeight(Raw := I_WeightRaw, EuMin := 0.0, EuMax := 2000.0, FaultDelay := T#100ms);
  aiSpeed(Raw := I_SpeedRaw, EuMin := 0.0, EuMax := 1000.0, FaultDelay := T#100ms);

  rtStartPb(CLK := I_PbStart);
  rtResetPb(CLK := I_PbReset);
  rtPeScan(CLK := I_PeScan);
  ftPeScan(CLK := I_PeScan);
  rtPeDivert(CLK := I_PeDivert);
  ftPeExit(CLK := I_PeExit);
  rtPeInfeed(CLK := I_PeInfeed);

  (* HMI one-shot commands. The runtime holds its buffer lock for the whole
     scan, so reading and clearing H_Cmd here cannot lose a Modbus write.
     Two clients that write H_Cmd between the same two scans overwrite each
     other: the last write counts, also over the stop bit in H_Cmd. Stop
     therefore has a word of its own, H_StopCmd. No client writes anything
     but a stop there, so a stop sent there is not overwritten. *)
  CmdStart      := F_GetBit(H_Cmd, 0);
  CmdStop       := F_GetBit(H_Cmd, 1) OR (H_StopCmd <> WORD#0);
  CmdCycleStop  := F_GetBit(H_Cmd, 2);
  CmdReset      := F_GetBit(H_Cmd, 3);
  CmdAckAll     := F_GetBit(H_Cmd, 4);
  CmdAuto       := F_GetBit(H_Cmd, 5);
  CmdManual     := F_GetBit(H_Cmd, 6);
  CmdResetCnt   := F_GetBit(H_Cmd, 7);
  CmdDivToggle  := F_GetBit(H_Cmd, 8);
  CmdResetStats := F_GetBit(H_Cmd, 9);
  CmdFeedOne    := F_GetBit(H_Cmd, 10);
  H_Cmd := WORD#0;
  H_StopCmd := WORD#0;

  (* field and HMI requests are OR-ed; the stop PB is NC, so a broken wire
     also reads as "stop pressed" (fail-safe). Stop wins over a start that
     arrives in the same scan. *)
  StopReq  := (NOT I_PbStop) OR CmdStop;
  StartReq := (rtStartPb.Q OR CmdStart) AND NOT StopReq;
  ResetReq := rtResetPb.Q OR CmdReset;
  G_ResetReq := ResetReq;
  G_ResetCnt := CmdResetCnt;
  IF H_BinCap < 1 THEN H_BinCap := 1; END_IF;

  (* remote I/O watchdog: the adapter heartbeat must change at least every
     T_IO_WATCHDOG, otherwise the input image is stale *)
  tonIoWd(IN := (I_IoHeartbeat = HbPrev), PT := T_IO_WATCHDOG);
  HbPrev := I_IoHeartbeat;
  IoOk := NOT tonIoWd.Q;

  (* ======================================================================
     2. ALARMS
     ====================================================================== *)
  (* jam: a photo-eye blocked for too long while the belt runs *)
  tonJamInfeed(IN := I_PeInfeed AND drvM1.Running, PT := T_JAM_BLOCKED);
  tonJamScan  (IN := I_PeScan   AND drvM1.Running, PT := T_JAM_BLOCKED);
  tonJamDivert(IN := I_PeDivert AND drvM1.Running, PT := T_JAM_BLOCKED);
  tonJamExit  (IN := I_PeExit   AND drvM1.Running, PT := T_JAM_BLOCKED);
  IF tonJamInfeed.Q THEN JamEvent := TRUE; H_JamZone := 1; END_IF;
  IF tonJamScan.Q   THEN JamEvent := TRUE; H_JamZone := 2; END_IF;
  IF tonJamDivert.Q THEN JamEvent := TRUE; H_JamZone := 3; END_IF;
  IF tonJamExit.Q   THEN JamEvent := TRUE; H_JamZone := 4; END_IF;

  (* stuck-on photo-eye: with single-item tracking the belt downstream of
     the infeed is known to be empty in steps 30/32, so a blocked eye there is
     a sensor fault (stuck-off eyes are caught by the sequence, see step 40/60) *)
  tonPeStuck(IN := ((SeqStep = 30) OR (SeqStep = 32))
                    AND (I_PeScan OR I_PeDivert OR I_PeExit), PT := T#500ms);
  IF tonPeStuck.Q THEN
    PeFaultEvent := TRUE;
    IF I_PeScan THEN H_PeFaultId := 2;
    ELSIF I_PeDivert THEN H_PeFaultId := 3;
    ELSE H_PeFaultId := 4;
    END_IF;
  END_IF;

  almEStop     (Cond := NOT I_EStopOk,      Latching := TRUE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 0),  Reset := ResetReq);
  almGuard     (Cond := NOT I_GuardClosed,  Latching := TRUE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 1),  Reset := ResetReq);
  almOverload  (Cond := NOT I_M1OlOk,       Latching := TRUE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 2),  Reset := ResetReq);
  almDriveFb   (Cond := drvM1.FailToStart,  Latching := FALSE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 3),  Reset := ResetReq);
  almJam       (Cond := JamEvent,           Latching := TRUE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 4),  Reset := ResetReq);
  almPeFault   (Cond := PeFaultEvent,       Latching := TRUE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 5),  Reset := ResetReq);
  almWeightSig (Cond := aiWeight.Fault,     Latching := FALSE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 6),  Reset := ResetReq);
  almSpeedSig  (Cond := aiSpeed.Fault,      Latching := FALSE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 7),  Reset := ResetReq);
  almDiverter  (Cond := divPusher.Fault,    Latching := FALSE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 8),  Reset := ResetReq);
  almAirLow    (Cond := NOT I_AirOk,        Latching := TRUE, OnDelay := T#200ms,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 9),  Reset := ResetReq);
  almRejectConf(Cond := RejectConfEvent,    Latching := TRUE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 10), Reset := ResetReq);
  almIoComm    (Cond := NOT IoOk,           Latching := TRUE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 11), Reset := ResetReq);
  almSpeedDev  (Cond := tonSpeedDev.Q,      Latching := FALSE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 12), Reset := ResetReq);
  almNoProduct (Cond := NoProductEvent,     Latching := FALSE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 13), Reset := ResetReq);
  (* take-away: the ladder program latches its own faults (overload, no run
     feedback) and clears them on reset. M2 stopping while the belt runs, for
     example because the bin was pulled out, is latched here. The same
     applies in PRESTART when the take-away permissive breaks before M2 has
     proved running: the ladder only starts M2 on the rising edge of
     G_LineRun, so without this the sequence would wait in step 5 with the
     horn on. Both latches clear on the reset scan, so the alarm is
     non-latching (like the drive and diverter alarms) and still a trip. *)
  tonTkLost(IN := ((SeqStep >= 10) AND (SeqStep < 100) AND NOT G_TkRunning)
                  OR ((SeqStep = 5) AND NOT G_TkPerm),
            PT := T#200ms);
  IF tonTkLost.Q THEN
    TkLost := TRUE;
  ELSIF ResetReq THEN
    TkLost := FALSE;
  END_IF;
  almTakeaway  (Cond := G_TkFault OR TkLost, Latching := FALSE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 14), Reset := ResetReq);
  almBinFull   (Cond := G_BinFull,          Latching := FALSE,
                Ack := CmdAckAll OR F_GetBit(H_AckMask, 15), Reset := ResetReq);
  H_AckMask := WORD#0;

  (* detection events are pulses, set either above or by the sequence in the
     previous scan; the latching alarms remember them. Drive and diverter
     faults are latched inside their FBs, so those alarms are non-latching
     here (they still count as trips, see TRIP_MASK). *)
  JamEvent := FALSE;
  PeFaultEvent := FALSE;
  RejectConfEvent := FALSE;
  NoProductEvent := FALSE;
  IF ResetReq THEN
    H_JamZone := 0;
    H_PeFaultId := 0;
  END_IF;

  AlmActive := WORD#0;
  AlmActive := F_SetBit(AlmActive, 0,  almEStop.Active);
  AlmActive := F_SetBit(AlmActive, 1,  almGuard.Active);
  AlmActive := F_SetBit(AlmActive, 2,  almOverload.Active);
  AlmActive := F_SetBit(AlmActive, 3,  almDriveFb.Active);
  AlmActive := F_SetBit(AlmActive, 4,  almJam.Active);
  AlmActive := F_SetBit(AlmActive, 5,  almPeFault.Active);
  AlmActive := F_SetBit(AlmActive, 6,  almWeightSig.Active);
  AlmActive := F_SetBit(AlmActive, 7,  almSpeedSig.Active);
  AlmActive := F_SetBit(AlmActive, 8,  almDiverter.Active);
  AlmActive := F_SetBit(AlmActive, 9,  almAirLow.Active);
  AlmActive := F_SetBit(AlmActive, 10, almRejectConf.Active);
  AlmActive := F_SetBit(AlmActive, 11, almIoComm.Active);
  AlmActive := F_SetBit(AlmActive, 12, almSpeedDev.Active);
  AlmActive := F_SetBit(AlmActive, 13, almNoProduct.Active);
  AlmActive := F_SetBit(AlmActive, 14, almTakeaway.Active);
  AlmActive := F_SetBit(AlmActive, 15, almBinFull.Active);

  AlmUnack := WORD#0;
  AlmUnack := F_SetBit(AlmUnack, 0,  almEStop.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 1,  almGuard.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 2,  almOverload.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 3,  almDriveFb.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 4,  almJam.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 5,  almPeFault.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 6,  almWeightSig.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 7,  almSpeedSig.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 8,  almDiverter.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 9,  almAirLow.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 10, almRejectConf.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 11, almIoComm.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 12, almSpeedDev.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 13, almNoProduct.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 14, almTakeaway.Unacked);
  AlmUnack := F_SetBit(AlmUnack, 15, almBinFull.Unacked);

  TripActive := (AlmActive AND TRIP_MASK) <> WORD#0;
  WarnActive := (AlmActive AND NOT TRIP_MASK) <> WORD#0;
  UnackTrip  := (AlmUnack AND TRIP_MASK) <> WORD#0;

  (* ======================================================================
     3. MODE HANDLING - mode changes only while the cell is stopped
     ====================================================================== *)
  (* evaluated before the permissives so status words written in this scan
     agree with each other *)
  IF (SeqStep = 0) OR (SeqStep = 100) THEN
    IF CmdAuto THEN
      AutoMode := TRUE;
    ELSIF CmdManual THEN
      AutoMode := FALSE;
    END_IF;
  END_IF;

  (* ======================================================================
     4. INTERLOCKS (permissives)
     ====================================================================== *)
  (* conditions that must hold for the belt to run at all *)
  RunPermissive := I_EStopOk AND I_GuardClosed AND IoOk AND NOT TripActive;

  (* additional conditions for an auto start; G_TkReady comes from the
     ladder program: take-away permissive chain made and bin not full *)
  StartPermissive := RunPermissive AND AutoMode AND I_AirOk AND I_PbStop
                     AND NOT drvM1.Faulted AND NOT divPusher.Fault AND G_TkReady;

  (* the pusher needs air and must not move with the E-stop chain open *)
  DivPermissive := I_AirOk AND I_EStopOk AND IoOk AND NOT TripActive;

  Perm := WORD#0;
  Perm := F_SetBit(Perm, 0, I_EStopOk AND NOT almEStop.Active);
  Perm := F_SetBit(Perm, 1, I_GuardClosed);
  Perm := F_SetBit(Perm, 2, I_AirOk);
  Perm := F_SetBit(Perm, 3, NOT drvM1.Faulted);
  Perm := F_SetBit(Perm, 4, NOT TripActive);
  Perm := F_SetBit(Perm, 5, IoOk);
  Perm := F_SetBit(Perm, 6, AutoMode);
  Perm := F_SetBit(Perm, 7, I_PbStop);
  Perm := F_SetBit(Perm, 8, G_TkReady);
  H_Permissive := Perm;

  (* ======================================================================
     5. SEQUENCE (auto mode)

       0   STOPPED        idle, waiting for start
       5   PRESTART       start-up warning horn
       10  STARTING       drive on, wait for run feedback
       20  PURGE          run the belt empty, unknown items go to reject
       30  FEED_READY     belt downstream known empty, infeed clear
       32  FEED_RELEASE   pulse the feeder, wait for the item at PE_INFEED
       40  TO_SCAN        item travelling to the weigh platform
       50  WEIGH          sample load cell while PE_SCAN is blocked
       60  TO_DIVERT      item travelling to the pusher
       70  DIVERT_EXTEND  reject: pusher out
       72  DIVERT_RETRACT reject: pusher back, wait for chute confirm
       80  TO_EXIT        accept: wait for item to leave the belt
       100 FAULTED        trip alarm active, wait for reset
     ====================================================================== *)
  (* step timer: ET = time spent in the current step *)
  tonStep(IN := (SeqStep = SeqStepPrev), PT := T#1h);
  SeqStepPrev := SeqStep;

  SeqRunReq    := FALSE;
  SeqExtendReq := FALSE;
  SeqFeed      := FALSE;
  CountPass    := FALSE;
  CountReject  := FALSE;

  IF CmdCycleStop AND (SeqStep > 0) AND (SeqStep < 100) THEN
    CycleStop := TRUE;
  END_IF;
  (* a full reject bin ends the run with a cycle stop: the item on the belt
     is finished, no new item is fed *)
  IF G_BinFull AND (SeqStep > 0) AND (SeqStep < 100) THEN
    CycleStop := TRUE;
  END_IF;

  (* a trip puts every step, including STOPPED, into FAULTED; a stop
     request returns any running step to STOPPED *)
  IF TripActive AND (SeqStep <> 100) THEN
    SeqStep := 100;
  ELSIF StopReq AND (SeqStep <> 0) AND (SeqStep <> 100) THEN
    SeqStep := 0;
  END_IF;

  CASE SeqStep OF
    0: (* STOPPED *)
      CycleStop := FALSE;
      PurgeDivert := FALSE;
      IF StartReq AND StartPermissive THEN
        SeqStep := 5;
      END_IF;

    5: (* PRESTART - warn people near the conveyor before it moves. The
          ladder program starts the take-away M2 on G_LineRun; the belt may
          only move once M2 runs (downstream before upstream). If M2 does
          not prove running within 1 s the ladder latches a take-away fault
          and the trip ends this step. *)
      IF (tonStep.ET >= T_PRESTART) AND G_TkRunning THEN
        SeqStep := 10;
      END_IF;

    10: (* STARTING - FB_Drive raises FailToStart if no feedback *)
      SeqRunReq := TRUE;
      PurgeDist := 0.0;
      IF drvM1.Running THEN
        SeqStep := 20;
      END_IF;

    20: (* PURGE - items left on the belt after a stop are unverified *)
      SeqRunReq := TRUE;
      (* an item arriving at the pusher, or one already standing in front of
         it when the purge starts, is pushed off *)
      IF rtPeDivert.Q OR (I_PeDivert AND (tonStep.ET < T#100ms)) THEN
        PurgeDivert := TRUE;
      END_IF;
      IF divPusher.Extended THEN
        PurgeDivert := FALSE;
      END_IF;
      SeqExtendReq := PurgeDivert;
      (* the purge must move every item that can be on the belt past the
         pusher, so it is measured in belt travel, not only in time: at the
         lowest setpoint (200 mm/s) 4 s cover only about 0.75 m. Travel is
         integrated from the tachometer; with a bad tach signal it is
         estimated from 80 % of the setpoint (drive droop, conservative). *)
      IF aiSpeed.Fault THEN
        PurgeDist := PurgeDist + 0.8 * SpeedSp * TS_TASK / 1000.0;
      ELSE
        PurgeDist := PurgeDist + MAX(aiSpeed.Eu, 0.0) * TS_TASK / 1000.0;
      END_IF;
      IF (tonStep.ET >= T_PURGE) AND (PurgeDist >= PURGE_DIST)
         AND NOT PurgeDivert AND divPusher.Retracted THEN
        SeqStep := 30;
      END_IF;

    30: (* FEED_READY *)
      SeqRunReq := TRUE;
      IF CycleStop THEN
        (* run on until the last accepted item has dropped off the belt end
           (0.1 m past PE_EXIT, 0.5 s at the minimum speed) *)
        IF tonStep.ET >= T_RUNOUT THEN
          SeqStep := 0;
        END_IF;
      ELSIF (NOT I_PeInfeed) AND (NOT I_PeScan) AND (NOT I_PeDivert) AND (NOT I_PeExit) THEN
        ItemReject := FALSE;
        RejectSeen := FALSE;
        WeightSum := 0.0;
        WeightN := 0;
        SeqStep := 32;
      END_IF;

    32: (* FEED_RELEASE *)
      SeqRunReq := TRUE;
      SeqFeed := tonStep.ET < T_FEED_PULSE;
      IF rtPeInfeed.Q THEN
        SeqStep := 40;
      ELSIF I_PeScan THEN
        (* item reached the scale without passing the infeed eye *)
        PeFaultEvent := TRUE;
        H_PeFaultId := 1;
      ELSIF tonStep.ET >= T_FEED_WAIT THEN
        NoProductEvent := TRUE;        (* feeder empty - warn and retry *)
        SeqStep := 30;
      END_IF;

    40: (* TO_SCAN *)
      SeqRunReq := TRUE;
      IF rtPeScan.Q THEN
        SeqStep := 50;
      ELSIF I_PeDivert THEN
        (* stuck-off scan eye: item passed the scale unseen *)
        PeFaultEvent := TRUE;
        H_PeFaultId := 2;
      ELSIF tonStep.ET >= T_TRAVEL THEN
        JamEvent := TRUE;              (* item stopped between eyes *)
        H_JamZone := 1;
      END_IF;

    50: (* WEIGH - average the load cell once it has settled *)
      SeqRunReq := TRUE;
      IF I_PeScan AND (tonStep.ET >= T_WEIGH_SETTLE) AND NOT aiWeight.Bad THEN
        WeightSum := WeightSum + aiWeight.Eu;
        WeightN := WeightN + 1;
      END_IF;
      IF ftPeScan.Q THEN
        IF WeightN > 0 THEN
          ItemWeight := WeightSum / INT_TO_REAL(WeightN);
        ELSE
          ItemWeight := 0.0;
        END_IF;
        (* fail-safe classification: anything not positively verified as
           good (signal fault, no samples) is rejected *)
        ItemReject := aiWeight.Fault OR (WeightN = 0)
                      OR (ItemWeight < INT_TO_REAL(H_WeightMin))
                      OR (ItemWeight > INT_TO_REAL(H_WeightMax));
        SeqStep := 60;
      END_IF;

    60: (* TO_DIVERT *)
      SeqRunReq := TRUE;
      IF rtPeDivert.Q THEN
        IF ItemReject THEN
          SeqStep := 70;
        ELSE
          SeqStep := 80;
        END_IF;
      ELSIF I_PeExit THEN
        (* stuck-off divert eye *)
        PeFaultEvent := TRUE;
        H_PeFaultId := 3;
      ELSIF tonStep.ET >= T_TRAVEL THEN
        JamEvent := TRUE;
        H_JamZone := 3;
      END_IF;

    70: (* DIVERT_EXTEND *)
      SeqRunReq := TRUE;
      SeqExtendReq := TRUE;
      IF I_PeReject THEN RejectSeen := TRUE; END_IF;
      IF divPusher.Extended THEN
        SeqStep := 72;
      END_IF;

    72: (* DIVERT_RETRACT - wait for retract and chute confirmation *)
      SeqRunReq := TRUE;
      IF I_PeReject THEN RejectSeen := TRUE; END_IF;
      IF divPusher.Retracted AND RejectSeen THEN
        CountReject := TRUE;
        H_LastResult := 2;
        H_LastWeight := REAL_TO_INT(ItemWeight);  (* weight and result of the
                                                     last completed item *)
        SeqStep := 30;
      ELSIF tonStep.ET >= T_REJECT_CONF THEN
        RejectConfEvent := TRUE;
      END_IF;

    80: (* TO_EXIT *)
      SeqRunReq := TRUE;
      IF ftPeExit.Q THEN
        CountPass := TRUE;
        H_LastResult := 1;
        H_LastWeight := REAL_TO_INT(ItemWeight);
        SeqStep := 30;
      ELSIF tonStep.ET >= T_TRAVEL THEN
        JamEvent := TRUE;
        H_JamZone := 4;
      END_IF;

    100: (* FAULTED - outputs off until the trip is reset *)
      CycleStop := FALSE;
      PurgeDivert := FALSE;
      IF NOT TripActive THEN
        SeqStep := 0;
      END_IF;

  ELSE
    SeqStep := 100;
  END_CASE;

  (* line demand for the take-away (read by PRG_Takeaway in this scan) *)
  G_LineRun := (SeqStep >= 5) AND (SeqStep < 100);

  (* ======================================================================
     6. MANUAL FUNCTIONS (manual mode, cell stopped)
     ====================================================================== *)
  (* a stop request (stop PB pressed, its wire broken, or HMI stop) blocks
     every manual motion; these functions run in step 0, where the stop
     branch of the sequence has nothing to do *)
  ManPermissive := (NOT AutoMode) AND (SeqStep = 0) AND NOT StopReq;

  (* hold-to-run jog: the HMI rewrites the jog bit every 100 ms while the
     button is held; the TOF keeps the jog alive for 300 ms after the last
     write, so a lost HMI connection stops the belt *)
  tofJog(IN := F_GetBit(H_Jog, 0), PT := T#300ms);
  H_Jog := WORD#0;
  (* no start by itself: after a stop, a trip or time spent outside manual
     mode the jog button must be released before it can move the belt, so
     releasing the stop button, resetting the trip or selecting manual mode
     does not start the belt *)
  IF StopReq OR TripActive OR NOT ManPermissive THEN
    JogInhibit := TRUE;
  ELSIF NOT tofJog.Q THEN
    JogInhibit := FALSE;
  END_IF;
  JogActive := tofJog.Q AND ManPermissive AND NOT JogInhibit;

  (* a stop or a lost pusher permissive (air, E-stop, I/O, trip) drops the
     pusher request: the valve de-energises, the spring returns the pusher
     home, and a new toggle is needed to extend again. Without this an air
     loss too short for the alarm would extend the pusher when it ends. *)
  IF (NOT ManPermissive) OR (NOT DivPermissive) THEN
    ManDivert := FALSE;
  ELSIF CmdDivToggle THEN
    ManDivert := NOT ManDivert;
  END_IF;

  (* a stop also cancels a feeder pulse that has started; the rest of the
     pulse is not given later, it would release a second item *)
  tpFeedOne(IN := CmdFeedOne AND ManPermissive AND (NOT I_PeInfeed),
            PT := T_FEED_PULSE);
  IF NOT (ManPermissive AND tpFeedOne.Q) THEN
    ManFeed := FALSE;
  ELSIF CmdFeedOne AND (NOT I_PeInfeed) THEN
    ManFeed := TRUE;
  END_IF;

  (* ======================================================================
     7. DEVICES
     ====================================================================== *)
  drvM1(RunReq     := SeqRunReq OR JogActive,
        Permissive := RunPermissive,
        RunFb      := I_M1RunFb,
        OverloadOk := I_M1OlOk,
        Reset      := ResetReq,
        FbTimeout  := T#1s);

  divPusher(ExtendReq     := SeqExtendReq OR ManDivert,
            Permissive    := DivPermissive,
            LsExtended    := I_DivExtended,
            LsRetracted   := I_DivRetracted,
            Reset         := ResetReq,
            StrokeTimeout := T#1s);

  (* belt speed: feed-forward from the setpoint (VFD 100 % = 1000 mm/s
     unloaded) plus PI trim on the tachometer, which removes the speed droop
     the drive shows under load. With a bad tach signal the loop is switched
     to feed-forward only (warning, the line keeps running). *)
  SpeedSp := LIMIT(200.0, INT_TO_REAL(H_SpeedSp), 800.0);
  SpeedFf := SpeedSp / 10.0;
  pidSpeed(Enable     := drvM1.Running AND AutoMode AND NOT aiSpeed.Fault,
           SP         := SpeedSp,
           PV         := aiSpeed.Eu,
           Kp         := 0.08,
           Ti         := 0.3,
           Td         := 0.0,
           Ts         := TS_TASK,
           OutMin     := 0.0,
           OutMax     := 100.0,
           TrackValue := SpeedFf);
  IF JogActive THEN
    SpeedRefPct := JOG_SPEED_PCT;
  ELSIF drvM1.RunCmd THEN
    SpeedRefPct := pidSpeed.Out;
  ELSE
    SpeedRefPct := 0.0;
  END_IF;

  tonSpeedDev(IN := pidSpeed.Saturated OR
                    (drvM1.Running AND AutoMode AND (SeqStep >= 20)
                     AND (ABS(SpeedSp - aiSpeed.Eu) > 0.15 * SpeedSp)),
              PT := T#3s);

  (* ======================================================================
     8. COUNTERS, LAMPS, HORN
     ====================================================================== *)
  ctuTotal (CU := CountPass OR CountReject, R := CmdResetCnt, PV := 32767);
  ctuPass  (CU := CountPass,   R := CmdResetCnt, PV := 32767);
  ctuReject(CU := CountReject, R := CmdResetCnt, PV := 32767);

  flash(HalfPeriod := T#500ms);

  (* green: running (flashing while starting or finishing a cycle stop)
     amber: flashing = unacknowledged alarm, steady = acknowledged alarm
     red  : trip active / E-stop *)
  Q_LampGreen := (drvM1.Running AND NOT CycleStop AND (SeqStep >= 20))
                 OR (((SeqStep = 5) OR (SeqStep = 10) OR CycleStop) AND flash.Q);
  Q_LampAmber := ((AlmUnack <> WORD#0) AND flash.Q)
                 OR ((AlmUnack = WORD#0) AND (AlmActive <> WORD#0));
  Q_LampRed   := TripActive;
  Horn        := (SeqStep = 5) OR UnackTrip;
  Q_Horn      := Horn;

  (* ======================================================================
     9. OUTPUTS, HMI STATUS, DIAGNOSTICS
     ====================================================================== *)
  Q_M1Run      := drvM1.RunCmd;
  Q_DivExtend  := divPusher.SolExtend;
  Q_FeederRel  := (SeqFeed OR ManFeed) AND RunPermissive;
  Q_M1SpeedRef := REAL_TO_INT(LIMIT(0.0, SpeedRefPct, 100.0) * 100.0);
  Q_LoopOut    := I_LoopIn;

  H_Step     := SeqStep;
  H_Weight   := REAL_TO_INT(aiWeight.Eu);
  H_Speed    := REAL_TO_INT(aiSpeed.Eu);
  H_SpeedRef := REAL_TO_INT(SpeedRefPct * 100.0);
  H_CntTotal := ctuTotal.CV;
  H_CntPass  := ctuPass.CV;
  H_CntReject := ctuReject.CV;
  H_AlmActive := AlmActive;
  H_AlmUnack  := AlmUnack;
  IF AutoMode THEN H_Mode := 1; ELSE H_Mode := 2; END_IF;

  Status := WORD#0;
  Status := F_SetBit(Status, 0,  AutoMode);
  Status := F_SetBit(Status, 1,  drvM1.Running);
  Status := F_SetBit(Status, 2,  almEStop.Active);
  Status := F_SetBit(Status, 3,  TripActive);
  Status := F_SetBit(Status, 4,  CycleStop);
  Status := F_SetBit(Status, 5,  StartPermissive);
  Status := F_SetBit(Status, 6,  Horn);
  Status := F_SetBit(Status, 7,  Q_LampGreen);
  Status := F_SetBit(Status, 8,  Q_LampAmber);
  Status := F_SetBit(Status, 9,  Q_LampRed);
  Status := F_SetBit(Status, 10, IoOk);
  Status := F_SetBit(Status, 11, WarnActive);
  Status := F_SetBit(Status, 12, pidSpeed.Enable);
  Status := F_SetBit(Status, 13, divPusher.Extended);
  Status := F_SetBit(Status, 14, aiWeight.Fault);
  Status := F_SetBit(Status, 15, JogActive);
  H_Status := Status;

  Status := WORD#0;
  Status := F_SetBit(Status, 0, G_TkPerm);
  Status := F_SetBit(Status, 1, G_TkReady);
  Status := F_SetBit(Status, 2, G_TkRunning);
  Status := F_SetBit(Status, 3, G_TkFault);
  Status := F_SetBit(Status, 4, G_BinFull);
  Status := F_SetBit(Status, 5, G_LineRun);
  H_TkStatus := Status;

  (* scan diagnostics from the OpenPLC special registers. The runtime writes
     them after each cycle, so they describe the previous scan. *)
  IF CmdResetStats THEN
    H_ExecMaxUs := 0;
    H_LatMaxUs := 0;
  END_IF;
  ExecUs := LINT_TO_UINT(LIMIT(LINT#0, S_CycleUs, LINT#65535));
  LatUs  := LINT_TO_UINT(LIMIT(LINT#0, S_SleepLatUs, LINT#65535));
  H_ExecLastUs := ExecUs;
  H_LatLastUs  := LatUs;
  IF ExecUs > H_ExecMaxUs THEN H_ExecMaxUs := ExecUs; END_IF;
  IF LatUs > H_LatMaxUs THEN H_LatMaxUs := LatUs; END_IF;
  H_ScanCount := H_ScanCount + 1;
END_PROGRAM
