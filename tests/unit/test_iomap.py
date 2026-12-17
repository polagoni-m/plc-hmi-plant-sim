"""The Python I/O and tag maps must match the AT declarations in the PLC sources:
the ST files (program and the located globals in 99_config.st) and the
ladder program (PLCopen XML)."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from cell import iomap, tags
from cell.plcclient import decode

ROOT = Path(__file__).resolve().parents[2]
ST_MAIN = ROOT / "plc" / "st" / "10_prg_sort_cell.st"
LD_XML = ROOT / "plc" / "ld" / "plc.xml"
DECL = re.compile(r"^\s*(\w+)\s+AT\s+(%[A-Z]{2}[\d.]+)\s*:\s*(\w+)\s*;", re.MULTILINE)
NS = {"p": "http://www.plcopen.org/xml/tc6_0201"}


def located_in_ld() -> list[tuple[str, str, str]]:
    """Located variables of the ladder POU (not the copy of the globals)."""
    root = ET.parse(LD_XML).getroot()
    out = []
    for v in root.findall(".//p:pou/p:interface/p:localVars/p:variable[@address]", NS):
        typ = v.find("p:type/*", NS).tag.split("}")[1]
        out.append((v.get("name"), v.get("address"), typ))
    return out


@pytest.fixture(scope="module")
def located():
    decls = []
    for f in sorted((ROOT / "plc" / "st").glob("*.st")):
        decls += DECL.findall(f.read_text())
    decls += located_in_ld()
    addrs = [a for _, a, _ in decls]
    assert len(addrs) == len(set(addrs)), "an address is declared twice (matiec rejects that)"
    return {name: (addr, typ) for name, addr, typ in decls}


def test_every_field_signal_is_declared_at_its_address(located):
    for sig in iomap.ALL:
        assert sig.plc_var in located, f"{sig.plc_var} missing in ST"
        assert located[sig.plc_var][0] == sig.plc_address, sig


def test_no_undocumented_field_io_in_st(located):
    field = {n for n, (a, _) in located.items() if a.startswith(("%IX", "%QX", "%IW", "%QW"))}
    assert field == {s.plc_var for s in iomap.ALL}


def test_hmi_words_match(located):
    for n, var in tags.MW_VARS.items():
        assert located[var][0] == f"%MW{n}", var
    mw_in_st = {n for n, (a, _) in located.items() if a.startswith("%MW")}
    assert mw_in_st == set(tags.MW_VARS.values())


def test_bool_types(located):
    for sig in iomap.DI + iomap.CO:
        assert located[sig.plc_var][1] == "BOOL"
    for sig in iomap.IR + iomap.HR:
        assert located[sig.plc_var][1] == "INT"


def test_trip_mask_matches_st():
    src = ST_MAIN.read_text()
    m = re.search(r"TRIP_MASK\s*:\s*WORD\s*:=\s*16#([0-9A-Fa-f]+)", src)
    assert m and int(m.group(1), 16) == tags.TRIP_MASK


def test_alarm_bits_match_st_comments():
    src = ST_MAIN.read_text()
    found = {int(b): name for name, b in re.findall(r"(alm\w+)\s*:\s*FB_Alarm;\s*\(\*\s*bit\s+(\d+)", src)}
    assert sorted(found) == [a.bit for a in tags.ALARMS]


def test_openplc_address_formula():
    assert iomap.BY_NAME["pb_start"].plc_address == "%IX100.0"
    assert iomap.BY_NAME["pe_divert"].plc_address == "%IX101.0"
    assert iomap.BY_NAME["horn"].plc_address == "%QX100.6"
    assert iomap.BY_NAME["bin_in_place"].plc_address == "%IX102.1"
    assert iomap.BY_NAME["bin_lamp"].plc_address == "%QX101.0"
    assert iomap.BY_NAME["io_heartbeat"].plc_address == "%IW103"
    assert iomap.BY_NAME["loop_out"].plc_address == "%QW101"
    assert tags.mw(tags.MW_STEP) == 1034


def test_analog_conversion_round_trip():
    for g in (0.0, 500.0, 2000.0):
        ua = iomap.ua_from_value(g, iomap.WEIGHT_FULL_SCALE_G)
        assert iomap.value_from_ua(ua, iomap.WEIGHT_FULL_SCALE_G) == pytest.approx(g, abs=0.2)
    assert iomap.ua_from_value(-5, 100) == 4000 and iomap.ua_from_value(500, 100) == 20000


def test_decode_tag_block():
    regs = [0] * tags.MW_BLOCK_LEN
    regs[tags.MW_STEP] = 70
    regs[tags.MW_ALM_ACTIVE] = 1 << 4
    regs[tags.MW_ALM_UNACK] = (1 << 4) | (1 << 6)
    regs[tags.MW_MODE] = 1
    regs[tags.MW_JAM_ZONE] = 3
    regs[tags.MW_SPEED_REF] = 5317
    regs[tags.MW_TK_STATUS] = 0b10110
    regs[tags.MW_BIN_COUNT] = 7
    regs[tags.MW_BIN_CAP] = 40
    t = decode(regs)
    assert t["takeaway"] == {"permissive": False, "ready": True, "running": True, "fault": False,
                             "bin_full": True, "line_run": False, "bin_count": 7, "bin_capacity": 40}
    assert t["step_name"] == "DIVERT_EXTEND" and t["mode"] == "AUTO"
    states = {a["name"]: a["state"] for a in t["alarms"]}
    assert states == {"JAM": "ACTIVE_UNACK", "WEIGHT_SIGNAL": "RTN_UNACK"}
    assert t["jam_zone"] == "divert" and t["speed_ref_pct"] == pytest.approx(53.17)
