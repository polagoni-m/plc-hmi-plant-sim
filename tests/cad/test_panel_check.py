"""Panel consistency checker: passes on the committed drawing set, fails on each kind of mismatch."""

import csv
import dataclasses
import shutil
from pathlib import Path

import pytest

ezdxf = pytest.importorskip("ezdxf")

from cad.panel import check  # noqa: E402
from cad.panel import data as P  # noqa: E402
from cell import iomap  # noqa: E402

OUT = Path(check.__file__).resolve().parent / "out"


def run(**kw):
    return check.run(write=False, **kw)


def errors_with(rep, text):
    return [e for e in rep["errors"] if text in e]


@pytest.fixture
def tmp_out(tmp_path):
    shutil.copytree(OUT / "sheets", tmp_path / "sheets")
    shutil.copy(OUT / "terminal_plan.csv", tmp_path / "terminal_plan.csv")
    shutil.copy(OUT / "wire_list.csv", tmp_path / "wire_list.csv")
    return tmp_path


def run_tmp(tmp, **kw):
    return run(sheets_dir=tmp / "sheets", terminal_csv=tmp / "terminal_plan.csv", wire_csv=tmp / "wire_list.csv", **kw)


def test_committed_set_passes():
    rep = run()
    assert rep["ok"], rep["errors"]
    assert rep["signals_in_iomap"] == len(iomap.ALL)
    assert rep["io_texts_on_drawings"] == len(iomap.ALL)


def test_every_iomap_signal_is_assigned_once():
    names = [p.plc_var for p in P.IO]
    assert sorted(names) == sorted(s.plc_var for s in iomap.ALL)


def test_missing_assignment_fails():
    io = [p for p in P.IO if p.plc_var != "I_PeScan"]
    rep = run(io_points=io)
    assert errors_with(rep, "assignment: I_PeScan (%IX100.7) missing")


def test_duplicate_assignment_fails():
    rep = run(io_points=P.IO + [P.by_var()["Q_Horn"]])
    assert errors_with(rep, "Q_Horn assigned 2 times")


def test_wrong_address_fails():
    io = [dataclasses.replace(p, address="%IX100.5") if p.plc_var == "I_PeInfeed" else p for p in P.IO]
    rep = run(io_points=io)
    assert errors_with(rep, "I_PeInfeed address %IX100.5 != iomap %IX100.6")


def test_wrong_channel_fails():
    io = [dataclasses.replace(p, channel=7) if p.plc_var == "I_PeInfeed" else p for p in P.IO]
    rep = run(io_points=io)
    assert errors_with(rep, "I_PeInfeed on -A2 ch7 does not give Modbus di6")
    assert errors_with(rep, "-A2 ch7 used 2 times")


def test_terminal_moved_in_design_but_not_in_drawing_fails():
    io = [dataclasses.replace(p, terminal="X3:16") if p.plc_var == "I_PeExit" else p for p in P.IO]
    rep = run(io_points=io)
    assert errors_with(rep, "I_PeExit drawn at terminal X3:10, assignment says X3:16")
    assert errors_with(rep, "terminals: I_PeExit on ['X3:10'], expected ['X3:16']")


def test_signal_added_to_iomap_but_not_to_panel_fails():
    extra = iomap.Signal("pe_extra", "I_PeExtra", "di", 15, "Extra photo-eye")
    rep = run(signals=iomap.ALL + [extra])
    assert errors_with(rep, "assignment: I_PeExtra (%IX101.7) missing")
    assert errors_with(rep, "drawing: I_PeExtra appears 0 times")


def _edit_io_text(path: Path, var: str, new: str | None):
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    for e in msp.query("TEXT[layer=='IO']"):
        if e.dxf.text.split()[0] == var:
            if new is None:
                msp.delete_entity(e)
            else:
                e.dxf.text = new
    doc.saveas(path)


def test_tag_removed_from_drawing_fails(tmp_out):
    _edit_io_text(tmp_out / "sheets" / "06_di.dxf", "I_PeScan", None)
    rep = run_tmp(tmp_out)
    assert errors_with(rep, "drawing: I_PeScan appears 0 times")


def test_tag_drawn_twice_fails(tmp_out):
    f = tmp_out / "sheets" / "07_do.dxf"
    doc = ezdxf.readfile(f)
    doc.modelspace().add_text("I_PeScan %IX100.7 X3:8", dxfattribs={"layer": "IO"})
    doc.saveas(f)
    rep = run_tmp(tmp_out)
    assert errors_with(rep, "drawing: I_PeScan appears 2 times (sheets [6, 7])")


def test_wrong_address_on_drawing_fails(tmp_out):
    _edit_io_text(tmp_out / "sheets" / "08_ai.dxf", "I_WeightRaw", "I_WeightRaw %IW101 X5:1")
    rep = run_tmp(tmp_out)
    assert errors_with(rep, "I_WeightRaw drawn as %IW101, iomap says %IW100")


def test_unknown_tag_on_drawing_fails(tmp_out):
    f = tmp_out / "sheets" / "06_di.dxf"
    doc = ezdxf.readfile(f)
    doc.modelspace().add_text("I_Ghost %IX101.7 X3:16", dxfattribs={"layer": "IO"})
    doc.saveas(f)
    rep = run_tmp(tmp_out)
    assert errors_with(rep, "drawing: unknown tag I_Ghost")


def test_tag_on_two_terminals_fails(tmp_out):
    p = tmp_out / "terminal_plan.csv"
    rows = list(csv.DictReader(p.open()))
    dup = dict(next(r for r in rows if r["tag"] == "I_AirOk"), terminal="16")
    rows.append(dup)
    with p.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    rep = run_tmp(tmp_out)
    assert errors_with(rep, "terminals: I_AirOk on ['X3:6', 'X3:16'], expected ['X3:6']")


def test_internal_signal_on_a_terminal_fails(tmp_out):
    p = tmp_out / "terminal_plan.csv"
    rows = list(csv.DictReader(p.open()))
    for r in rows:
        if r["strip"] == "X3" and r["terminal"] == "16" and r["level"] == "1 signal":
            r["tag"] = "I_EStopOk"
    with p.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    rep = run_tmp(tmp_out)
    assert errors_with(rep, "terminals: I_EStopOk on ['X3:16'], expected no terminal")


def test_missing_wire_number_fails(tmp_out):
    p = tmp_out / "wire_list.csv"
    rows = [r for r in csv.DictReader(p.open()) if r["wire"] != "Q100.6"]
    with p.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    rep = run_tmp(tmp_out)
    assert errors_with(rep, "wire Q100.6 for Q_Horn not in the wire list")


def test_bom_has_no_part_numbers():
    with (OUT / "bom.csv").open() as f:
        assert {r["manufacturer_pn"] for r in csv.DictReader(f)} == {"not selected"}
