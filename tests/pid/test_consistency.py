"""The consistency check passes on the committed documents and fails when any link
between them, the PLC program, the remote I/O map or the HMI tag map is broken."""

import copy
import shutil
from pathlib import Path

import ezdxf
import pytest

from instr import qa
from instr.model import OUT, ROOT

ST_DIR = ROOT / "plc" / "st"


@pytest.fixture(scope="module")
def clean():
    return qa.collect()


@pytest.fixture
def src(clean):
    return copy.deepcopy(clean)


def failed(s):
    return {r["id"] for r in qa.run(s) if not r["ok"]}


def st_copy(tmp_path, old, new):
    d = tmp_path / "st"
    shutil.copytree(ST_DIR, d)
    p = d / "10_prg_sort_cell.st"
    text = p.read_text()
    assert old in text
    p.write_text(text.replace(old, new))
    return d


def test_committed_documents_pass_every_check(src):
    res = qa.run(src)
    assert all(r["ok"] for r in res), [(r["id"], r["errors"]) for r in res if not r["ok"]]
    assert len(res) == 18


# ------------------------------------------------------------------ P&IDs

def test_orphan_bubble_on_pid(src):
    src.pid["CW-PID-001"]["tags"].append(("TT-999", "local"))
    assert "C02" in failed(src)


def test_tag_drawn_twice(src):
    src.pid["CW-PID-002"]["tags"].append(("YS-303", "local"))
    assert "C02" in failed(src)


def test_instrument_missing_from_its_sheet(src):
    src.pid["CW-PID-001"]["tags"] = [t for t in src.pid["CW-PID-001"]["tags"] if t[0] != "YS-303"]
    assert "C03" in failed(src)


def test_wrong_bubble_symbol(src):
    tags = src.pid["CW-PID-001"]["tags"]
    i = next(k for k, t in enumerate(tags) if t[0] == "SIC-101")
    tags[i] = ("SIC-101", "local")
    assert "C04" in failed(src)


def test_equipment_missing(src):
    src.pid["CW-PID-002"]["equip"].remove("CY-401")
    assert "C05" in failed(src)


def test_line_number_missing(src):
    src.pid["CW-PID-002"]["lines"].remove('1/4"-IA-1003-A1')
    assert "C05" in failed(src)


def test_interlock_missing(src):
    src.pid["CW-PID-002"]["ilk"].remove("I-3")
    assert "C06" in failed(src)


def test_tag_changed_inside_the_dxf(tmp_path):
    """Edit the drawing itself: the check reads the bubble attributes back from the DXF."""
    pid = tmp_path / "pid"
    shutil.copytree(OUT, pid)
    path = pid / "drawings" / "CW-PID-001.dxf"
    doc = ezdxf.readfile(path)
    for e in doc.modelspace().query("INSERT[layer=='INSTR']"):
        at = {a.dxf.tag: a for a in e.attribs}
        if at["FUNC"].dxf.text == "YS" and at["LOOP"].dxf.text == "303":
            at["LOOP"].dxf.text = "309"
    doc.saveas(path)
    bad = failed(qa.collect(pid_dir=pid))
    assert {"C02", "C03"} <= bad


# ------------------------------------------------------------------ index, loop sheets, I/O list

def test_duplicate_tag_in_index(src):
    src.index.append(dict(src.index[0]))
    assert "C01" in failed(src)


def test_loop_sheet_missing(src):
    del src.loops["CW-LD-303"]
    assert "C07" in failed(src)


def test_orphan_tag_on_loop_sheet(src):
    src.loops["CW-LD-301"]["tags"].append("YS-302")
    assert "C07" in failed(src)


def test_loop_sheet_terminal_differs_from_io_list(src):
    row = next(r for r in src.loops["CW-LD-201"]["rows"] if r.get("tag") == "WT-201")
    row["jb_terms"] = "JB-101:X2:7/8"
    assert "C08" in failed(src)


def test_duplicate_address_in_io_list(src):
    src.io[1]["plc_address"] = src.io[0]["plc_address"]
    assert "C09" in failed(src)


def test_io_list_differs_from_index(src):
    row = next(r for r in src.io if r["tag"] == "PSL-403")
    row["plc_tag"] = "I_AirPressOk"
    assert {"C09", "C10"} <= failed(src)


def test_signal_type_mismatch(src):
    row = next(r for r in src.io if r["tag"] == "WT-201")
    row["signal"] = "24 VDC discrete"
    assert "C18" in failed(src)


# ------------------------------------------------------------------ PLC program

def test_plc_address_moved(tmp_path, src):
    st = st_copy(tmp_path, "I_PeExit       AT %IX101.1", "I_PeExit       AT %IX101.7")
    s = qa.collect(st_dir=st)
    assert "C10" in failed(s)


def test_undocumented_plc_input(tmp_path):
    st = st_copy(tmp_path, "    I_DivRetracted AT %IX101.6 : BOOL;",
                 "    I_DivRetracted AT %IX101.6 : BOOL;\n    I_Spare AT %IX101.7 : BOOL;")
    assert "C11" in failed(qa.collect(st_dir=st))


def test_interlock_term_removed_from_plc(tmp_path):
    st = st_copy(tmp_path, "RunPermissive := I_EStopOk AND I_GuardClosed AND IoOk",
                 "RunPermissive := I_EStopOk AND IoOk")
    bad = failed(qa.collect(st_dir=st))
    assert "C16" in bad and "C17" in bad  # documented terms and the C&E matrix are now wrong


def test_stop_removed_from_manual_permissive(tmp_path):
    st = st_copy(tmp_path, "(SeqStep = 0) AND NOT StopReq;", "(SeqStep = 0);")
    assert "C17" in failed(qa.collect(st_dir=st))


def test_setpoint_change_makes_documents_stale(tmp_path):
    st = st_copy(tmp_path, "T_JAM_BLOCKED  : TIME := T#1500ms", "T_JAM_BLOCKED  : TIME := T#2s")
    assert "C17" in failed(qa.collect(st_dir=st))


def test_trip_mask_differs_from_hmi_alarm_map(src):
    src.alarms_py = [(b, n, (not t) if n == "AIR_LOW" else t) for b, n, t in src.alarms_py]
    assert "C15" in failed(src)


def test_alarm_removed_from_hmi_map(src):
    src.alarms_py = [a for a in src.alarms_py if a[1] != "NO_PRODUCT"]
    assert "C15" in failed(src)


# ------------------------------------------------------------------ remote I/O map and HMI

def test_iomap_channel_differs(src):
    src.iomap["I_PeScan"] = ("di", 12)
    assert "C12" in failed(src)


def test_iomap_signal_not_documented(src):
    src.iomap["I_NewSensor"] = ("di", 15)
    assert "C12" in failed(src)


def test_hmi_word_missing(src):
    del src.hmi_words["H_Weight"]
    assert "C13" in failed(src)


def test_hmi_status_bit_unknown(src):
    src.status_bits.discard("pusher_extended")
    assert "C13" in failed(src)


def test_range_differs_from_plc_scaling(src):
    row = next(r for r in src.index if r["tag"] == "ST-101")
    row["range"] = "0-1200"
    assert "C14" in failed(src)


def test_narrative_edited_by_hand(src):
    src.committed["CONTROL_NARRATIVE.md"] = src.committed["CONTROL_NARRATIVE.md"].replace("Kp = 0.08", "Kp = 0.1")
    assert "C17" in failed(src)
