"""Instrument index, I/O list, alarm list, cause-and-effect matrix, line list and
cable schedule. Each list is returned as text (CSV and Markdown) so the build can
write it and the consistency check can compare the committed copy with a fresh one.
"""

from __future__ import annotations

import csv
import io
import re

from .model import loop_sheet_no, multicores
from .stsrc import alarm_calls, fmt_time, parse_time

LOC_TEXT = {"local": "Plant mounted", "aux": "Local station, accessible", "panel": "Inside panel",
            "plc": "PLC function on HMI"}

INDEX_COLS = ["tag", "loop", "service", "type", "location", "range", "units", "signal", "io_type",
              "plc_tag", "plc_address", "rio_slot_ch", "jb", "pid_sheet", "loop_sheet", "fail_states", "hmi"]
IO_COLS = ["plc_address", "plc_tag", "io_type", "rio_slot", "rio_ch", "card_terms", "tag", "service", "signal",
           "range_or_state", "marshalling", "jb_terms", "multicore_pair", "branch_cable", "loop_sheet"]


def _csv(cols, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, cols, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c, "") for c in cols})
    return buf.getvalue()


def _md(cols, rows, headers=None):
    hdr = headers or cols
    out = ["| " + " | ".join(hdr) + " |", "|" + "---|" * len(hdr)]
    for r in rows:
        out.append("| " + " | ".join(str(r.get(c, "")).replace("|", "\\|") for c in cols) + " |")
    return "\n".join(out) + "\n"


def _has_loop_sheet(d, loop):
    return any(ls["loop"] == loop for ls in d["loop_sheets"])


def index_rows(d):
    rows = []
    for ins in d["instruments"]:
        w = d["wiring_by_tag"].get(ins["tag"])
        rng = ins.get("range")
        fail = " ".join(x for x in [f"Fail {ins['fail']}" if ins.get("fail") else "", ins.get("states", "")] if x)
        rows.append({
            "tag": ins["tag"], "loop": ins["loop"], "service": ins["service"], "type": ins["type"],
            "location": LOC_TEXT[ins["loc"]],
            "range": f"{rng[0]}-{rng[1]}" if rng else "",
            "units": ins.get("units", ""),
            "signal": w.signal if w else "",
            "io_type": w.io_type if w else "",
            "plc_tag": w.st if w else (ins.get("st_instance", "")),
            "plc_address": w.address if w else "",
            "rio_slot_ch": f"S{w.slot} CH{w.ch}" if w else "",
            "jb": w.jb if w else "",
            "pid_sheet": ins["sheet"],
            "loop_sheet": loop_sheet_no(ins["loop"]) if _has_loop_sheet(d, ins["loop"]) else "",
            "fail_states": fail,
            "hmi": " ".join(ins.get("hmi", [])),
        })
    return rows


def io_rows(d):
    rows = []
    for w in sorted(d["wiring"], key=lambda w: (["DI", "DO", "AI", "AO"].index(w.io_type), w.ch)):
        ins = d["by_tag"][w.tag]
        rng = ins.get("range")
        rows.append({
            "plc_address": w.address, "plc_tag": w.st, "io_type": w.io_type, "rio_slot": str(w.slot),
            "rio_ch": str(w.ch), "card_terms": f"{w.card_terms[0]}/{w.card_terms[1]}", "tag": w.tag,
            "service": ins["service"], "signal": w.signal,
            "range_or_state": f"{rng[0]}-{rng[1]} {ins.get('units', '')}" if rng else ins.get("states", ""),
            "marshalling": f"{w.marsh_strip}:{w.marsh_terms[0]}/{w.marsh_terms[1]}",
            "jb_terms": f"{w.jb_strip}:{w.jb_terms[0]}/{w.jb_terms[1]}",
            "multicore_pair": f"{w.multicore} PR{w.pair}", "branch_cable": w.branch_cable,
            "loop_sheet": loop_sheet_no(ins["loop"]),
        })
    return rows


def system_rows(d):
    from .model import table_address
    return [{"plc_address": table_address(s["table"], s["index"]), "plc_tag": s["st"],
             "table": s["table"], "index": str(s["index"]), "desc": s["desc"]} for s in d["system_io"]]


# ------------------------------------------------------------------ alarms

def alarm_conditions(st) -> dict[str, str]:
    c = st.constants
    calls = st.calls
    w = calls["aiWeight"].args
    s = calls["aiSpeed"].args
    t = fmt_time
    return {
        "ESTOP": "XS-501 = 0 (E-stop chain open)",
        "GUARD_OPEN": "ZS-502 = 0 (guard open)",
        "M1_OVERLOAD": "ISH-102 = 0 (overload NC contact open)",
        "M1_FEEDBACK": f"run command without YS-102 feedback for {t(parse_time(calls['drvM1'].args['FbTimeout']))}",
        "JAM": f"photo-eye blocked > {t(c['T_JAM_BLOCKED'])} with belt running, or no arrival within {t(c['T_TRAVEL'])}",
        "PE_FAULT": f"YS-302/303/304 blocked > {t(st.extra['pe_stuck_s'])} in steps 30/32, or item seen past a silent eye",
        "WEIGHT_SIGNAL": f"WT-201 < {st.scale_bad_lo_ma} mA or > {st.scale_bad_hi_ma} mA for {t(parse_time(w['FaultDelay']))}",
        "SPEED_SIGNAL": f"ST-101 < {st.scale_bad_lo_ma} mA or > {st.scale_bad_hi_ma} mA for {t(parse_time(s['FaultDelay']))}",
        "DIVERTER": f"end switch not made within {t(parse_time(calls['divPusher'].args['StrokeTimeout']))}, or both made",
        "AIR_LOW": "PSL-403 = 0 (air pressure low)",
        "REJECT_NOT_CONFIRMED": f"YS-305 not made within {t(c['T_REJECT_CONF'])} in step 72",
        "IO_COMM": f"RIO-901 heartbeat unchanged for {t(c['T_IO_WATCHDOG'])}",
        "SPEED_DEVIATION": f"|SP - PV| > {st.speed_dev_frac * 100:.0f} % of SP (step >= 20) or PI output saturated, "
                           f"for {t(st.speed_dev_delay)}",
        "NO_PRODUCT": f"no item at YS-301 within {t(c['T_FEED_WAIT'])} of a feeder release",
    }


def _check(cond: bool, what: str):
    if not cond:
        raise ValueError(f"PLC program no longer matches the documented action: {what}")
    return True


def alarm_actions(st) -> dict[str, str]:
    """Action of warnings beyond the amber lamp, each confirmed in the ST code."""
    _check("aiWeight.Fault" in st.assigns["ItemReject"], "ItemReject uses aiWeight.Fault")
    _check("NOT aiSpeed.Fault" in st.calls["pidSpeed"].args["Enable"], "pidSpeed disabled on aiSpeed.Fault")
    _check(st.near("NoProductEvent := TRUE;", "SeqStep := 30"), "feeder retry")
    return {
        "WEIGHT_SIGNAL": "WY-201 rejects every item until the signal is healthy",
        "SPEED_SIGNAL": "SIC-101 disabled, drive runs on feed-forward; purge travel estimated",
        "SPEED_DEVIATION": "warning only, the cell keeps running",
        "NO_PRODUCT": "sequence returns to FEED_READY and releases again",
    }


ALARM_COLS = ["bit", "name", "text", "tag", "class", "priority", "latching", "on_delay", "condition", "response"]


def alarm_rows(d, st, tags):
    calls = alarm_calls(st)
    by_bit = {v["bit"]: (k, v) for k, v in calls.items()}
    cond = alarm_conditions(st)
    act = alarm_actions(st)
    rows = []
    for a in tags.ALARMS:
        inst, ac = by_bit[a.bit]
        meta = d["alarms"][a.name]
        tg = meta["tag"] if isinstance(meta["tag"], str) else " ".join(meta["tag"])
        if a.trip:
            resp = "TRIP: sequence to FAULTED, drive, feeder and pusher off, red lamp, horn until ack; reset needed"
        else:
            resp = "WARNING: amber lamp; " + act.get(a.name, "")
        rows.append({
            "bit": str(a.bit), "name": a.name, "text": a.text, "tag": tg,
            "class": "trip" if a.trip else "warning", "priority": meta["priority"],
            "latching": "yes" if ac["latching"] else ("in device FB" if a.trip else "no"),
            "on_delay": fmt_time(ac["on_delay_s"]) if ac["on_delay_s"] else "-",
            "condition": cond[a.name], "response": resp,
        })
    return rows


# ------------------------------------------------------------------ cause and effect

EFFECTS = [
    ("FAULTED", "Sequence to FAULTED (step 100)"),
    ("STOPPED", "Sequence to STOPPED (step 0)"),
    ("M101", "Drive M-101 stopped (XY-102 off)"),
    ("FEED", "Feeder inhibited (XY-601 off)"),
    ("PUSH", "Pusher retracted (XV-401 off)"),
    ("START", "Auto start blocked"),
    ("MANUAL", "Manual jog and feed off, pusher valve off and no new stroke"),
    ("RED", "Red lamp YL-506R"),
    ("HORN", "Horn XA-507 until ack"),
    ("AMBER", "Amber lamp YL-506A"),
    ("POWER", "Power removed by SR-501 (hardwired)"),
]


def _expand(st, var, seen=None):
    """Terms of a permissive, with nested permissives expanded."""
    out = []
    for t, neg in st.terms(var):
        if t.endswith("Permissive") and t in st.assigns:
            out.extend(_expand(st, t))
        else:
            out.append((t, neg))
    return out


KEYWORDS = {"AND", "OR", "NOT", "XOR", "TRUE", "FALSE", "T"}


def _ids(expr):
    return set(re.findall(r"[A-Za-z_]\w*(?:\.\w+)?", expr)) - KEYWORDS


def _alarms_for_term(st, term):
    """Alarm instances whose condition comes from an ST term of an interlock."""
    calls = alarm_calls(st)
    hits = []
    inst = term.split(".")[0]
    for name, ac in calls.items():
        ids = _ids(ac["cond"])
        if term in ids:
            hits.append(name)
        elif "." in term and any(i.split(".")[0] == inst for i in ids):
            hits.append(name)
        elif "." in term and inst in st.calls and ids & set(_ids(" ".join(st.calls[inst].args.values()))):
            hits.append(name)
    return hits


def cause_effect(d, st, tags):
    calls = alarm_calls(st)
    inst_by_bit = {v["bit"]: k for k, v in calls.items()}
    trip_mask = st.constants["TRIP_MASK"]
    perms = {"M101": "RunPermissive", "FEED": "RunPermissive", "PUSH": "DivPermissive", "START": "StartPermissive"}
    _check(st.statement_with("TripActive", "SeqStep := 100") is not None, "trip -> step 100")
    _check(st.statement_with("StopReq", "SeqStep := 0") is not None, "stop request -> step 0")
    _check("RunPermissive" in st.calls["drvM1"].args["Permissive"], "drvM1 Permissive")
    _check("RunPermissive" in st.assigns["Q_FeederRel"], "Q_FeederRel uses RunPermissive")
    _check("DivPermissive" in st.calls["divPusher"].args["Permissive"], "divPusher Permissive")
    _check("TripActive" in _ids(st.assigns["Q_LampRed"]), "red lamp = TripActive")
    _check("UnackTrip" in _ids(st.assigns["Horn"]), "horn on UnackTrip")
    _check({"AlmUnack", "AlmActive"} <= _ids(st.assigns["Q_LampAmber"]), "amber lamp on alarms")
    stop_terms = _ids(st.assigns["StopReq"])
    # manual functions: only in step 0 (so not in FAULTED) and not with a stop request
    man = st.assigns["ManPermissive"]
    _check("SeqStep = 0" in man and "NOT StopReq" in man, "ManPermissive = step 0 and no stop request")
    _check("ManPermissive" in _ids(st.assigns["JogActive"]), "jog uses ManPermissive")
    _check("JogInhibit" in _ids(st.assigns["JogActive"])
           and st.statement_with("StopReq", "TripActive", "NOT ManPermissive", "JogInhibit := TRUE") is not None,
           "jog blocked after a stop, a trip or a mode change until released")
    _check("ManPermissive" in _ids(st.calls["tpFeedOne"].args["IN"]), "manual feed uses ManPermissive")
    _check(st.statement_with("NOT ManPermissive", "NOT DivPermissive", "ManDivert := FALSE") is not None,
           "manual pusher request dropped without ManPermissive or DivPermissive")

    rows = []
    for a in tags.ALARMS:
        inst = inst_by_bit[a.bit]
        is_trip = bool(trip_mask >> a.bit & 1)
        cells = {k: "" for k, _ in EFFECTS}
        if is_trip:
            cells["FAULTED"] = cells["RED"] = cells["HORN"] = cells["MANUAL"] = "X"
        cells["AMBER"] = "X"
        for col, pv in perms.items():
            for t, neg in _expand(st, pv):
                if (t == "TripActive" and neg and is_trip) or inst in _alarms_for_term(st, t):
                    cells[col] = "X"
        if a.name == "ESTOP":
            cells["POWER"] = "H"
        rows.append({"cause": f"{a.name} ({d['alarms'][a.name]['tag'] if isinstance(d['alarms'][a.name]['tag'], str) else 'YS-30x'})",
                     "class": "trip" if is_trip else "warning", **cells})
    # interlock terms that are not alarms
    seen = set()
    for col, pv in perms.items():
        for t, neg in _expand(st, pv):
            if t in ("TripActive",) or _alarms_for_term(st, t):
                continue
            desc = next((i["terms"][t] for i in d["interlocks"] if t in i.get("terms", {})), t)
            key = t
            if key not in seen:
                seen.add(key)
                rows.append({"cause": f"NOT ({desc}) [{t}]", "class": "operator", **{k: "" for k, _ in EFFECTS}})
            row = next(r for r in rows if r["cause"].endswith(f"[{t}]"))
            row[col] = "X"
            if t in stop_terms:
                row["STOPPED"] = row["MANUAL"] = "X"
    return rows


def ce_csv(rows):
    return _csv(["cause", "class"] + [k for k, _ in EFFECTS], rows)


def ce_md(rows):
    hdr = ["Cause", "Class"] + [f"{k}" for k, _ in EFFECTS]
    out = _md(["cause", "class"] + [k for k, _ in EFFECTS], rows, hdr)
    key = "\n".join(f"- **{k}**: {t}" for k, t in EFFECTS)
    return (out + "\nX = acts through the PLC interlock or alarm logic, H = hardwired, independent of the PLC.\n\n"
            "Effect columns:\n\n" + key + "\n")


# ------------------------------------------------------------------ line list, cables

def line_rows(d):
    return [{"line_no": l_["line"], "size": l_["line"].split("-")[0], "service": "IA",
             "spec": l_["line"].split("-")[-1], "from": l_["from"], "to": l_["to"], "pid_sheet": l_["sheet"]}
            for l_ in d["lines"]]


def cable_rows(d):
    rows = []
    for w in d["wiring"]:
        rows.append({"cable": w.branch_cable, "kind": "branch", "cores": w.branch_cores,
                     "from": f"{w.device} {w.device_terms[0]}/{w.device_terms[1]}",
                     "to": f"{w.jb_strip}:{w.jb_terms[0]}/{w.jb_terms[1]}", "tag": w.tag})
    for name, mc in sorted(multicores(d).items()):
        rows.append({"cable": name, "kind": "multicore",
                     "cores": f"{mc['pairs']} pr x 1.0 mm2" + (", individual + overall shield" if mc["cls"] == "A" else ", overall shield"),
                     "from": mc["from"], "to": mc["to"],
                     "tag": f"pairs used {','.join(str(p) for p in sorted(mc['used']))}, spare {mc['pairs'] - len(mc['used'])}"})
    return rows


def render_all(d, st, tags) -> dict[str, str]:
    """All list files, name -> text."""
    idx = index_rows(d)
    io_ = io_rows(d)
    sysr = system_rows(d)
    al = alarm_rows(d, st, tags)
    ce = cause_effect(d, st, tags)
    ln = line_rows(d)
    cb = cable_rows(d)
    out = {
        "instrument_index.csv": _csv(INDEX_COLS, idx),
        "instrument_index.md": "# Instrument index\n\nBuilt from instr/plant.yaml by `python -m instr.build`.\n\n"
                               + _md(INDEX_COLS, idx),
        "io_list.csv": _csv(IO_COLS, io_),
        "io_list.md": "# I/O list\n\nWired points of RIO-901, from the instrument index.\n\n" + _md(IO_COLS, io_)
                      + "\n## Remote I/O node registers (not wired to an instrument)\n\n"
                      + _md(["plc_address", "plc_tag", "table", "index", "desc"], sysr),
        "alarm_list.csv": _csv(ALARM_COLS, al),
        "alarm_list.md": "# Alarm list\n\nAlarm set, bits and class from cell/tags.py; condition values, latching "
                         "and on-delays read from the PLC program.\n\n" + _md(ALARM_COLS, al),
        "cause_effect.csv": ce_csv(ce),
        "cause_effect.md": "# Cause-and-effect matrix\n\nComputed from the interlock expressions, alarm calls and "
                           "output logic of PRG_SortCell.\n\n" + ce_md(ce),
        "line_list.csv": _csv(["line_no", "size", "service", "spec", "from", "to", "pid_sheet"], ln),
        "cable_schedule.csv": _csv(["cable", "kind", "cores", "from", "to", "tag"], cb),
    }
    return out
