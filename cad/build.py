"""Regenerate all design outputs: sensor mounts (cad/mech/out) and panel set (cad/panel/out).

    python -m cad.build
"""

from __future__ import annotations

import sys

from cad.mech import build as mech_build
from cad.panel import build as panel_build


def main() -> int:
    rc = mech_build.main()
    rc |= panel_build.main()
    return rc


if __name__ == "__main__":
    sys.exit(main())
