"""Regenerate every mechanical output: STEP, STL, design check, drawings.

    python -m cad.mech.build
"""

from __future__ import annotations

import sys

from cad.mech import check, drawing


def main() -> int:
    res = check.run()  # also exports STEP / STL
    for c in res["checks"]:
        print(f"{'PASS' if c['pass'] else 'FAIL'}  {c['check']}: {c['detail']}")
    for p in drawing.build():
        print("wrote", p.name)
    print("design check:", "ALL PASS" if res["all_pass"] else "FAILED")
    return 0 if res["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
