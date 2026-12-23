"""Consistency check across the instrumentation documents and the code.

Reads the finished outputs back (P&ID and loop sheet DXFs, the committed CSV lists
and narrative) and cross-checks them against each other, against the PLC program
(AT declarations, constants, interlock expressions, alarm calls), against the remote
I/O map used by the plant and the HMI (cell/iomap.py) and against the HMI tag map
(cell/tags.py). Any mismatch, orphan or duplicate fails the check.

    python -m instr.qa          # exit 1 on any failure, writes docs/pid/qa/
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import ezdxf

from . import lists, narrative
from .model import OUT, ROOT, TAG_RE, load as load_data, loop_sheet_no, split_tag
from .stsrc import StFacts, load as load_st

LS_COLS = dict(zip(["LS_TAG", "LS_DEV", "LS_CABLE", "LS_JB", "LS_MC", "LS_MARSH", "LS_CARD", "LS_SIGNAL",
                    "LS_ST", "LS_ADDR"],
                   ["tag", "device", "branch_cable", "jb_terms", "multicore_pair", "marshalling", "card",
                    "signal", "plc_tag", "plc_address"]))
BLOCK_LOC = {"BUB_LOCAL": "local", "BUB_AUX": "aux", "BUB_PANEL": "panel", "BUB_PLC": "plc"}
LOC_FROM_TEXT = {v: k for k, v in lists.LOC_TEXT.items()}


@dataclass
class Sources:
    d: dict
    index: list[dict]
    io: list[dict]
    system: list[dict]
    lines: list[dict]
    pid: dict[str, dict]
    loops: dict[str, dict]
    st: StFacts
    iomap: dict[str, tuple[str, int]]
    full_scale: dict[str, float]
    hmi_words: dict[str, int]
    status_bits: set[str]
    alarms_py: list[tuple[int, str, bool]]
    committed: dict[str, str]
    fresh: dict[str, str]


# ------------------------------------------------------------------ reading

def _read_csv(text):
    return list(csv.DictReader(io.StringIO(text)))


def read_pid(path: Path) -> dict:
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    out = {"tags": [], "ilk": [], "equip": [], "lines": []}
    for e in msp.query("INSERT"):
        if e.dxf.layer == "INSTR" and e.dxf.name in BLOCK_LOC:
            at = {a.dxf.tag: a.dxf.text for a in e.attribs}
            out["tags"].append((f"{at['FUNC']}-{at['LOOP']}", BLOCK_LOC[e.dxf.name]))
        elif e.dxf.layer == "ILK" and e.dxf.name == "ILK":
            at = {a.dxf.tag: a.dxf.text for a in e.attribs}
            out["ilk"].append(f"I-{at['ID']}")
    for e in msp.query("TEXT"):
        if e.dxf.layer == "EQUIP_TAG":
            out["equip"].append(e.dxf.text)
        elif e.dxf.layer == "LINENO":
            out["lines"].append(e.dxf.text)
    return out


def read_loop(path: Path) -> dict:
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    tags, locs = [], []
    for e in msp.query("INSERT"):
        if e.dxf.layer == "INSTR" and e.dxf.name in BLOCK_LOC:
            at = {a.dxf.tag: a.dxf.text for a in e.attribs}
            tags.append(f"{at['FUNC']}-{at['LOOP']}")
            locs.append((f"{at['FUNC']}-{at['LOOP']}", BLOCK_LOC[e.dxf.name]))
    cells: dict[float, dict] = {}
    for e in msp.query("TEXT"):
        if e.dxf.layer in LS_COLS:
            y = round(e.dxf.align_point.y if e.dxf.halign or e.dxf.valign else e.dxf.insert.y, 2)
            cells.setdefault(y, {})[LS_COLS[e.dxf.layer]] = e.dxf.text
    rows = [cells[y] for y in sorted(cells, reverse=True)]
    title = ""
    for e in msp.query("TEXT"):
        if e.dxf.layer == "TITLE" and e.dxf.text.startswith("DWG NO"):
            title = e.dxf.text.split()[2]
    return {"tags": tags, "locs": locs, "rows": rows, "dwg_no": title}


def collect(pid_dir: Path = OUT, st_dir: Path = ROOT / "plc" / "st") -> Sources:
    sys.path.insert(0, str(ROOT))
    from cell import iomap, tags  # noqa: E402

    d = load_data()
    st = load_st(st_dir)
    lst = pid_dir / "lists"
    committed = {p.name: p.read_text(encoding="utf-8") for p in sorted(lst.glob("*")) if p.is_file()}
    committed["CONTROL_NARRATIVE.md"] = (pid_dir / "CONTROL_NARRATIVE.md").read_text(encoding="utf-8")
    try:
        fresh = lists.render_all(d, st, tags)
        fresh["CONTROL_NARRATIVE.md"] = narrative.render(d, st, tags)
    except (ValueError, KeyError) as exc:  # code no longer matches a documented action
        fresh = {"_error": str(exc)}
    io_text = committed.get("io_list.md", "")
    sysrows = []
    if "## Remote I/O node registers" in io_text:
        part = io_text.split("## Remote I/O node registers")[1]
        for ln in part.splitlines():
            m = re.match(r"\|\s*(%\S+)\s*\|\s*(\w+)\s*\|\s*(\w+)\s*\|\s*(\d+)\s*\|", ln)
            if m:
                sysrows.append({"plc_address": m.group(1), "plc_tag": m.group(2), "table": m.group(3),
                                "index": m.group(4)})
    return Sources(
        d=d,
        index=_read_csv(committed.get("instrument_index.csv", "")),
        io=_read_csv(committed.get("io_list.csv", "")),
        system=sysrows,
        lines=_read_csv(committed.get("line_list.csv", "")),
        pid={p.stem: read_pid(p) for p in sorted((pid_dir / "drawings").glob("CW-PID-*.dxf"))},
        loops={p.stem: read_loop(p) for p in sorted((pid_dir / "loops").glob("CW-LD-*.dxf"))},
        st=st,
        iomap={s.plc_var: (s.table, s.index) for s in iomap.ALL},
        full_scale={"I_WeightRaw": iomap.WEIGHT_FULL_SCALE_G, "I_SpeedRaw": iomap.SPEED_FULL_SCALE_MM_S},
        hmi_words={v: n for n, v in tags.MW_VARS.items()},
        status_bits=set(tags.STATUS_BITS),
        alarms_py=[(a.bit, a.name, a.trip) for a in tags.ALARMS],
        committed=committed,
        fresh=fresh,
    )


# ------------------------------------------------------------------ checks

def _dups(items):
    return sorted(k for k, n in Counter(items).items() if n > 1)


def c01_index_unique(s):
    """Instrument index: tags valid, unique, loop column matches the tag."""
    err = []
    tags = [r["tag"] for r in s.index]
    for t in _dups(tags):
        err.append(f"duplicate tag {t} in instrument index")
    for r in s.index:
        if not TAG_RE.match(r["tag"]):
            err.append(f"bad tag format {r['tag']}")
        elif split_tag(r["tag"])[1] != r["loop"]:
            err.append(f"{r['tag']}: loop column {r['loop']} differs from tag")
    if not s.index:
        err.append("instrument index is empty")
    return err, len(tags)


def _pid_sheets(s):
    return {k: v for k, v in s.pid.items() if k != "CW-PID-000"}


def c02_pid_no_orphans(s):
    """P&IDs -> index: every drawn bubble is in the index, and drawn only once."""
    err = []
    idx = {r["tag"] for r in s.index}
    drawn = [t for v in _pid_sheets(s).values() for t, _ in v["tags"]]
    for t in _dups(drawn):
        err.append(f"{t} drawn more than once on the P&IDs")
    for sheet, v in _pid_sheets(s).items():
        for t, _ in v["tags"]:
            if t not in idx:
                err.append(f"{t} on {sheet} is not in the instrument index (orphan)")
    return err, len(drawn)


def c03_index_on_pid(s):
    """Index -> P&IDs: every instrument is drawn on the sheet the index names."""
    err = []
    for r in s.index:
        sheet = s.pid.get(r["pid_sheet"])
        if sheet is None:
            err.append(f"{r['tag']}: P&ID sheet {r['pid_sheet']} does not exist")
        elif r["tag"] not in [t for t, _ in sheet["tags"]]:
            err.append(f"{r['tag']} is not drawn on {r['pid_sheet']}")
    return err, len(s.index)


def c04_bubble_location(s):
    """Bubble symbol (plant / local panel / inside panel / PLC) matches the index location."""
    err = []
    loc = {r["tag"]: LOC_FROM_TEXT.get(r["location"]) for r in s.index}
    n = 0
    for sheet, v in _pid_sheets(s).items():
        for t, blk in v["tags"]:
            n += 1
            if t in loc and loc[t] != blk:
                err.append(f"{t} on {sheet}: symbol '{blk}' but index location '{loc[t]}'")
    for sheet, v in s.loops.items():
        for t, blk in v["locs"]:
            n += 1
            if t in loc and loc[t] != blk:
                err.append(f"{t} on {sheet}: symbol '{blk}' but index location '{loc[t]}'")
    return err, n


def c05_equipment_lines(s):
    """Equipment tags and line numbers drawn on their sheets; line list matches the drawings."""
    err = []
    for e in s.d["equipment"]:
        if e["tag"] not in s.pid.get(e["sheet"], {}).get("equip", []):
            err.append(f"equipment {e['tag']} not drawn on {e['sheet']}")
    listed = [r["line_no"] for r in s.lines]
    for t in _dups(listed):
        err.append(f"duplicate line number {t}")
    drawn = [(sh, ln) for sh, v in s.pid.items() for ln in v["lines"]]
    for t in _dups([ln for _, ln in drawn]):
        err.append(f"line number {t} labelled twice")
    for r in s.lines:
        if (r["pid_sheet"], r["line_no"]) not in drawn:
            err.append(f"line {r['line_no']} not labelled on {r['pid_sheet']}")
    for sh, ln in drawn:
        if ln not in listed:
            err.append(f"line {ln} on {sh} is not in the line list (orphan)")
        elif not re.fullmatch(r'\d+(/\d+)?"-[A-Z]{2}-\d{4}-[A-Z]\d', ln):
            err.append(f"line number {ln} does not follow SIZE-SERVICE-NUMBER-SPEC")
    return err, len(s.d["equipment"]) + len(listed)


def c06_interlocks_drawn(s):
    """Interlock diamonds: each defined interlock drawn once, on its sheet; none undefined."""
    err = []
    defined = {i["id"]: i["sheet"] for i in s.d["interlocks"]}
    drawn = [(sh, i) for sh, v in _pid_sheets(s).items() for i in v["ilk"]]
    for t in _dups([i for _, i in drawn]):
        err.append(f"interlock {t} drawn more than once")
    for sh, i in drawn:
        if i not in defined:
            err.append(f"interlock {i} on {sh} is not defined (orphan)")
        elif defined[i] != sh:
            err.append(f"interlock {i} drawn on {sh}, defined for {defined[i]}")
    for i, sh in defined.items():
        if (sh, i) not in drawn:
            err.append(f"interlock {i} missing on {sh}")
    return err, len(defined)


def c07_loop_sheets(s):
    """Loop sheets <-> index: each loop with wiring has a sheet showing exactly its members."""
    err = []
    members: dict[str, set] = {}
    for r in s.index:
        members.setdefault(r["loop"], set()).add(r["tag"])
    wired_loops = {r["loop"] for r in s.index if r["io_type"]}
    for loop in sorted(wired_loops):
        no = loop_sheet_no(loop)
        if no not in s.loops:
            err.append(f"loop {loop} has wired I/O but no loop sheet {no}")
    for no, v in s.loops.items():
        loop = no.rsplit("-", 1)[1]
        if v["dwg_no"] != no:
            err.append(f"{no}: title block says {v['dwg_no']}")
        shown = set(v["tags"]) | {r.get("tag") for r in v["rows"]}
        for t in _dups(v["tags"]):
            err.append(f"{no}: {t} drawn twice")
        for t in sorted(shown - members.get(loop, set())):
            err.append(f"{no}: {t} is not a member of loop {loop} in the index (orphan)")
        for t in sorted(members.get(loop, set()) - shown):
            err.append(f"{no}: loop member {t} missing")
    for r in s.index:
        if r["loop_sheet"] and r["loop_sheet"] not in s.loops:
            err.append(f"{r['tag']}: loop sheet {r['loop_sheet']} does not exist")
        if r["io_type"] and not r["loop_sheet"]:
            err.append(f"{r['tag']}: wired but no loop sheet in the index")
    return err, len(s.loops)


def _io_key(r):
    return {
        "tag": r["tag"], "plc_tag": r["plc_tag"], "plc_address": r["plc_address"],
        "branch_cable": r["branch_cable"], "jb_terms": r["jb_terms"], "multicore_pair": r["multicore_pair"],
        "marshalling": r["marshalling"].split(":", 1)[1], "signal": r["signal"],
        "card": f"S{r['rio_slot']} {r['io_type']} CH{r['rio_ch']} T{r['card_terms']}",
    }


def c08_loop_vs_io(s):
    """Loop sheet connection tables <-> I/O list: terminals, cables, card, tag and address agree."""
    err = []
    io_by_tag = {r["tag"]: _io_key(r) for r in s.io}
    n = 0
    for no, v in s.loops.items():
        for row in v["rows"]:
            if "tag" not in row or row["tag"] == "TAG":
                continue
            n += 1
            ref = io_by_tag.get(row["tag"])
            if ref is None:
                err.append(f"{no}: {row['tag']} not in the I/O list")
                continue
            for k in ("plc_tag", "plc_address", "branch_cable", "jb_terms", "multicore_pair", "marshalling",
                      "card", "signal"):
                if row.get(k) != ref[k]:
                    err.append(f"{no}: {row['tag']} {k} '{row.get(k)}' != I/O list '{ref[k]}'")
    tagged = {row.get("tag") for v in s.loops.values() for row in v["rows"]}
    for t in io_by_tag:
        if t not in tagged:
            err.append(f"I/O point {t} has no row on any loop sheet")
    return err, n


def c09_io_vs_index(s):
    """I/O list <-> instrument index; no duplicate address, channel, terminal, pair or cable."""
    err = []
    idx = {r["tag"]: r for r in s.index if r["io_type"]}
    io_tags = [r["tag"] for r in s.io]
    for t in _dups(io_tags):
        err.append(f"{t} twice in the I/O list")
    for r in s.io:
        i = idx.get(r["tag"])
        if i is None:
            err.append(f"I/O point {r['tag']} is not a wired instrument in the index (orphan)")
            continue
        for a, b in (("plc_tag", "plc_tag"), ("plc_address", "plc_address"), ("io_type", "io_type"),
                     ("signal", "signal")):
            if r[a] != i[b]:
                err.append(f"{r['tag']}: I/O list {a} '{r[a]}' != index '{i[b]}'")
        if f"S{r['rio_slot']} CH{r['rio_ch']}" != i["rio_slot_ch"]:
            err.append(f"{r['tag']}: RIO slot/channel differs from the index")
    for t in sorted(set(idx) - set(io_tags)):
        err.append(f"wired instrument {t} missing from the I/O list")
    for col in ("plc_address", "plc_tag", "marshalling", "jb_terms", "multicore_pair", "branch_cable"):
        for v in _dups([r[col] for r in s.io]):
            err.append(f"duplicate {col} {v} in the I/O list")
    for v in _dups([(r["rio_slot"], r["rio_ch"]) for r in s.io]):
        err.append(f"RIO slot/channel {v} used twice")
    return err, len(s.io)


def c10_io_vs_plc(s):
    """I/O list -> PLC program: each point declared AT the same address with the right type."""
    err = []
    pref = {"DI": "%IX", "DO": "%QX", "AI": "%IW", "AO": "%QW"}
    for r in s.io + [dict(x, io_type={"di": "DI", "co": "DO", "ir": "AI", "hr": "AO"}[x["table"]]) for x in s.system]:
        loc = s.st.located.get(r["plc_tag"])
        if loc is None:
            err.append(f"{r['plc_tag']} ({r.get('tag', 'system')}) not declared in the PLC program")
            continue
        if loc[0] != r["plc_address"]:
            err.append(f"{r['plc_tag']}: I/O list {r['plc_address']} but ST AT {loc[0]}")
        if not r["plc_address"].startswith(pref[r["io_type"]]):
            err.append(f"{r['plc_tag']}: {r['io_type']} point at {r['plc_address']}")
        want = "BOOL" if r["io_type"] in ("DI", "DO") else "INT"
        if loc[1] != want:
            err.append(f"{r['plc_tag']}: declared {loc[1]}, expected {want}")
    return err, len(s.io) + len(s.system)


def c11_plc_no_orphans(s):
    """PLC program -> I/O list: no hardware I/O variable without an I/O list entry."""
    err = []
    hw = {n: a for n, (a, _) in s.st.located.items() if a.startswith(("%IX", "%QX", "%IW", "%QW"))}
    known = {r["plc_tag"] for r in s.io} | {r["plc_tag"] for r in s.system}
    for n in sorted(set(hw) - known):
        err.append(f"ST variable {n} AT {hw[n]} is not in the I/O list (orphan)")
    for v in _dups(hw.values()):
        err.append(f"two ST variables AT {v}")
    return err, len(hw)


def c12_iomap(s):
    """I/O list <-> remote I/O map used by the plant model and the HMI (cell/iomap.py)."""
    err = []
    tbl = {"DI": "di", "DO": "co", "AI": "ir", "AO": "hr"}
    seen = set()
    for r in s.io:
        m = s.iomap.get(r["plc_tag"])
        seen.add(r["plc_tag"])
        if m is None:
            err.append(f"{r['plc_tag']} ({r['tag']}) missing in cell/iomap.py")
        elif m != (tbl[r["io_type"]], int(r["rio_ch"])):
            err.append(f"{r['plc_tag']}: iomap {m} but I/O list {tbl[r['io_type']]} {r['rio_ch']}")
    for r in s.system:
        seen.add(r["plc_tag"])
        if s.iomap.get(r["plc_tag"]) != (r["table"], int(r["index"])):
            err.append(f"system register {r['plc_tag']} differs from cell/iomap.py")
    for v in sorted(set(s.iomap) - seen):
        err.append(f"cell/iomap.py signal {v} not in the I/O list (orphan)")
    return err, len(s.iomap)


def c13_hmi(s):
    """HMI tags of each instrument exist in cell/tags.py and at the same %MW in the PLC program."""
    err = []
    n = 0
    for r in s.index:
        for h in r["hmi"].split():
            n += 1
            word, _, bit = h.partition(":")
            if word not in s.hmi_words:
                err.append(f"{r['tag']}: HMI word {word} not in cell/tags.py")
                continue
            loc = s.st.located.get(word)
            if loc is None or loc[0] != f"%MW{s.hmi_words[word]}":
                err.append(f"{r['tag']}: {word} is %MW{s.hmi_words[word]} on the HMI but {loc} in ST")
            if bit and bit not in s.status_bits:
                err.append(f"{r['tag']}: status bit {bit} not in cell/tags.py STATUS_BITS")
    return err, n


def c14_functions_ranges(s):
    """PLC function blocks named in the index exist; AI ranges = ST scaling = iomap full scale."""
    err = []
    n = 0
    for ins in s.d["instruments"]:
        inst = ins.get("st_instance")
        if inst:
            n += 1
            if inst not in s.st.fb_types:
                err.append(f"{ins['tag']}: instance {inst} not declared in the PLC program")
        io = ins.get("io") or {}
        if io.get("scale_fb"):
            n += 1
            row = next((r for r in s.index if r["tag"] == ins["tag"]), None)
            call = s.st.calls.get(io["scale_fb"])
            if call is None or call.args.get("Raw") != io["st"]:
                err.append(f"{ins['tag']}: {io['scale_fb']} does not scale {io['st']}")
                continue
            st_rng = f"{float(call.args['EuMin']):g}-{float(call.args['EuMax']):g}"
            if row is None or row["range"] != st_rng:
                err.append(f"{ins['tag']}: index range {row and row['range']} != ST scaling {st_rng}")
            fs = s.full_scale.get(io["st"])
            if fs is None or float(call.args["EuMax"]) != fs:
                err.append(f"{ins['tag']}: iomap full scale {fs} != ST EuMax {call.args['EuMax']}")
    return err, n


def c15_alarms(s):
    """Alarm set, bits and trip class agree: plant.yaml, alarm list, cell/tags.py, PLC program."""
    from .stsrc import alarm_calls
    err = []
    py = {name: (bit, trip) for bit, name, trip in s.alarms_py}
    if set(py) != set(s.d["alarms"]):
        err.append(f"alarm set differs: tags.py only {sorted(set(py) - set(s.d['alarms']))}, "
                   f"plant.yaml only {sorted(set(s.d['alarms']) - set(py))}")
    calls = alarm_calls(s.st)
    st_bits = {v["bit"]: v for v in calls.values()}
    mask = s.st.constants["TRIP_MASK"]
    for name, (bit, trip) in py.items():
        if bit not in st_bits:
            err.append(f"{name}: bit {bit} has no FB_Alarm instance in ST")
            continue
        if st_bits[bit]["ack_bit"] != bit:
            err.append(f"{name}: acknowledged by H_AckMask bit {st_bits[bit]['ack_bit']}, expected {bit}")
        if bool(mask >> bit & 1) != trip:
            err.append(f"{name}: trip={trip} in cell/tags.py but TRIP_MASK bit {bit} = {mask >> bit & 1}")
    for v in _dups([b for b, _, _ in s.alarms_py]):
        err.append(f"alarm bit {v} used twice")
    known = {r["tag"] for r in s.index} | {e["tag"] for e in s.d["equipment"]}
    for name, meta in s.d["alarms"].items():
        for t in [meta["tag"]] if isinstance(meta["tag"], str) else meta["tag"]:
            if t not in known:
                err.append(f"alarm {name}: tag {t} unknown")
    al = _read_csv(s.committed.get("alarm_list.csv", ""))
    for r in al:
        if r["name"] not in py or int(r["bit"]) != py[r["name"]][0] or (r["class"] == "trip") != py[r["name"]][1]:
            err.append(f"alarm list row {r['name']} bit {r['bit']} {r['class']} disagrees with cell/tags.py")
    if len(al) != len(py):
        err.append(f"alarm list has {len(al)} rows, cell/tags.py {len(py)}")
    return err, len(py)


def c16_interlocks_logic(s):
    """Interlock terms in plant.yaml = terms of the ST expression; outputs really use them."""
    err = []
    n = 0
    tags = {r["tag"] for r in s.index} | {e["tag"] for e in s.d["equipment"]}
    for ilk in s.d["interlocks"]:
        n += 1
        if ilk.get("hardwired"):
            for t in ilk["causes"] + [a["tag"] for a in ilk["acts_on"]]:
                if t not in tags:
                    err.append(f"{ilk['id']}: {t} unknown")
            continue
        var = ilk["st_var"]
        if var not in s.st.assigns:
            err.append(f"{ilk['id']}: {var} not assigned in the PLC program")
            continue
        try:
            st_terms = {t for t, _ in s.st.terms(var)}
        except ValueError as exc:
            err.append(f"{ilk['id']}: {exc}")
            continue
        yaml_terms = set(ilk["terms"])
        if st_terms != yaml_terms:
            err.append(f"{ilk['id']} {var}: ST terms {sorted(st_terms)} != documented {sorted(yaml_terms)}")
        for a in ilk["acts_on"]:
            if a["tag"] not in tags:
                err.append(f"{ilk['id']}: acts on unknown tag {a['tag']}")
            if s.st.statement_with(a["via"], var) is None:
                err.append(f"{ilk['id']}: no ST statement where {a['via']} uses {var}")
        for t, desc in ilk["terms"].items():
            m = re.match(r"([A-Z]{1,4}-\d{3}[A-Z]?)", desc)
            if m and m.group(1) not in tags:
                err.append(f"{ilk['id']}: term {t} names unknown tag {m.group(1)}")
    return err, n


def c17_docs_current(s):
    """Committed lists, matrix and narrative equal a fresh build from plant.yaml and the PLC program."""
    err = []
    if "_error" in s.fresh:
        return [f"cannot rebuild the documents from the code: {s.fresh['_error']}"], 0
    for name, text in s.fresh.items():
        if s.committed.get(name) != text:
            err.append(f"{name} is out of date with plant.yaml / the PLC program (run python -m instr.build)")
    for name in sorted(set(s.committed) - set(s.fresh)):
        err.append(f"{name} is not produced by the build (orphan file)")
    return err, len(s.fresh)


def c18_signal_types(s):
    """Signal type, card, channel range and cable class agree for every I/O point."""
    err = []
    sig = {"AI": "4-20 mA", "AO": "0-10 V", "DI": "24 VDC", "DO": "24 VDC"}
    cards = s.d["io_cards"]
    for r in s.io:
        t = r["io_type"]
        if not r["signal"].startswith(sig[t]):
            err.append(f"{r['tag']}: {t} point with signal '{r['signal']}'")
        if int(r["rio_slot"]) != cards[t]["slot"]:
            err.append(f"{r['tag']}: {t} point in slot {r['rio_slot']}, card is in slot {cards[t]['slot']}")
        if not 0 <= int(r["rio_ch"]) < cards[t]["channels"]:
            err.append(f"{r['tag']}: channel {r['rio_ch']} outside the {cards[t]['channels']}-channel card")
        cls = r["multicore_pair"].split()[0][-1]
        if (cls == "A") != (t in ("AI", "AO")):
            err.append(f"{r['tag']}: {t} signal in multicore class {cls} (analogue and discrete are separated)")
    return err, len(s.io)


CHECKS = [c01_index_unique, c02_pid_no_orphans, c03_index_on_pid, c04_bubble_location, c05_equipment_lines,
          c06_interlocks_drawn, c07_loop_sheets, c08_loop_vs_io, c09_io_vs_index, c10_io_vs_plc,
          c11_plc_no_orphans, c12_iomap, c13_hmi, c14_functions_ranges, c15_alarms, c16_interlocks_logic,
          c17_docs_current, c18_signal_types]


def run(s: Sources) -> list[dict]:
    res = []
    for fn in CHECKS:
        try:
            err, n = fn(s)
        except Exception as exc:  # a broken source must fail the check, not crash it
            err, n = [f"{type(exc).__name__}: {exc}"], 0
        res.append({"id": fn.__name__.split("_")[0].upper(), "check": fn.__doc__.strip().splitlines()[0],
                    "items": n, "errors": err, "ok": not err})
    return res


def report(res, s: Sources) -> tuple[str, str]:
    n_ok = sum(r["ok"] for r in res)
    lines = ["# Instrumentation consistency check", "",
             f"{n_ok} of {len(res)} checks passed. Sources read back: {len(_pid_sheets(s))} P&ID sheets "
             f"(DXF), {len(s.loops)} loop sheets (DXF), instrument index ({len(s.index)} tags), I/O list "
             f"({len(s.io)} wired points + {len(s.system)} node registers), PLC program "
             f"({len(s.st.located)} located variables), cell/iomap.py, cell/tags.py.", "",
             "| Check | What is cross-checked | Items | Result |", "|---|---|---|---|"]
    for r in res:
        lines.append(f"| {r['id']} | {r['check']} | {r['items']} | {'PASS' if r['ok'] else 'FAIL'} |")
    bad = [r for r in res if not r["ok"]]
    if bad:
        lines += ["", "## Failures", ""]
        for r in bad:
            lines += [f"- {r['id']}: {e}" for e in r["errors"]]
    md = "\n".join(lines) + "\n"
    js = json.dumps({"passed": n_ok, "total": len(res),
                     "checks": [{k: r[k] for k in ("id", "check", "items", "ok", "errors")} for r in res]},
                    indent=1) + "\n"
    return md, js


def main(argv=None) -> int:
    s = collect()
    res = run(s)
    md, js = report(res, s)
    out = OUT / "qa"
    out.mkdir(parents=True, exist_ok=True)
    (out / "consistency_report.md").write_text(md, encoding="utf-8")
    (out / "consistency_report.json").write_text(js, encoding="utf-8")
    for r in res:
        print(f"{'PASS' if r['ok'] else 'FAIL'}  {r['id']}  {r['check']} ({r['items']})")
        for e in r["errors"]:
            print(f"        {e}")
    return 0 if all(r["ok"] for r in res) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
