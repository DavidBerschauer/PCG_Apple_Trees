"""Generate a young apple tree bark texture (PNG).

Usage:
  python3 generate_bark_texture.py --out out/bark.png --size 1024 --seed 1

Module form:
  python3 -m pcg_trees.textures.bark --out out/bark.png --size 1024 --seed 1
"""

from __future__ import annotations

import os
import sys


def main() -> None:
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)

    from pcg_trees.textures.bark import main as bark_main

    bark_main()


if __name__ == "__main__":
    main()
