(* ==========================================================================
   File    : 99_config.st
   Content : configuration - one resource, one cyclic task at 10 ms
   OpenPLC derives its scan period (common_ticktime) from the task interval.
   ========================================================================== *)
CONFIGURATION Config0
  RESOURCE Res0 ON PLC
    TASK MainTask(INTERVAL := T#10ms, PRIORITY := 0);
    PROGRAM SortCell WITH MainTask : PRG_SortCell;
  END_RESOURCE
END_CONFIGURATION
