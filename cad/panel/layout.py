"""Backplate layout: places the BOM footprints on rails and checks the fit.

All sizes are ASSUMPTIONS (see data.BOM width_mm / height_mm); the check
only proves the concept layout is self-consistent: every item sits inside
its zone, nothing overlaps, and no rail is filled beyond MAX_FILL_PCT.
"""

from __future__ import annotations

from cad.panel import data as P

ENCL_W, ENCL_H = 600.0, 800.0  # ASSUMED enclosure size
PLATE_W, PLATE_H = 560.0, 760.0  # ASSUMED backplate size
DUCT_V = 40.0  # vertical duct width
DUCT_H = 60.0  # horizontal duct height between zones
DUCT_EDGE = 40.0  # top / bottom duct height
GAP = 5.0  # gap between devices on a rail (none between terminal blocks of one strip)
STRIP_GAP = 7.0  # end plate + clamp + marker between terminal strips
MARGIN = 10.0  # clearance from the vertical ducts
MAX_FILL_PCT = 80.0
SCALE_DEN = 4

# zones bottom-up: (name, height); ducts in between
ZONES = [("rail 4 (terminals)", 80.0), ("rail 3 (remote I/O)", 110.0), ("rail 2 (drive, safety)", 160.0),
         ("rail 1 (power)", 140.0)]
RAIL_OF = {"rail 1": "rail 1 (power)", "rail 2": "rail 2 (drive, safety)", "backplate": "rail 2 (drive, safety)",
           "rail 3": "rail 3 (remote I/O)", "rail 4": "rail 4 (terminals)"}


def _expand(item: P.Item) -> list[tuple[str, float, float, bool]]:
    """(tag, width, height, is_terminal) per physical footprint."""
    if item.category == "Terminals" and item.tag.startswith("-X"):
        return [(item.tag.lstrip("-"), item.qty * item.width_mm, item.height_mm, True)]
    if item.tag == "-F10..-F14":
        return [("F10-14", item.qty * item.width_mm, item.height_mm, False)]
    return [(item.tag.lstrip("-"), item.width_mm, item.height_mm, False)] * 1


def place() -> dict:
    ducts = [(0, 0, DUCT_V, PLATE_H), (PLATE_W - DUCT_V, 0, PLATE_W, PLATE_H)]
    y = DUCT_EDGE
    ducts.append((DUCT_V, 0, PLATE_W - DUCT_V, DUCT_EDGE))
    zones = {}
    for i, (name, h) in enumerate(ZONES):
        zones[name] = (y, y + h)
        y += h
        ducts.append((DUCT_V, y, PLATE_W - DUCT_V, y + (DUCT_H if i < len(ZONES) - 1 else DUCT_EDGE)))
        y += DUCT_H if i < len(ZONES) - 1 else DUCT_EDGE
    total_h = y

    x0 = DUCT_V + MARGIN
    x1 = PLATE_W - DUCT_V - MARGIN
    items, rails, problems = [], [], []
    for name, (zy0, zy1) in zones.items():
        members = [it for it in P.BOM if it.width_mm > 0 and RAIL_OF.get(it.location) == name]
        x = x0
        tags = []
        prev_term = None
        for it in members:
            for tag, w, h, term in _expand(it):
                if tags:
                    x += STRIP_GAP if (term and prev_term) else GAP
                yc = (zy0 + zy1) / 2
                box = (x, yc - h / 2, x + w, yc + h / 2)
                items.append({"tag": tag, "box": [round(v, 2) for v in box], "zone": name})
                if h > zy1 - zy0:
                    problems.append(f"{tag} ({h} mm) taller than {name} ({zy1 - zy0} mm)")
                x += w
                tags.append(tag)
                prev_term = term
        used = x - x0
        usable = x1 - x0
        fill = 100.0 * used / usable
        if fill > MAX_FILL_PCT:
            problems.append(f"{name} fill {fill:.0f} % > {MAX_FILL_PCT:.0f} %")
        rails.append({"name": name, "y": (zy0 + zy1) / 2, "x0": x0, "x1": x1, "used": round(used, 1),
                      "usable": usable, "fill_pct": round(fill, 1), "tags": tags})
    if total_h > PLATE_H:
        problems.append(f"zones and ducts need {total_h} mm > backplate {PLATE_H} mm")
    # overlap check
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            ax0, ay0, ax1, ay1 = a["box"]
            bx0, by0, bx1, by1 = b["box"]
            if ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1:
                problems.append(f"overlap {a['tag']} / {b['tag']}")
    rails.reverse()  # rail 1 first
    return {"items": items, "rails": rails, "ducts": ducts, "height_used": total_h, "problems": problems,
            "ok": not problems}
