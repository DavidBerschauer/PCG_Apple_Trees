"""Helper: Baum in Blender via Blender-MCP erzeugen.

Nutzung (über Blender MCP Tool `execute_blender_code`):

```python
path = '/Users/david/Documents/HAW/Master/SOP/PCG_Trees/examples/mcp_create_tree.py'
exec(compile(open(path, 'r', encoding='utf-8').read(), path, 'exec'))
```

Hinweis: Das Script setzt `sys.path` so, dass das lokale Projektverzeichnis
`/Users/david/Documents/HAW/Master/SOP/PCG_Trees` importierbar ist.
"""

from __future__ import annotations

import os
import sys

# --- Konfiguration ---
PCG_TREES_ROOT = "/Users/david/Documents/HAW/Master/SOP/PCG_Trees"
OBJECT_NAME = "ProceduralAppleTree"
SEED = 42
HEIGHT = 3.5
WIDTH = 1.0
THICKNESS = 0.10
BRANCHING_FACTOR = 3.0


def _ensure_import_path() -> None:
    if os.path.isdir(PCG_TREES_ROOT) and PCG_TREES_ROOT not in sys.path:
        sys.path.insert(0, PCG_TREES_ROOT)


def main() -> None:
    _ensure_import_path()

    from pcg_trees import TreeGenerator

    tg = TreeGenerator(seed=SEED)
    tree = tg.generate_tree(
        height=HEIGHT,
        width=WIDTH,
        thickness=THICKNESS,
        branching_factor=BRANCHING_FACTOR,
    )

    created = tg.visualize_tree(tree, name=OBJECT_NAME)
    print("Created:", created)


main()
