(* ==========================================================================
   File    : 03_fb_scale_ai.st
   Content : FB_ScaleAI - 4-20 mA analog input scaling with signal checks
   ========================================================================== *)

(* --------------------------------------------------------------------------
   FB_ScaleAI

   Analog input card convention used by the remote I/O in this cell:
     raw count = loop current in microamps  (4 mA = 4000, 20 mA = 20000)

   Linear scaling 4..20 mA -> EuMin..EuMax, clamped to the range.

   Signal health (NAMUR NE43 limits):
     < 3.6 mA  -> wire break / transmitter failure
     > 21.0 mA -> over-range / short circuit
   A bad signal must persist for FaultDelay before Fault is set, so a single
   noisy sample does not trip the line. While the signal is bad, Eu holds the
   last good value and the caller must decide what is safe to do.
   -------------------------------------------------------------------------- *)
FUNCTION_BLOCK FB_ScaleAI
  VAR_INPUT
    Raw        : INT;                (* raw count from the card, uA          *)
    EuMin      : REAL;               (* engineering value at 4 mA            *)
    EuMax      : REAL;               (* engineering value at 20 mA           *)
    FaultDelay : TIME := T#100ms;
  END_VAR
  VAR_OUTPUT
    mA    : REAL;                    (* loop current                         *)
    Eu    : REAL;                    (* scaled value                         *)
    Bad   : BOOL;                    (* signal out of range this scan        *)
    Fault : BOOL;                    (* signal out of range for FaultDelay   *)
  END_VAR
  VAR
    tonFault : TON;
  END_VAR

  mA  := INT_TO_REAL(Raw) / 1000.0;
  Bad := (mA < 3.6) OR (mA > 21.0);

  tonFault(IN := Bad, PT := FaultDelay);
  Fault := tonFault.Q;

  IF NOT Bad THEN
    Eu := EuMin + (LIMIT(4.0, mA, 20.0) - 4.0) * (EuMax - EuMin) / 16.0;
  END_IF;
END_FUNCTION_BLOCK
