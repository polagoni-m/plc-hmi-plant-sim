"""Load instr/plant.yaml and derive the wiring data (addresses, terminals, cables).

Everything that follows from a rule (PLC address from card channel, terminal numbers
from pair and channel, cable numbers from tags) is computed here once, and the
drawings, lists and checks all use these derived records.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).with_name("plant.yaml")
OUT = ROOT / "docs" / "pid"

TAG_RE = re.compile(r"^([A-Z]{1,4})-(\d{3})([A-Z]?)$")
ANALOG = ("AI", "AO")
SIGNAL = {"AI": "4-20 mA", "AO": "0-10 V", "DI": "24 VDC discrete", "DO": "24 VDC discrete"}
CORES = {"A": "1 pr x 1.0 mm2, individually shielded", "D": "2 x 1.0 mm2"}
MULTICORE_PAIRS = {"A": 4, "D": 8}


def split_tag(tag: str) -> tuple[str, str, str]:
    m = TAG_RE.match(tag)
    if not m:
        raise ValueError(f"bad instrument tag {tag!r}")
    return m.group(1), m.group(2), m.group(3)


def plc_address(io_type: str, ch: int) -> str:
    if io_type in ("DI", "DO"):
        byte, bit = divmod(ch, 8)
        return f"{'%IX' if io_type == 'DI' else '%QX'}{100 + byte}.{bit}"
    return f"{'%IW' if io_type == 'AI' else '%QW'}{100 + ch}"


def table_address(table: str, index: int) -> str:
    io_type = {"di": "DI", "co": "DO", "ir": "AI", "hr": "AO"}[table]
    return plc_address(io_type, index)


@dataclass
class Wiring:
    """One wired I/O point from the device to the PLC tag."""
    tag: str
    io_type: str
    ch: int
    st: str
    address: str
    signal: str
    slot: int
    card: str
    card_terms: tuple[str, str]
    marsh_strip: str
    marsh_terms: tuple[str, str]
    jb: str
    jb_strip: str
    jb_terms: tuple[str, str]
    branch_cable: str
    branch_cores: str
    multicore: str
    pair: int
    device: str
    device_terms: tuple[str, str]


def card_terms(io_type: str, ch: int) -> tuple[str, str]:
    """Card terminals for core 1 / core 2 of the pair."""
    if io_type == "DI":
        return ("+24V DI", str(ch + 1))  # core 1 = sensor supply, core 2 = input
    if io_type == "DO":
        return (str(ch + 1), "0V DO")  # core 1 = output, core 2 = common
    return (str(2 * ch + 1), str(2 * ch + 2))


def load(path: Path = DATA) -> dict:
    with open(path, encoding="utf-8") as f:
        d = yaml.safe_load(f)
    marsh = d["marshalling"]
    wiring = []
    for ins in d["instruments"]:
        ins["func"], ins["loop"], ins["suffix"] = split_tag(ins["tag"])
        io = ins.get("io")
        if not io:
            continue
        cls = "A" if io["type"] in ANALOG else "D"
        card = d["io_cards"][io["type"]]
        ch, pair = io["ch"], ins["pair"]
        jb = ins["jb"]
        wiring.append(Wiring(
            tag=ins["tag"], io_type=io["type"], ch=ch, st=io["st"],
            address=plc_address(io["type"], ch), signal=ins.get("signal", SIGNAL[io["type"]]),
            slot=card["slot"], card=card["model"], card_terms=card_terms(io["type"], ch),
            marsh_strip=f"{marsh}:X-{io['type']}", marsh_terms=(str(2 * ch + 1), str(2 * ch + 2)),
            jb=jb, jb_strip=f"{jb}:X{'2' if cls == 'A' else '1'}",
            jb_terms=(str(2 * pair - 1), str(2 * pair)),
            branch_cable=f"C-{ins['tag'].replace('-', '')}", branch_cores=CORES[cls],
            multicore=f"MC-{jb.replace('-', '')}-{cls}", pair=pair,
            device=ins.get("device", ins["tag"]), device_terms=tuple(ins["device_terms"]),
        ))
    d["wiring"] = wiring
    d["by_tag"] = {i["tag"]: i for i in d["instruments"]}
    d["wiring_by_tag"] = {w.tag: w for w in wiring}
    return d


def loops(d: dict) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for ins in d["instruments"]:
        out.setdefault(ins["loop"], []).append(ins)
    return out


def loop_sheet_no(loop: str) -> str:
    return f"CW-LD-{loop}"


def multicores(d: dict) -> dict[str, dict]:
    out = {}
    for w in d["wiring"]:
        cls = w.multicore[-1]
        mc = out.setdefault(w.multicore, {"from": w.jb, "to": d["marshalling"], "cls": cls,
                                          "pairs": MULTICORE_PAIRS[cls], "used": []})
        mc["used"].append(w.pair)
    return out
