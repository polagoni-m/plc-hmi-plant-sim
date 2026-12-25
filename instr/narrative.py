"""Control narrative (docs/pid/CONTROL_NARRATIVE.md).

The prose is written here; every number in it (setpoints, limits, timers, tuning,
alarm delays) and every interlock expression is read from the PLC program at build
time, and the measured loop response is read from results/benchmark.json.
"""

from __future__ import annotations

import json

from . import lists
from .model import ROOT, loop_sheet_no
from .stsrc import alarm_calls, fmt_time, parse_time


def _t(sec):
    return fmt_time(sec)


def render(d, st, tags) -> str:
    c = st.constants
    pid = st.calls["pidSpeed"].args
    lo_sp, hi_sp = st.speed_sp_limits
    sp0 = st.defaults["H_SpeedSp"]
    wmin, wmax = st.defaults["H_WeightMin"], st.defaults["H_WeightMax"]
    bench = json.loads((ROOT / "results" / "benchmark.json").read_text())["speed_step"]
    n_trip = sum(1 for a in tags.ALARMS if a.trip)
    n_warn = len(tags.ALARMS) - n_trip
    ac = alarm_calls(st)

    L = []
    a = L.append
    a("# Control narrative: checkweigher / reject conveyor cell")
    a("")
    a("Simulated plant. This narrative describes what the PLC program `PRG_SortCell` "
      "(plc/st/10_prg_sort_cell.st) does. Every value in it is read from the ST source by "
      "`python -m instr.build`, so it changes when the code changes, and `python -m instr.qa` fails if "
      "the committed copy is out of date. Tags refer to the P&IDs CW-PID-001..003 and the "
      "instrument index (docs/pid/lists/instrument_index.md).")
    a("")
    a("## 1. Process description")
    a("")
    a("Items arrive from the feeder FD-601 one at a time and travel on the 1.60 m belt conveyor C-101, "
      "driven by M-101 through VFD-101. The photo-eyes YS-301 (infeed), YS-302 (weigh platform), YS-303 "
      "(pusher) and YS-304 (belt end) track each item. While the item is on the weigh platform WP-201, the "
      "load cell WE-201 and transmitter WT-201 give its weight. Items inside the accept window run off the "
      "head end into the accept bin BN-101. Items outside it are pushed into the reject chute CH-401 by the "
      "spring-return pneumatic cylinder CY-401 (solenoid valve XV-401), and the chute sensor YS-305 "
      "confirms the reject. The cell runs one item at a time on the belt (single-item tracking).")
    a("")
    a("The control system is the soft PLC PLC-901 (10 ms task) with the remote I/O node RIO-901 "
      "(Modbus TCP, polled every 10 ms) and the web HMI HMI-901. The E-stop chain is hardwired through "
      "the safety relay SR-501, which removes power from VFD-101 and XV-401 by itself (interlock I-4); "
      "the PLC only reads its status XS-501.")
    a("")
    a("## 2. Control loops")
    a("")
    a(f"### 2.1 SIC-101 belt speed (loop sheet {loop_sheet_no('101')})")
    a("")
    a(f"- Measurement: ST-101, {st.calls['aiSpeed'].args['EuMin']}-{st.calls['aiSpeed'].args['EuMax']} mm/s, "
      f"4-20 mA, scaled by `aiSpeed` (FB_ScaleAI).")
    a(f"- Setpoint: HMI word H_SpeedSp, clamped to {lo_sp:.0f}-{hi_sp:.0f} mm/s, default {sp0} mm/s.")
    a(f"- Output: SY-101, drive reference 0-100 % (0-10 V) to VFD-101. Feed-forward SP/{st.extra['ff_div']:.0f} % "
      "(100 % = 1000 mm/s unloaded) gives most of the reference; the PI trims the load-dependent droop.")
    a(f"- Algorithm: FB_PID, positional, Kp = {pid['Kp']} %/(mm/s), Ti = {pid['Ti']} s, Td = {pid['Td']} s, "
      f"output {pid['OutMin']}-{pid['OutMax']} %, sample time {c['TS_TASK'] * 1000:.0f} ms. Derivative on "
      "measurement, conditional-integration anti-windup.")
    a(f"- Enabled when: `{pid['Enable']}`. While disabled the output tracks the feed-forward "
      "(`TrackValue`), so the first enabled scan is bumpless.")
    a(f"- Tach signal fault (SPEED_SIGNAL): the loop opens and the drive runs on feed-forward; the purge "
      f"travel is then estimated from {st.extra['purge_ff_frac'] * 100:.0f} % of the setpoint.")
    a(f"- Deviation alarm SPEED_DEVIATION: |SP - PV| > {st.speed_dev_frac * 100:.0f} % of SP from step 20 on, "
      f"or output saturated, for {_t(st.speed_dev_delay)} (warning).")
    a(f"- Tuning result in the simulation (results/benchmark.json, step {bench['sp_from_mm_s']} -> "
      f"{bench['sp_to_mm_s']} mm/s with product on the belt): rise time 10-90 % {bench['rise_time_10_90_s']} s, "
      f"settling (2 %) {bench['settling_time_2pct_s']} s, steady-state error "
      f"{bench['steady_state_error_mm_s']} mm/s. The README explains the {bench['overshoot_pct']} % "
      "overshoot figure (an item leaving the belt, not the step itself).")
    a("")
    a(f"### 2.2 WT-201 / WY-201 weight classification (loop sheet {loop_sheet_no('201')})")
    a("")
    a(f"- Measurement: WT-201, {st.calls['aiWeight'].args['EuMin']}-{st.calls['aiWeight'].args['EuMax']} g, "
      "4-20 mA, scaled by `aiWeight`; live value on the HMI (WI-201, H_Weight).")
    a(f"- Accept window: H_WeightMin..H_WeightMax, default {wmin}-{wmax} g, adjustable on the HMI.")
    a(f"- Sampling: in step 50 while YS-302 is blocked, after {_t(c['T_WEIGH_SETTLE'])} settle time, "
      "averaging every scan with a healthy signal; classified on the falling edge of YS-302.")
    a("- Fail-safe: an item is accepted only if it was weighed inside the window. A signal fault, no valid "
      f"sample or a lost track means reject: `ItemReject := {st.assigns['ItemReject']}`.")
    a("- Counters YQI-201: total, accepted, rejected (CTU), reset from the HMI.")
    a("")
    a("## 3. Sequence (auto mode)")
    a("")
    a("| Step | Name | Action | Next step when |")
    a("|---|---|---|---|")
    seq = {
        0: ("idle, outputs off", "start (HS-503 or HMI) AND I-2 start permissive -> 5"),
        5: ("horn XA-507 (start-up warning)", f"{_t(c['T_PRESTART'])} -> 10"),
        10: ("drive run command", "run feedback YS-102 -> 20 (no feedback in "
             f"{_t(parse_time(st.calls['drvM1'].args['FbTimeout']))}: M1_FEEDBACK trip)"),
        20: ("purge: items left on the belt are untrusted, anything reaching YS-303 is pushed off",
             f"at least {_t(c['T_PURGE'])} AND {c['PURGE_DIST']} m belt travel, pusher retracted -> 30"),
        30: ("belt known empty downstream", "all eyes clear -> 32; cycle stop pending: "
             f"{_t(c['T_RUNOUT'])} run-out -> 0"),
        32: (f"feeder pulse XY-601 ({_t(c['T_FEED_PULSE'])})",
             f"YS-301 rising -> 40; none in {_t(c['T_FEED_WAIT'])}: NO_PRODUCT, -> 30"),
        40: ("item travelling to the scale", f"YS-302 rising -> 50; > {_t(c['T_TRAVEL'])}: JAM"),
        50: ("weigh (see 2.2)", "YS-302 falling, item classified -> 60"),
        60: ("item travelling to the pusher", "YS-303 rising -> 70 (reject) or 80 (accept)"),
        70: ("XV-401 energised, CY-401 extends", "ZSH-401 made -> 72"),
        72: ("XV-401 off, CY-401 retracts", f"ZSL-401 made AND YS-305 seen -> 30; > {_t(c['T_REJECT_CONF'])}: "
             "REJECT_NOT_CONFIRMED"),
        80: ("item travelling to the belt end", f"YS-304 falling -> 30; > {_t(c['T_TRAVEL'])}: JAM"),
        100: ("faulted, outputs off", "all trip causes cleared AND reset -> 0 (never straight to running)"),
    }
    for step, name in tags.STEPS.items():
        act, nxt = seq[step]
        a(f"| {step} | {name} | {act} | {nxt} |")
    a("")
    a("Any trip alarm sends every step to 100. A stop request (HS-504 or HMI stop) sends any running step to "
      "0. A cycle stop finishes the current item and stops from step 30.")
    a("")
    a("## 4. Modes and manual functions")
    a("")
    a("- Auto / manual is selected on the HMI (HS-510) and can change only in step 0 or 100.")
    a(f"- Manual jog: hold-to-run at {c['JOG_SPEED_PCT']:.0f} % reference; the HMI refreshes the jog bit and a "
      f"{_t(st.extra['jog_tof_s'])} off-delay stops the belt if the HMI stops writing.")
    a("- Manual pusher toggle and feed-one are allowed only in manual mode with the cell stopped. "
      "Jog, pusher and feeder still pass through I-1 and I-3.")
    a(f"- Stop applies in manual mode: `ManPermissive := {st.assigns['ManPermissive']}`. A stop request "
      "(HS-504 pressed, its wire broken, or HMI stop) stops the jog, cancels a feeder pulse and takes the "
      "pusher request away, so the spring returns the pusher home. A trip does the same. After the stop is "
      "released, the trip is reset or manual mode is selected, the jog button must be released before it "
      "moves the belt; pusher and feeder need a new command. A lost pusher permissive (I-3), even a short "
      "air loss, also takes the pusher request away.")
    a("")
    a("## 5. Interlocks")
    a("")
    for ilk in d["interlocks"]:
        a(f"### {ilk['id']} {ilk['name']}")
        a("")
        if ilk.get("hardwired"):
            a("Hardwired: HS-501 opens the E-stop chain, SR-501 removes power from VFD-101 and the XV-401 "
              "solenoid supply regardless of the PLC. The PLC latches the ESTOP alarm from XS-501 and needs the "
              "chain healthy AND a reset before a new start.")
            a("")
            continue
        a(f"`{ilk['st_var']} := {st.assigns[ilk['st_var']]}`")
        a("")
        a("| ST term | Meaning |")
        a("|---|---|")
        for t, neg in st.terms(ilk["st_var"]):
            a(f"| {'NOT ' if neg else ''}{t} | {ilk['terms'][t]} |")
        a("")
        a("Acts on: " + ", ".join(f"{x['tag']} (through `{x['via']}`)" for x in ilk["acts_on"]) + ".")
        a("")
    a("## 6. Cause-and-effect matrix")
    a("")
    a(lists.ce_md(lists.cause_effect(d, st, tags)))
    a("## 7. Alarms")
    a("")
    a(f"{len(tags.ALARMS)} alarms: {n_trip} trips (stop the cell, latched until the cause is gone AND reset) "
      f"and {n_warn} warnings. States follow the ISA-18.2 model: unacknowledged (amber flashing, horn for "
      "trips), acknowledged, return-to-normal unacknowledged. Acknowledge and reset are separate.")
    a("")
    a("| Bit | Alarm | Tag | Class | Priority | Condition | Delay |")
    a("|---|---|---|---|---|---|---|")
    for r in lists.alarm_rows(d, st, tags):
        cond = r["condition"].replace("|", "\\|")
        a(f"| {r['bit']} | {r['name']} | {r['tag']} | {r['class']} | {r['priority']} | {cond} | {r['on_delay']} |")
    a("")
    a(f"Air low uses an on-delay of {_t(ac['almAirLow']['on_delay_s'])} so a short pressure dip does not trip "
      "the cell.")
    a("")
    a("## 8. Behaviour on signal loss")
    a("")
    a("- Stop (HS-504), overload (ISH-102), E-stop status (XS-501), guard (ZS-502) and air (PSL-403) are "
      "closed when healthy, so a broken wire reads as the safe state.")
    a(f"- 4-20 mA inputs: below {st.scale_bad_lo_ma} mA or above {st.scale_bad_hi_ma} mA (NAMUR NE43 limits) "
      "is a signal fault; the last good value is held and the warnings above apply.")
    a("- XV-401 is fail closed: de-energised or without air, the spring retracts the pusher.")
    a(f"- RIO-901 heartbeat unchanged for {_t(c['T_IO_WATCHDOG'])}: IO_COMM trip. The node also drops its "
      "outputs when the PLC stops writing.")
    a("")
    return "\n".join(L)
