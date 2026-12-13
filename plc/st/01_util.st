(* ==========================================================================
   Project : plc-hmi-plant-sim  -  checkweigher / reject conveyor cell
   File    : 01_util.st
   Content : small helper functions and the lamp flasher
   Target  : OpenPLC Runtime v3 (matiec IEC 61131-3 compiler)
   ========================================================================== *)

(* --------------------------------------------------------------------------
   F_SetBit - return W with bit number Bit set to Val.
   Used to pack BOOL status / alarm flags into 16-bit words for the HMI,
   because OpenPLC only exposes %MW words (not %MX bits) over Modbus.
   -------------------------------------------------------------------------- *)
FUNCTION F_SetBit : WORD
  VAR_INPUT
    W   : WORD;
    Bit : INT;
    Val : BOOL;
  END_VAR
  IF Val THEN
    F_SetBit := W OR SHL(WORD#1, Bit);
  ELSE
    F_SetBit := W AND NOT SHL(WORD#1, Bit);
  END_IF;
END_FUNCTION

(* --------------------------------------------------------------------------
   F_GetBit - TRUE if bit number Bit of W is set.
   -------------------------------------------------------------------------- *)
FUNCTION F_GetBit : BOOL
  VAR_INPUT
    W   : WORD;
    Bit : INT;
  END_VAR
  F_GetBit := (SHR(W, Bit) AND WORD#1) <> WORD#0;
END_FUNCTION

(* --------------------------------------------------------------------------
   FB_Flasher - free-running square wave for flashing stack-light lamps.
   Q toggles every HalfPeriod.
   -------------------------------------------------------------------------- *)
FUNCTION_BLOCK FB_Flasher
  VAR_INPUT
    HalfPeriod : TIME := T#500ms;
  END_VAR
  VAR_OUTPUT
    Q : BOOL;
  END_VAR
  VAR
    tonHalf : TON;
  END_VAR

  tonHalf(IN := NOT tonHalf.Q, PT := HalfPeriod);
  IF tonHalf.Q THEN
    Q := NOT Q;
  END_IF;
END_FUNCTION_BLOCK
