(* ==========================================================================
   File    : 04_fb_pid.st
   Content : FB_PID - positional PID with anti-windup and bumpless transfer
   ========================================================================== *)

(* --------------------------------------------------------------------------
   FB_PID

   Out = Kp*e + I + D,   e = SP - PV
     I : integral term, I += Kp*Ts/Ti * e   (Ti in s, Ti = 0 disables I)
     D : derivative on measurement (not on error, so SP steps do not kick),
         with a first-order filter (time constant Td/10)

   Anti-windup: conditional integration. The new integral is only accepted
   if it does not drive the output further into a limit.

   Bumpless transfer: while Enable = FALSE the output follows TrackValue and
   the integral is preloaded so that the first enabled scan starts from
   TrackValue instead of jumping.

   Ts must match the task interval the FB is called from (10 ms here).
   -------------------------------------------------------------------------- *)
FUNCTION_BLOCK FB_PID
  VAR_INPUT
    Enable     : BOOL;
    SP         : REAL;
    PV         : REAL;
    Kp         : REAL := 1.0;
    Ti         : REAL := 0.0;   (* s *)
    Td         : REAL := 0.0;   (* s *)
    Ts         : REAL := 0.01;  (* s *)
    OutMin     : REAL := 0.0;
    OutMax     : REAL := 100.0;
    TrackValue : REAL;
  END_VAR
  VAR_OUTPUT
    Out       : REAL;
    Err       : REAL;
    Saturated : BOOL;
  END_VAR
  VAR
    IntSum   : REAL;
    IntNew   : REAL;
    PvPrev   : REAL;
    DTerm    : REAL;
    PTerm    : REAL;
    Unsat    : REAL;
  END_VAR

  Err := SP - PV;

  IF NOT Enable THEN
    (* manual / tracking *)
    Out       := LIMIT(OutMin, TrackValue, OutMax);
    IntSum    := Out - Kp * Err;
    DTerm     := 0.0;
    PvPrev    := PV;
    Saturated := FALSE;
  ELSE
    PTerm := Kp * Err;

    IF Td > 0.0 THEN
      DTerm := DTerm + (Ts / (Td / 10.0 + Ts))
               * ((-Kp * Td * (PV - PvPrev) / Ts) - DTerm);
    ELSE
      DTerm := 0.0;
    END_IF;
    PvPrev := PV;

    IF Ti > 0.0 THEN
      IntNew := IntSum + Kp * Ts / Ti * Err;
    ELSE
      IntNew := IntSum;
    END_IF;

    Unsat := PTerm + IntNew + DTerm;
    IF NOT (((Unsat > OutMax) AND (Err > 0.0)) OR ((Unsat < OutMin) AND (Err < 0.0))) THEN
      IntSum := IntNew;
    END_IF;

    Unsat     := PTerm + IntSum + DTerm;
    Out       := LIMIT(OutMin, Unsat, OutMax);
    Saturated := Out <> Unsat;
  END_IF;
END_FUNCTION_BLOCK
