"""Read facts out of the PLC program (plc/st/*.st).

Everything the documents state about setpoints, timers, tuning, alarm handling and
interlock logic comes from here, so a change in the ST code shows up in the control
narrative and the cause-and-effect matrix at the next build, and the consistency
check fails until the data source agrees with the code.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

DECL = re.compile(r"^\s*(\w+)\s+AT\s+(%[A-Z]{2}[\d.]+)\s*:\s*(\w+)\s*;", re.MULTILINE)
CONST = re.compile(r"^\s*(\w+)\s*:\s*(\w+)\s*:=\s*([^;]+);", re.MULTILINE)
COMMENT = re.compile(r"\(\*.*?\*\)", re.DOTALL)
IDENT = re.compile(r"[A-Za-z_][\w]*(?:\.[A-Za-z_]\w*)?")
KEYWORDS = {"AND", "OR", "NOT", "XOR", "TRUE", "FALSE"}


def parse_time(s: str) -> float:
    """IEC TIME literal -> seconds (T#1500ms, T#4s, T#1h)."""
    s = s.strip()
    m = re.fullmatch(r"T#(\d+(?:\.\d+)?)(ms|s|m|h)", s, re.IGNORECASE)
    if not m:
        raise ValueError(f"not a TIME literal: {s}")
    v, u = float(m.group(1)), m.group(2).lower()
    return v * {"ms": 1e-3, "s": 1.0, "m": 60.0, "h": 3600.0}[u]


def parse_value(s: str):
    s = s.strip()
    if s.upper().startswith("T#"):
        return parse_time(s)
    if s.startswith("16#"):
        return int(s[3:], 16)
    if s.upper() in ("TRUE", "FALSE"):
        return s.upper() == "TRUE"
    try:
        return int(s)
    except ValueError:
        return float(s)


def fmt_time(sec: float) -> str:
    if sec < 1.0:
        return f"{sec * 1000:.0f} ms"
    return f"{sec:g} s"


@dataclass
class Call:
    """One FB call, e.g. pidSpeed(Enable := ..., Kp := 0.08, ...)."""
    instance: str
    args: dict[str, str]


@dataclass
class StFacts:
    located: dict[str, tuple[str, str]]  # var -> (address, type)
    constants: dict[str, object]
    defaults: dict[str, int]  # first-scan HMI defaults
    calls: dict[str, Call]
    fb_types: dict[str, str]  # instance -> FB type
    assigns: dict[str, str]  # var -> expression of its last assignment
    alarm_bits: dict[str, int]  # alarm instance -> bit
    statements: list[str]
    scale_bad_lo_ma: float
    scale_bad_hi_ma: float
    speed_sp_limits: tuple[float, float]
    speed_dev_frac: float
    speed_dev_delay: float
    extra: dict[str, float]
    body: str  # program body, comments removed, whitespace collapsed

    def terms(self, var: str) -> list[tuple[str, bool]]:
        """Terms of a pure AND expression: [(identifier, negated)]."""
        expr = self.assigns[var]
        out = []
        for part in re.split(r"\bAND\b", expr):
            p = part.strip().strip("()").strip()
            neg = False
            if p.upper().startswith("NOT "):
                neg, p = True, p[4:].strip()
            if not IDENT.fullmatch(p):
                raise ValueError(f"{var}: term '{p}' is not a plain identifier")
            out.append((p, neg))
        return out

    def near(self, a: str, b: str, within: int = 80) -> bool:
        """b follows a within a few characters of code (e.g. an action and the step change)."""
        i = self.body.find(a)
        while i >= 0:
            j = self.body.find(b, i)
            if 0 <= j - i <= within:
                return True
            i = self.body.find(a, i + 1)
        return False

    def statement_with(self, *needles: str) -> str | None:
        for s in self.statements:
            if all(re.search(rf"(?<![\w.]){re.escape(n)}(?![\w])", s) for n in needles):
                return s
        return None


def _calls(body: str) -> dict[str, Call]:
    out = {}
    for m in re.finditer(r"^\s*(\w+)\s*\(([^;]*?)\)\s*;", body, re.MULTILINE | re.DOTALL):
        inst, argtxt = m.group(1), m.group(2)
        if ":=" not in argtxt:
            continue
        args = {}
        for a in re.split(r",(?![^()]*\))", argtxt):
            if ":=" in a:
                k, v = a.split(":=", 1)
                args[k.strip()] = " ".join(v.split())
        # first call wins (alarm FBs and timers are called once per scan)
        out.setdefault(inst, Call(inst, args))
    return out


def load(st_dir: Path) -> StFacts:
    main = (st_dir / "10_prg_sort_cell.st").read_text()
    scale = (st_dir / "03_fb_scale_ai.st").read_text()
    code = COMMENT.sub("", main)

    located = {n: (a, t) for n, a, t in DECL.findall(main)}

    cblock = re.search(r"VAR CONSTANT(.*?)END_VAR", code, re.DOTALL).group(1)
    constants = {n: parse_value(v) for n, _t, v in CONST.findall(cblock)}

    defaults = {v: int(d) for v, d in re.findall(
        r"IF\s+(H_\w+)\s*<=\s*0\s+THEN\s+\1\s*:=\s*(\d+)", code)}

    fb_types = {}
    for blk in re.findall(r"\bVAR\b(.*?)END_VAR", code, re.DOTALL):
        for n, t in re.findall(r"^\s*(\w+)\s*:\s*(FB_\w+|TON|TOF|TP|CTU|R_TRIG|F_TRIG)\s*;", blk, re.MULTILINE):
            fb_types[n] = t

    alarm_bits = {n: int(b) for n, b in re.findall(
        r"(alm\w+)\s*:\s*FB_Alarm;\s*\(\*\s*bit\s+(\d+)", main)}

    body = code.split("END_VAR")[-1]
    calls = _calls(body)
    statements = [" ".join(s.split()) for s in body.split(";")]

    # last assignment in program order wins (e.g. ItemReject: reset in step 30,
    # computed in step 50)
    assigns = {}
    for m in re.finditer(r"^\s*(\w+)\s*:=\s*([^;]+);", body, re.MULTILINE):
        assigns[m.group(1)] = " ".join(m.group(2).split())

    bad = re.search(r"Bad\s*:=\s*\(mA\s*<\s*([\d.]+)\)\s*OR\s*\(mA\s*>\s*([\d.]+)\)", scale)
    lim = re.search(r"SpeedSp\s*:=\s*LIMIT\(\s*([\d.]+)\s*,\s*INT_TO_REAL\(H_SpeedSp\)\s*,\s*([\d.]+)\s*\)", body)
    dev = re.search(r"tonSpeedDev\s*\((.*?)\)\s*;", body, re.DOTALL)
    dev_frac = re.search(r">\s*([\d.]+)\s*\*\s*SpeedSp", dev.group(1))
    dev_pt = re.search(r"PT\s*:=\s*(T#\w+)", dev.group(1))
    stuck = re.search(r"tonPeStuck\s*\((.*?)\)\s*;", body, re.DOTALL)
    jog = calls["tofJog"].args["PT"]
    purge_ff = re.search(r"PurgeDist\s*:=\s*PurgeDist\s*\+\s*([\d.]+)\s*\*\s*SpeedSp", body)
    ff = re.search(r"SpeedFf\s*:=\s*SpeedSp\s*/\s*([\d.]+)", body)

    return StFacts(
        located=located, constants=constants, defaults=defaults, calls=calls,
        fb_types=fb_types, assigns=assigns, alarm_bits=alarm_bits, statements=statements,
        scale_bad_lo_ma=float(bad.group(1)), scale_bad_hi_ma=float(bad.group(2)),
        speed_sp_limits=(float(lim.group(1)), float(lim.group(2))),
        speed_dev_frac=float(dev_frac.group(1)), speed_dev_delay=parse_time(dev_pt.group(1)),
        extra={
            "pe_stuck_s": parse_time(re.search(r"PT\s*:=\s*(T#\w+)", stuck.group(1)).group(1)),
            "jog_tof_s": parse_time(jog),
            "purge_ff_frac": float(purge_ff.group(1)),
            "ff_div": float(ff.group(1)),
        },
        body=" ".join(body.split()),
    )


def alarm_calls(st: StFacts) -> dict[str, dict]:
    """alarm instance -> {bit, cond, latching, on_delay_s, ack_bit}."""
    out = {}
    for inst, bit in st.alarm_bits.items():
        a = st.calls[inst].args
        ack = re.search(r"F_GetBit\(H_AckMask,\s*(\d+)\)", a["Ack"])
        out[inst] = {
            "bit": bit,
            "cond": a["Cond"],
            "latching": a["Latching"].upper() == "TRUE",
            "on_delay_s": parse_time(a["OnDelay"]) if "OnDelay" in a else 0.0,
            "ack_bit": int(ack.group(1)) if ack else None,
        }
    return out
