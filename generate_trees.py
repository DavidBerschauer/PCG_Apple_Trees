
from __future__ import annotations

"""Kompatibler Entry-Point.

Die ursprüngliche Implementierung wurde in Submodule unter `pcg_trees/` refactored.
Dieses Script bleibt absichtlich als Einstiegspunkt bestehen (inkl. Blender-CLI-Pattern
mit `--python generate_trees.py -- [args]`).
"""

import os
import sys


def _ensure_local_imports() -> None:
    """Macht das lokale Paket auch bei Blender/Script-Ausführung importierbar."""

    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)


def main() -> None:
    _ensure_local_imports()
    from pcg_trees.cli import run

    run()


if __name__ == "__main__":
    main()
