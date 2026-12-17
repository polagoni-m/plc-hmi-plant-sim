"""The ladder program: PLCopen XML up to date, well formed, consistent with
the configuration globals; diagrams up to date."""

import importlib.util
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LD_XML = ROOT / "plc" / "ld" / "plc.xml"
CONFIG = ROOT / "plc" / "st" / "99_config.st"
NS = {"p": "http://www.plcopen.org/xml/tc6_0201"}


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_plcopen_xml_is_current():
    assert LD_XML.read_text() == _load("gen_ladder").render(), "run: python tools/gen_ladder.py"


def test_body_is_ladder_with_all_rungs():
    root = ET.parse(LD_XML).getroot()
    pou = root.find(".//p:pou[@name='PRG_Takeaway']", NS)
    ld = pou.find("p:body/p:LD", NS)
    assert ld is not None
    comments = [c.find("p:content", NS)[0].text for c in ld.findall("p:comment", NS)]
    assert len(comments) == 13 and comments[0].startswith("Rung 1:")
    kinds = {e.tag.split("}")[1] for e in ld}
    assert {"leftPowerRail", "rightPowerRail", "contact", "coil", "block"} <= kinds
    types = {b.get("typeName") for b in ld.findall("p:block", NS)}
    assert types == {"TON", "TOF", "CTU"}
    storage = {c.get("storage") for c in ld.findall("p:coil", NS)}
    assert {"set", "reset"} <= storage
    assert ld.findall("p:contact[@edge='rising']", NS)


def test_every_connection_points_to_an_element():
    ld = ET.parse(LD_XML).getroot().find(".//p:LD", NS)
    ids = {e.get("localId") for e in ld}
    refs = [c.get("refLocalId") for c in ld.iter("{%s}connection" % NS["p"])]
    assert refs and set(refs) <= ids


def test_externals_match_config_globals():
    """The ladder's VAR_EXTERNAL list and the globals in 99_config.st agree."""
    root = ET.parse(LD_XML).getroot()
    ext = {v.get("name") for v in root.findall(".//p:pou/p:interface/p:externalVars/p:variable", NS)}
    src = CONFIG.read_text()
    block = src[src.index("VAR_GLOBAL") : src.index("END_VAR")]
    glob = set(re.findall(r"^\s*(\w+)\s*(?:AT\s+%\S+\s*)?:", block, re.MULTILINE))
    assert ext == glob
    assert "PROGRAM Takeaway WITH MainTask : PRG_Takeaway;" in src
