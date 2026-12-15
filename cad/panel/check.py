"""Consistency checker: I/O map (cell/iomap.py) vs panel design vs generated drawings.

    python -m cad.panel.check      # exit 1 on any mismatch; writes cad/panel/out/panel_check.json

Rules:
  1. Every signal in cell/iomap.py has exactly one entry in the panel I/O
     assignment (cad/panel/data.py) with the same IEC address, on a card
     whose Modbus table and channel give that address. No extra entries.
  2. Every signal's tag appears exactly once across the wiring sheets, as
     an I/O-layer text "<tag> <address> <terminal>", on the sheet of its card,
     with the address from cell/iomap.py and the terminal from the assignment.
     No unknown I_/Q_ tags appear on any sheet, and no tag text appears
     outside the I/O layer except in the terminal plan sheet.
  3. In the terminal plan (sheet 10 and terminal_plan.csv) every field-wired
     signal sits on exactly one terminal (the one in the assignment); signals
     wired inside the panel and the node's process-data words sit on none.
     No terminal level is used twice.
  4. Every wired signal's wire number (address without '%') is in the wire list.
  5. The backplate layout check passes.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

import ezdxf

from cad.panel import data as P
from cad.panel import layout
from cell import iomap

OUT = Path(__file__).resolve().parent / "out"
TAG_RE = re.compile(r"^[IQ]_[A-Za-z0-9]+$")
IO_SHEET_NO = {"-A1": 5, "-A2": 6, "-A3": 7, "-A4": 8, "-A5": 9}
TERMINAL_SHEET = 10


def read_io_texts(sheets_dir: Path) -> list[dict]:
    """All I/O-layer texts on all sheets, plus any other text that looks like a tag."""
    found = []
    for f in sorted(sheets_dir.glob("*.dxf")):
        sheet = int(f.name.split("_")[0])
        doc = ezdxf.readfile(f)
        for e in doc.modelspace().query("TEXT MTEXT"):
            s = e.dxf.text if e.dxftype() == "TEXT" else e.plain_text()
            parts = s.split()
            if e.dxf.layer == "IO":
                found.append({"sheet": sheet, "text": s, "parts": parts, "io_layer": True})
            elif any(TAG_RE.match(p) for p in parts):
                found.append({"sheet": sheet, "text": s, "parts": parts, "io_layer": False})
    return found


def read_terminal_plan(path: Path) -> list[dict]:
    with path.open() as f:
        return list(csv.DictReader(f))


def read_wire_list(path: Path) -> set[str]:
    with path.open() as f:
        return {r["wire"] for r in csv.DictReader(f)}


def run(sheets_dir: Path = OUT / "sheets", terminal_csv: Path = OUT / "terminal_plan.csv",
        wire_csv: Path = OUT / "wire_list.csv", io_points: list[P.IOPoint] | None = None,
        signals: list | None = None, write: bool = True) -> dict:
    io_points = P.IO if io_points is None else io_points
    signals = iomap.ALL if signals is None else signals
    errors: list[str] = []
    sig = {s.plc_var: s for s in signals}

    # 1. assignment vs iomap
    counts = Counter(p.plc_var for p in io_points)
    for var, n in counts.items():
        if n > 1:
            errors.append(f"assignment: {var} assigned {n} times")
    pts = {p.plc_var: p for p in io_points}
    for var, s in sig.items():
        p = pts.get(var)
        if p is None:
            errors.append(f"assignment: {var} ({s.plc_address}) missing")
            continue
        if p.address != s.plc_address:
            errors.append(f"assignment: {var} address {p.address} != iomap {s.plc_address}")
        if p.card is not None:
            card = P.CARD_BY_TAG.get(p.card)
            if card is None:
                errors.append(f"assignment: {var} on unknown card {p.card}")
            elif card.table != s.table or card.first_index + p.channel != s.index:
                errors.append(f"assignment: {var} on {p.card} ch{p.channel} does not give Modbus {s.table}{s.index}")
            elif not 0 <= p.channel < card.channels:
                errors.append(f"assignment: {var} channel {p.channel} outside {p.card}")
        if (p.location == "field") != (p.terminal is not None):
            errors.append(f"assignment: {var} location {p.location} but terminal {p.terminal}")
    for var in pts:
        if var not in sig:
            errors.append(f"assignment: {var} is not in cell/iomap.py")
    used_ch = Counter((p.card, p.channel) for p in io_points if p.card)
    for (card, ch), n in used_ch.items():
        if n > 1:
            errors.append(f"assignment: {card} ch{ch} used {n} times")

    # 2. drawings
    texts = read_io_texts(sheets_dir)
    seen: dict[str, list[dict]] = {}
    on_tplan: Counter = Counter()
    for t in texts:
        if t["sheet"] == TERMINAL_SHEET and not t["io_layer"]:
            for part in t["parts"]:
                if TAG_RE.match(part):
                    on_tplan[part] += 1
            continue
        if not t["io_layer"]:
            for part in t["parts"]:
                if TAG_RE.match(part):
                    errors.append(f"drawing: tag-like text '{t['text']}' on sheet {t['sheet']} outside the IO layer")
            continue
        var = t["parts"][0]
        if var not in sig:
            errors.append(f"drawing: unknown tag {var} on sheet {t['sheet']}")
            continue
        seen.setdefault(var, []).append(t)
    for var, s in sig.items():
        hits = seen.get(var, [])
        if len(hits) != 1:
            errors.append(f"drawing: {var} appears {len(hits)} times (sheets {[h['sheet'] for h in hits]})")
            continue
        h = hits[0]
        if len(h["parts"]) != 3:
            errors.append(f"drawing: malformed I/O text '{h['text']}'")
            continue
        _, addr, term = h["parts"]
        if addr != s.plc_address:
            errors.append(f"drawing: {var} drawn as {addr}, iomap says {s.plc_address}")
        p = pts.get(var)
        if p is not None:
            want_sheet = IO_SHEET_NO[p.card or "-A1"]
            if h["sheet"] != want_sheet:
                errors.append(f"drawing: {var} on sheet {h['sheet']}, its card {p.card} is on sheet {want_sheet}")
            if term != (p.terminal or "-"):
                errors.append(f"drawing: {var} drawn at terminal {term}, assignment says {p.terminal or '-'}")

    # 3. terminal plan (sheet and CSV)
    for var in set(on_tplan) | set(sig):
        p = pts.get(var)
        want = 1 if (p is not None and p.terminal) else 0
        if var not in sig:
            errors.append(f"terminal sheet: unknown tag {var}")
        elif on_tplan[var] != want:
            errors.append(f"terminal sheet: {var} appears {on_tplan[var]} times, expected {want}")
    rows = read_terminal_plan(terminal_csv)
    lv = Counter((r["strip"], r["terminal"], r["level"]) for r in rows)
    for k, n in lv.items():
        if n > 1:
            errors.append(f"terminals: {k[0]}:{k[1]} level {k[2]} listed {n} times")
    by_tag: dict[str, list[str]] = {}
    for r in rows:
        if r["tag"]:
            by_tag.setdefault(r["tag"], []).append(f"{r['strip']}:{r['terminal']}")
            if r["tag"] not in sig:
                errors.append(f"terminals: unknown tag {r['tag']} on {r['strip']}:{r['terminal']}")
    for var in sig:
        p = pts.get(var)
        got = by_tag.get(var, [])
        want = [p.terminal] if (p is not None and p.terminal) else []
        if sorted(got) != want:
            errors.append(f"terminals: {var} on {got or 'no terminal'}, expected {want or 'no terminal'}")

    # 4. wire numbers
    wires = read_wire_list(wire_csv)
    for p in io_points:
        if p.card is not None:
            w = p.address.lstrip("%").replace("X", "")
            if w not in wires:
                errors.append(f"wires: wire {w} for {p.plc_var} not in the wire list")

    # 5. layout
    lay = layout.place()
    for prob in lay["problems"]:
        errors.append(f"layout: {prob}")

    rep = {
        "ok": not errors,
        "errors": errors,
        "signals_in_iomap": len(sig),
        "io_texts_on_drawings": sum(len(v) for v in seen.values()),
        "field_signals_on_terminals": sum(1 for p in io_points if p.terminal),
        "panel_internal_signals": sum(1 for p in io_points if p.location == "panel"),
        "node_words_not_wired": sum(1 for p in io_points if p.location == "none"),
        "terminal_rows": len(rows),
        "wires": len(wires),
        "rail_fill_pct": {r["name"]: r["fill_pct"] for r in lay["rails"]},
        "layout_height_used_mm": lay["height_used"],
    }
    if write:
        (OUT / "panel_check.json").write_text(json.dumps(rep, indent=2) + "\n")
    return rep


def format_report(rep: dict) -> str:
    lines = [f"{k}: {v}" for k, v in rep.items() if k not in ("errors", "ok")]
    lines += [f"ERROR {e}" for e in rep["errors"]]
    lines.append("PANEL CHECK: PASS" if rep["ok"] else f"PANEL CHECK: FAIL ({len(rep['errors'])} errors)")
    return "\n".join(lines)


if __name__ == "__main__":
    r = run()
    print(format_report(r))
    sys.exit(0 if r["ok"] else 1)
