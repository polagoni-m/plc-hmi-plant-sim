"""Small ladder-diagram (LD) builder that writes PLCopen XML (TC6 v2.01).

The rungs of the reject take-away program are written in Python
(``plc/ld/takeaway.py``) with the helpers below, laid out on a grid and saved
as a PLCopen XML project, the file format of the OpenPLC Editor (and
Beremiz). That XML is the PLC source: the Docker build turns it into ST with
``xml2st`` (the OpenPLC Editor's PLCopen XML -> ST generator) and compiles it
with matiec together with the ST program.

The XML carries the full graphical layout (element positions and wire
polylines), and ``tools/render_ladder.py`` draws the diagrams from it.

Building blocks of a rung
  NO("x")  normally open contact        NC("x")  normally closed contact
  PC("x")  rising-edge contact (|P|)
  Ser(a, b, ...)  series                Par(a, b, ...)  parallel branches
  Coil("y"), SetCoil("y"), ResetCoil("y")
  Block("TON", "tonX", inputs={"IN": <network>, "PT": "T#1s"},
        outputs={"Q": [coils], "ET": "var"})

A rung is ``Rung(comment, network, coils)`` or ``Rung(comment, block=Block(...))``.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Union
from xml.sax.saxutils import escape

# ---------------------------------------------------------------- geometry
RH = 40  # row height (also the pin pitch of blocks, as in the OpenPLC Editor)
CW = 110  # column width for one contact
CONTACT_W, CONTACT_H = 24, 24
COIL_W, COIL_H = 28, 24
BLOCK_W = 90
VAR_W, VAR_H = 100, 24
RAIL_W = 3
X_RAIL = 0
X_START = 30  # first column
X_COIL = 900  # coils are right aligned, as in most LD editors
X_RIGHT_RAIL = X_COIL + COIL_W + 60
RUNG_GAP = 100  # vertical gap between rungs (room for the comment)


# ------------------------------------------------------------- network DSL
@dataclass
class Contact:
    var: str
    negated: bool = False
    edge: str | None = None  # "rising" / "falling"


def NO(var: str) -> Contact:
    return Contact(var)


def NC(var: str) -> Contact:
    return Contact(var, negated=True)


def PC(var: str) -> Contact:
    return Contact(var, edge="rising")


class Ser:
    def __init__(self, *items):
        self.items = items


class Par:
    def __init__(self, *items):
        self.items = items


Net = Union[Contact, Ser, Par]


@dataclass
class Coil:
    var: str
    storage: str | None = None  # None, "set", "reset"
    negated: bool = False


def SetCoil(var: str) -> Coil:
    return Coil(var, storage="set")


def ResetCoil(var: str) -> Coil:
    return Coil(var, storage="reset")


# pin lists of the standard FBs used here (IEC 61131-3 order)
FB_PINS = {
    "TON": (("IN", "PT"), ("Q", "ET")),
    "TOF": (("IN", "PT"), ("Q", "ET")),
    "TP": (("IN", "PT"), ("Q", "ET")),
    "CTU": (("CU", "R", "PV"), ("Q", "CV")),
}


@dataclass
class Block:
    type_name: str
    instance: str
    inputs: dict  # pin -> Net (from the left rail) or str (variable / literal)
    outputs: dict = field(default_factory=dict)  # pin -> list[Coil] or str


@dataclass
class Rung:
    comment: str
    network: Net | None = None
    coils: list = field(default_factory=list)
    block: Block | None = None


@dataclass
class Var:
    name: str
    type: str
    address: str | None = None
    init: str | None = None
    doc: str = ""
    kind: str = "local"  # "local" or "external"


# --------------------------------------------------------------- layout
def size(n: Net) -> tuple[int, int]:
    """(columns, rows) a network needs."""
    if isinstance(n, Contact):
        return 1, 1
    s = [size(i) for i in n.items]
    if isinstance(n, Ser):
        return sum(c for c, _ in s), max(r for _, r in s)
    return max(c for c, _ in s), sum(r for _, r in s)


@dataclass
class Src:
    """An output a following element can connect to: element id, pin name
    (blocks only) and the wire path from that pin so far."""

    ref: int
    param: str | None
    path: list


def _extend(s: Src, x: int, y: int) -> Src:
    """Copy of s with the wire continued horizontally to x, then vertically to y."""
    last = s.path[-1]
    pts = list(s.path)
    if last[0] != x:
        pts.append((x, last[1]))
    if last[1] != y:
        pts.append((x, y))
    return Src(s.ref, s.param, pts)


class Doc:
    def __init__(self) -> None:
        self.ids = itertools.count(1)
        self.elems: list[str] = []

    def nid(self) -> int:
        return next(self.ids)

    @staticmethod
    def conn(src: Src, x: int, y: int) -> str:
        """<connection> from src to the input point (x, y). PLCopen lists the
        wire points from the input back to the source output."""
        pts = list(src.path)
        if pts[-1][1] != y:
            pts.append((pts[-1][0], y))
        pts.append((x, y))
        dedup = [p for k, p in enumerate(pts) if k == 0 or p != pts[k - 1]]
        pos = "".join(f'<position x="{px}" y="{py}"/>' for px, py in reversed(dedup))
        fp = f' formalParameter="{src.param}"' if src.param else ""
        return f'<connection refLocalId="{src.ref}"{fp}>{pos}</connection>'

    def conn_in(self, srcs: list[Src], x: int, y: int, rel: tuple[int, int]) -> str:
        cs = "".join(self.conn(s, x, y) for s in srcs)
        return f'<connectionPointIn><relPosition x="{rel[0]}" y="{rel[1]}"/>{cs}</connectionPointIn>'

    # ----------------------------------------------------------- elements
    def left_rail(self, y: int) -> Src:
        i = self.nid()
        self.elems.append(
            f'<leftPowerRail localId="{i}" width="{RAIL_W}" height="{RH}">'
            f'<position x="{X_RAIL}" y="{y - RH // 2}"/>'
            f'<connectionPointOut formalParameter=""><relPosition x="{RAIL_W}" y="{RH // 2}"/></connectionPointOut>'
            f"</leftPowerRail>"
        )
        return Src(i, None, [(X_RAIL + RAIL_W, y)])

    def right_rail(self, srcs: list[Src], y: int) -> None:
        i = self.nid()
        self.elems.append(
            f'<rightPowerRail localId="{i}" width="{RAIL_W}" height="{RH}">'
            f'<position x="{X_RIGHT_RAIL}" y="{y - RH // 2}"/>'
            f"{self.conn_in(srcs, X_RIGHT_RAIL, y, (0, RH // 2))}"
            f"</rightPowerRail>"
        )

    def contact(self, c: Contact, srcs: list[Src], x: int, y: int) -> Src:
        i = self.nid()
        edge = f' edge="{c.edge}"' if c.edge else ""
        self.elems.append(
            f'<contact localId="{i}" negated="{str(c.negated).lower()}"{edge} width="{CONTACT_W}" height="{CONTACT_H}">'
            f'<position x="{x}" y="{y - CONTACT_H // 2}"/>'
            f"{self.conn_in(srcs, x, y, (0, CONTACT_H // 2))}"
            f'<connectionPointOut><relPosition x="{CONTACT_W}" y="{CONTACT_H // 2}"/></connectionPointOut>'
            f"<variable>{escape(c.var)}</variable></contact>"
        )
        return Src(i, None, [(x + CONTACT_W, y)])

    def coil(self, c: Coil, srcs: list[Src], y: int) -> Src:
        i = self.nid()
        st = f' storage="{c.storage}"' if c.storage else ""
        self.elems.append(
            f'<coil localId="{i}" negated="{str(c.negated).lower()}"{st} width="{COIL_W}" height="{COIL_H}">'
            f'<position x="{X_COIL}" y="{y - COIL_H // 2}"/>'
            f"{self.conn_in(srcs, X_COIL, y, (0, COIL_H // 2))}"
            f'<connectionPointOut><relPosition x="{COIL_W}" y="{COIL_H // 2}"/></connectionPointOut>'
            f"<variable>{escape(c.var)}</variable></coil>"
        )
        return Src(i, None, [(X_COIL + COIL_W, y)])

    def in_var(self, expr: str, x: int, y: int) -> Src:
        i = self.nid()
        self.elems.append(
            f'<inVariable localId="{i}" width="{VAR_W}" height="{VAR_H}" negated="false">'
            f'<position x="{x}" y="{y - VAR_H // 2}"/>'
            f'<connectionPointOut><relPosition x="{VAR_W}" y="{VAR_H // 2}"/></connectionPointOut>'
            f"<expression>{escape(expr)}</expression></inVariable>"
        )
        return Src(i, None, [(x + VAR_W, y)])

    def out_var(self, expr: str, src: Src, x: int, y: int) -> None:
        i = self.nid()
        self.elems.append(
            f'<outVariable localId="{i}" width="{VAR_W}" height="{VAR_H}" negated="false">'
            f'<position x="{x}" y="{y - VAR_H // 2}"/>'
            f"{self.conn_in([src], x, y, (0, VAR_H // 2))}"
            f"<expression>{escape(expr)}</expression></outVariable>"
        )

    def comment(self, text: str, x: int, y: int, w: int, h: int) -> None:
        i = self.nid()
        self.elems.append(
            f'<comment localId="{i}" width="{w}" height="{h}"><position x="{x}" y="{y}"/>'
            f"<content><xhtml:p><![CDATA[{text}]]></xhtml:p></content></comment>"
        )

    # ------------------------------------------------------------ network
    def network(self, n: Net, srcs: list[Src], x: int, y: int, x_end: int) -> list[Src]:
        """Place network n with its first column at x and top row at y.
        Returns the sources at its output; parallel branches are joined on a
        vertical line just before x_end."""
        if isinstance(n, Contact):
            return [self.contact(n, srcs, x + (CW - CONTACT_W) // 2, y)]
        if isinstance(n, Ser):
            cur, cx = srcs, x
            for item in n.items:
                end = cx + size(item)[0] * CW
                cur = self.network(item, cur, cx, y, end)
                cx = end
            return cur
        outs: list[Src] = []
        ry = y
        for item in n.items:
            branch = [_extend(s, x + 10, ry) for s in srcs]
            for o in self.network(item, branch, x, ry, x_end):
                outs.append(_extend(o, x_end - 10, y))
            ry += size(item)[1] * RH
        return outs


def _coils(doc: Doc, coils: list[Coil], srcs: list[Src], y: int) -> int:
    """Coils in parallel at the right; returns the rows used."""
    for k, c in enumerate(coils):
        cy = y + k * RH
        branch = [_extend(s, X_COIL - 30, cy) for s in srcs]
        out = doc.coil(c, branch, cy)
        doc.right_rail([out], cy)
    return len(coils)


def layout_rung(doc: Doc, rung: Rung, y: int, number: int) -> int:
    """Place one rung with its top wire at y. Returns the top wire y of the next rung."""
    doc.comment(f"Rung {number}: {rung.comment}", X_START, y - 80, X_RIGHT_RAIL - X_START, 24)
    if rung.block is None:
        cols, r = size(rung.network)
        x_end = X_START + cols * CW
        outs = doc.network(rung.network, [doc.left_rail(y)], X_START, y, x_end)
        rows = max(r, _coils(doc, rung.coils, outs, y))
        return y + rows * RH + RUNG_GAP

    b = rung.block
    in_pins, out_pins = FB_PINS[b.type_name]
    net_cols = max([size(v)[0] for v in b.inputs.values() if not isinstance(v, str)] + [1])
    bx = X_START + net_cols * CW + VAR_W + 50
    by = y - 36
    n_pins = max(len(in_pins), len(out_pins))
    bid = doc.nid()
    ins_xml = []
    row = 0  # next free row for networks on the left
    for k, pin in enumerate(in_pins):
        py = y + k * RH
        v = b.inputs.get(pin)
        if v is None:
            continue
        if isinstance(v, str):
            srcs = [doc.in_var(v, bx - VAR_W - 30, py)]
        else:
            ny = y + max(row, k) * RH
            cols, r = size(v)
            x_end = X_START + cols * CW
            srcs = doc.network(v, [doc.left_rail(ny)], X_START, ny, x_end)
            srcs = [_extend(s, bx - 20, py) for s in srcs]
            row = max(row, k) + r
        ins_xml.append(f'<variable formalParameter="{pin}">{doc.conn_in(srcs, bx, py, (0, 36 + k * RH))}</variable>')
    outs_xml = [
        f'<variable formalParameter="{pin}"><connectionPointOut>'
        f'<relPosition x="{BLOCK_W}" y="{36 + k * RH}"/></connectionPointOut></variable>'
        for k, pin in enumerate(out_pins)
    ]
    doc.elems.append(
        f'<block localId="{bid}" typeName="{b.type_name}" instanceName="{b.instance}" '
        f'width="{BLOCK_W}" height="{RH * n_pins + 20}" executionOrderId="0"><position x="{bx}" y="{by}"/>'
        f'<inputVariables>{"".join(ins_xml)}</inputVariables><inOutVariables/>'
        f'<outputVariables>{"".join(outs_xml)}</outputVariables></block>'
    )
    out_rows = 0
    for k, pin in enumerate(out_pins):
        v = b.outputs.get(pin)
        if v is None:
            continue
        py = y + k * RH
        src = Src(bid, pin, [(bx + BLOCK_W, py)])
        if isinstance(v, str):
            doc.out_var(v, src, bx + BLOCK_W + 60, py)
            out_rows = max(out_rows, k + 1)
        else:
            out_rows = max(out_rows, k + _coils(doc, v, [src], py))
    rows = max(row, n_pins, out_rows, 1)
    return y + rows * RH + RUNG_GAP


# ------------------------------------------------------------------ XML
ELEMENTARY = {"BOOL", "INT", "UINT", "WORD", "TIME", "REAL", "DINT"}


def _type_xml(t: str) -> str:
    return f"<{t}/>" if t in ELEMENTARY else f'<derived name="{t}"/>'


def _var_xml(v: Var) -> str:
    addr = f' address="{v.address}"' if v.address else ""
    init = f'<initialValue><simpleValue value="{escape(v.init)}"/></initialValue>' if v.init else ""
    doc = f"<documentation><xhtml:p><![CDATA[{v.doc}]]></xhtml:p></documentation>" if v.doc else ""
    return f'<variable name="{v.name}"{addr}><type>{_type_xml(v.type)}</type>{init}{doc}</variable>\n'


def project_xml(
    pou_name: str,
    variables: list[Var],
    rungs: list[Rung],
    globals_: list[Var],
    task: tuple[str, str, int],
    instance: str,
    description: str,
    timestamp: str,
) -> str:
    doc = Doc()
    y = 70
    for k, r in enumerate(rungs, 1):
        y = layout_rung(doc, r, y, k)
    local = "".join(_var_xml(v) for v in variables if v.kind == "local")
    ext = "".join(_var_xml(v) for v in variables if v.kind == "external")
    glob = "".join(_var_xml(v) for v in globals_)
    tname, interval, prio = task
    body = "\n".join(doc.elems)
    return f"""<?xml version="1.0" encoding="utf-8"?>
<project xmlns="http://www.plcopen.org/xml/tc6_0201" xmlns:xsd="http://www.w3.org/2001/XMLSchema-instance" xmlns:xhtml="http://www.w3.org/1999/xhtml">
<fileHeader companyName="plc-hmi-plant-sim" productName="checkweigher cell" productVersion="1" creationDateTime="{timestamp}"/>
<contentHeader name="takeaway_ld" modificationDateTime="{timestamp}">
<coordinateInfo><fbd><scaling x="10" y="10"/></fbd><ld><scaling x="10" y="10"/></ld><sfc><scaling x="10" y="10"/></sfc></coordinateInfo>
</contentHeader>
<types>
<dataTypes/>
<pous>
<pou name="{pou_name}" pouType="program">
<interface>
<externalVars>
{ext}</externalVars>
<localVars>
{local}</localVars>
</interface>
<body>
<LD>
{body}
</LD>
</body>
<documentation><xhtml:p><![CDATA[{description}]]></xhtml:p></documentation>
</pou>
</pous>
</types>
<instances>
<configurations>
<configuration name="Config0">
<resource name="Res0">
<task name="{tname}" priority="{prio}" interval="{interval}">
<pouInstance name="{instance}" typeName="{pou_name}"/>
</task>
</resource>
<globalVars>
{glob}</globalVars>
</configuration>
</configurations>
</instances>
</project>
"""
