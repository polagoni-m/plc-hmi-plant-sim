(* ==========================================================================
   File    : 05_fb_devices.st
   Content : device function blocks - conveyor drive and pusher diverter
   ========================================================================== *)

(* --------------------------------------------------------------------------
   FB_Drive - conveyor motor (VFD) with run feedback and overload monitoring

   RunCmd = RunReq AND Permissive AND NOT Faulted

   Faults (latched until Reset):
     Overload    : overload relay NC contact opened
     FailToStart : run commanded but no run feedback within FbTimeout,
                   or feedback lost while running (same timer)

   Note: E-stop is NOT handled here. The E-stop chain removes power from the
   drive in hardware (safety relay). The PLC only monitors it and drops
   RunReq / Permissive so that the restart is controlled.
   -------------------------------------------------------------------------- *)
FUNCTION_BLOCK FB_Drive
  VAR_INPUT
    RunReq     : BOOL;
    Permissive : BOOL;
    RunFb      : BOOL;
    OverloadOk : BOOL;
    Reset      : BOOL;
    FbTimeout  : TIME := T#1s;
  END_VAR
  VAR_OUTPUT
    RunCmd      : BOOL;
    Running     : BOOL;
    Overload    : BOOL;
    FailToStart : BOOL;
    Faulted     : BOOL;
  END_VAR
  VAR
    tonFb : TON;
  END_VAR

  (* --- fault latches --- *)
  IF NOT OverloadOk THEN
    Overload := TRUE;
  ELSIF Reset THEN
    Overload := FALSE;
  END_IF;

  IF Reset THEN
    FailToStart := FALSE;
  END_IF;

  Faulted := Overload OR FailToStart;

  (* --- command --- *)
  RunCmd := RunReq AND Permissive AND NOT Faulted;

  (* --- feedback supervision --- *)
  tonFb(IN := RunCmd AND NOT RunFb, PT := FbTimeout);
  IF tonFb.Q THEN
    FailToStart := TRUE;
  END_IF;

  Faulted := Overload OR FailToStart;
  IF Faulted THEN
    RunCmd := FALSE;
  END_IF;

  Running := RunCmd AND RunFb;
END_FUNCTION_BLOCK

(* --------------------------------------------------------------------------
   FB_Diverter - single-acting, spring-return pneumatic pusher

   The solenoid extends the pusher; with the solenoid off (or air lost) the
   spring retracts it. Two reed switches report the end positions.

   Fault (latched until Reset) when:
     - extend commanded but extended switch not made within StrokeTimeout
     - retract commanded but retracted switch not made within StrokeTimeout
     - both switches made at the same time (switch failure)
   -------------------------------------------------------------------------- *)
FUNCTION_BLOCK FB_Diverter
  VAR_INPUT
    ExtendReq     : BOOL;
    Permissive    : BOOL;
    LsExtended    : BOOL;
    LsRetracted   : BOOL;
    Reset         : BOOL;
    StrokeTimeout : TIME := T#1s;
  END_VAR
  VAR_OUTPUT
    SolExtend : BOOL;
    Extended  : BOOL;
    Retracted : BOOL;
    Fault     : BOOL;
  END_VAR
  VAR
    tonExt : TON;
    tonRet : TON;
  END_VAR

  IF Reset AND NOT (LsExtended AND LsRetracted) THEN
    Fault := FALSE;
  END_IF;

  SolExtend := ExtendReq AND Permissive AND NOT Fault;

  tonExt(IN := SolExtend AND NOT LsExtended, PT := StrokeTimeout);
  tonRet(IN := (NOT SolExtend) AND (NOT LsRetracted), PT := StrokeTimeout);

  IF tonExt.Q OR tonRet.Q OR (LsExtended AND LsRetracted) THEN
    Fault := TRUE;
  END_IF;

  IF Fault THEN
    SolExtend := FALSE;
  END_IF;

  Extended  := LsExtended AND NOT LsRetracted;
  Retracted := LsRetracted AND NOT LsExtended;
END_FUNCTION_BLOCK
