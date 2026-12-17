"""Draw the ladder program from its PLCopen XML (plc/ld/plc.xml) to PNG.

    python tools/render_ladder.py                 # docs/img/ladder_rungs_1-7.png, _8-13.png
    python tools/render_ladder.py --out DIR

Everything is drawn from the XML itself: element positions, contact and coil
types, block pins and the wire polylines stored in each <connection>. So the
picture shows the same network that xml2st converts and matiec compiles.
"""

from __future__ import annotations

import argparse
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Arc, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NS = {"p": "http://www.plcopen.org/xml/tc6_0201"}
P = "{%s}" % NS["p"]
GROUPS = [(1, 7), (8, 13)]
LINE = "#222222"
TEXT = "#111111"
DIM = "#555555"


def pos(e: ET.Element) -> tuple[float, float]:
    p = e.find("p:position", NS)
    return float(p.get("x")), float(p.get("y"))


def draw(ld: ET.Element, ax, y_lo: float, y_hi: float) -> None:
    def inside(e):
        _, y = pos(e)
        return y_lo <= y < y_hi

    for e in ld:
        tag = e.tag.replace(P, "")
        if tag == "comment" or not inside(e):
            continue
        x, y = pos(e)
        w, h = float(e.get("width", 0)), float(e.get("height", 0))
        # wires into this element
        for c in e.iter(P + "connection"):
            pts = [(float(q.get("x")), float(q.get("y"))) for q in c.findall("p:position", NS)]
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=LINE, lw=1.1, solid_capstyle="butt")
        if tag in ("leftPowerRail", "rightPowerRail"):
            ax.add_patch(Rectangle((x, y), 3, h, color=LINE))
        elif tag == "contact":
            cy = y + h / 2
            ax.plot([x, x], [y, y + h], color=LINE, lw=1.6)
            ax.plot([x + w, x + w], [y, y + h], color=LINE, lw=1.6)
            if e.get("negated") == "true":
                ax.plot([x + 3, x + w - 3], [y + h - 2, y + 2], color=LINE, lw=1.3)
            if e.get("edge") == "rising":
                ax.text(x + w / 2, cy, "P", ha="center", va="center", fontsize=7, color=TEXT, fontweight="bold")
            ax.text(x + w / 2, y - 4, e.find("p:variable", NS).text, ha="center", va="bottom", fontsize=7.5, color=TEXT)
        elif tag == "coil":
            cy = y + h / 2
            ax.add_patch(Arc((x + 8, cy), 16, h, theta1=100, theta2=260, color=LINE, lw=1.5))
            ax.add_patch(Arc((x + w - 8, cy), 16, h, theta1=-80, theta2=80, color=LINE, lw=1.5))
            mark = {"set": "S", "reset": "R"}.get(e.get("storage") or "", "")
            if mark:
                ax.text(x + w / 2, cy, mark, ha="center", va="center", fontsize=7, color=TEXT, fontweight="bold")
            ax.text(x + w / 2, y - 4, e.find("p:variable", NS).text, ha="center", va="bottom", fontsize=7.5, color=TEXT)
        elif tag == "block":
            ax.add_patch(Rectangle((x, y), w, h, fill=True, facecolor="#f2f2f2", edgecolor=LINE, lw=1.3))
            ax.text(x + w / 2, y + 12, e.get("typeName"), ha="center", va="center", fontsize=8, fontweight="bold", color=TEXT)
            ax.text(x + w / 2, y - 4, e.get("instanceName"), ha="center", va="bottom", fontsize=7.5, color=TEXT)
            for side, xs, ha in (("inputVariables", x + 4, "left"), ("outputVariables", x + w - 4, "right")):
                for v in e.find("p:" + side, NS):
                    rel = v.find(".//p:relPosition", NS)
                    ax.text(xs, y + float(rel.get("y")), v.get("formalParameter"), ha=ha, va="center", fontsize=7, color=DIM)
        elif tag in ("inVariable", "outVariable"):
            ax.add_patch(Rectangle((x, y), w, h, fill=False, edgecolor=DIM, lw=0.8, ls="--"))
            ax.text(x + w / 2, y + h / 2, e.find("p:expression", NS).text, ha="center", va="center", fontsize=7.5, color=TEXT)
    for e in ld.findall("p:comment", NS):
        x, y = pos(e)
        if y_lo <= y < y_hi:
            text = e.find("p:content", NS)[0].text
            ax.text(x, y + 10, text, ha="left", va="center", fontsize=8, color="#1f3f6f", style="italic")


def rung_tops(ld: ET.Element) -> list[float]:
    return sorted(pos(c)[1] for c in ld.findall("p:comment", NS))


def render(xml: Path, out_dir: Path) -> list[Path]:
    root = ET.parse(xml).getroot()
    pou = root.find(".//p:pou", NS)
    ld = pou.find("p:body/p:LD", NS)
    xs = [pos(e)[0] + float(e.get("width", 0)) for e in ld if e.tag != P + "comment"]
    width = max(xs) + 20
    tops = rung_tops(ld)
    bottom = max(pos(e)[1] + float(e.get("height", 0)) for e in ld) + 20
    files = []
    for first, last in GROUPS:
        y_lo = tops[first - 1] - 10
        y_hi = tops[last] - 10 if last < len(tops) else bottom
        h = y_hi - y_lo
        scale = 1.0 / 72.0 * 1.15
        fig = plt.figure(figsize=(width * scale, h * scale), dpi=110)
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_xlim(-10, width)
        ax.set_ylim(y_hi, y_lo)
        ax.axis("off")
        draw(ld, ax, y_lo, y_hi)
        f = out_dir / f"ladder_rungs_{first}-{last}.png"
        fig.savefig(f, facecolor="white")
        plt.close(fig)
        files.append(f)
    return files


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xml", type=Path, default=ROOT / "plc" / "ld" / "plc.xml")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "img")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for f in render(args.xml, args.out):
        print(f"wrote {f}")


if __name__ == "__main__":
    main()
