(* ==========================================================================
   File    : 02_fb_alarm.st
   Content : FB_Alarm - one alarm point with on-delay, latching and ack
   ========================================================================== *)

(* --------------------------------------------------------------------------
   FB_Alarm

   Alarm states (ISA-18.2 style):
     Active  Unacked   state
     FALSE   FALSE     NORMAL
     TRUE    TRUE      UNACK  - new alarm, horn / flashing amber
     TRUE    FALSE     ACKED  - operator has seen it, condition still present
     FALSE   TRUE      RTN-UNACK - condition went away before it was acked

   Acknowledge and reset are deliberately separate:
     - Ack only tells the system the operator has seen the alarm.
     - Reset clears a latching (trip) alarm, and only works once the
       condition itself is gone. A trip alarm therefore cannot be cleared
       while the cause is still present.
   -------------------------------------------------------------------------- *)
FUNCTION_BLOCK FB_Alarm
  VAR_INPUT
    Cond     : BOOL;              (* raw alarm condition                     *)
    OnDelay  : TIME := T#0ms;     (* condition must persist this long        *)
    Latching : BOOL := FALSE;     (* TRUE = trip alarm, cleared by Reset     *)
    Ack      : BOOL;              (* acknowledge request (one-scan pulse)    *)
    Reset    : BOOL;              (* reset request (one-scan pulse)          *)
  END_VAR
  VAR_OUTPUT
    Active  : BOOL;               (* alarm is active (incl. latched)         *)
    Unacked : BOOL;               (* alarm has not been acknowledged         *)
    Present : BOOL;               (* filtered condition, without the latch   *)
  END_VAR
  VAR
    tonDelay : TON;
    rtRaise  : R_TRIG;
  END_VAR

  (* nuisance filter: the condition must be present for OnDelay *)
  tonDelay(IN := Cond, PT := OnDelay);
  IF OnDelay > T#0ms THEN
    Present := tonDelay.Q;
  ELSE
    Present := Cond;
  END_IF;

  (* a new occurrence always re-arms the unacknowledged flag *)
  rtRaise(CLK := Present);
  IF rtRaise.Q THEN
    Active  := TRUE;
    Unacked := TRUE;
  END_IF;

  IF Present THEN
    Active := TRUE;
  ELSIF (NOT Latching) OR Reset THEN
    Active := FALSE;
  END_IF;

  IF Ack THEN
    Unacked := FALSE;
  END_IF;
END_FUNCTION_BLOCK
