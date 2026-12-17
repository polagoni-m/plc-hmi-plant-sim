(* ==========================================================================
   File    : 99_config.st
   Content : configuration - one resource, one cyclic task at 10 ms
   OpenPLC derives its scan period (common_ticktime) from the task interval.

   Two programs run in the task, in this order each scan:
     SortCell  PRG_SortCell  Structured Text (plc/st/10_prg_sort_cell.st)
     Takeaway  PRG_Takeaway  Ladder Diagram  (plc/ld/plc.xml, converted to
                             ST by xml2st during the build)
   The globals below are the only data the two programs share. Field inputs
   read by both are declared here once with their address: matiec allows one
   declaration per located address.
   ========================================================================== *)
CONFIGURATION Config0
  VAR_GLOBAL
    I_EStopOk      AT %IX100.2 : BOOL;  (* safety relay: E-stop chain healthy *)
    I_GuardClosed  AT %IX100.4 : BOOL;  (* guard door switch                  *)
    I_PeReject     AT %IX101.2 : BOOL;  (* reject chute confirm               *)
    H_BinCap       AT %MW37    : INT;   (* HMI: reject bin capacity, items    *)
    G_LineRun      : BOOL;              (* ST -> LD *)
    G_ResetReq     : BOOL;
    G_ResetCnt     : BOOL;
    G_TkPerm       : BOOL;              (* LD -> ST *)
    G_TkReady      : BOOL;
    G_TkRunning    : BOOL;
    G_TkFault      : BOOL;
    G_BinFull      : BOOL;
  END_VAR
  RESOURCE Res0 ON PLC
    TASK MainTask(INTERVAL := T#10ms, PRIORITY := 0);
    PROGRAM SortCell WITH MainTask : PRG_SortCell;
    PROGRAM Takeaway WITH MainTask : PRG_Takeaway;
  END_RESOURCE
END_CONFIGURATION
