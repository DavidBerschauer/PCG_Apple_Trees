from __future__ import annotations

import argparse
from typing import List, Optional

from .blender_io import HAS_BPY
from .generator import TreeGenerator


def parse_script_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Procedural Apple Tree Generator (v1: spiky)")
    parser.add_argument("--height", type=float, default=3.5)
    parser.add_argument("--width", type=float, default=1.0)
    parser.add_argument("--thickness", type=float, default=0.10)
    parser.add_argument("--branching-factor", type=float, default=3.0)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--json", type=str, default="generated_tree.json")
    parser.add_argument("--stl", action="store_true", default=None)
    parser.add_argument("--no-blender", action="store_true", help="Skip visualize/export steps requiring bpy")

    # Optional: Detail-Features als Post-Process (Blätter/Blüten; Äpfel später)
    parser.add_argument(
        "--details",
        action="store_true",
        default=False,
        help="Generate extra details (leaves/blossoms) after branch generation and include them in JSON export",
    )
    parser.add_argument(
        "--details-seed",
        type=int,
        default=None,
        help="Optional seed for detail placement (independent from tree seed)",
    )
    return parser.parse_args(argv)


def extract_argv() -> List[str]:
    """Argumente für das Script extrahieren.

    - Normaler Python-Run: sys.argv[1:]
    - Blender: `blender ... --python generate_trees.py -- [our args]`
      Dann steht unser Teil nach dem zweiten `--`.
    """

    import sys

    if "--" in sys.argv:
        i = sys.argv.index("--")
        return sys.argv[i + 1 :]
    return sys.argv[1:]


def run(
    *,
    argv: Optional[List[str]] = None,
) -> None:
    args = parse_script_args(extract_argv() if argv is None else argv)

    tree_gen = TreeGenerator(seed=args.seed)
    tree = tree_gen.generate_tree(
        height=args.height,
        width=args.width,
        thickness=args.thickness,
        branching_factor=args.branching_factor,
    )

    decorations = None
    if args.details:
        from .details import BlossomsFeature, LeavesFeature, apply_features

        decorations = apply_features(
            tree,
            [LeavesFeature(), BlossomsFeature()],
            seed=args.details_seed,
        )

    if args.json:
        tree_gen.save_tree(tree, args.json, decorations=decorations)

    if not args.no_blender and HAS_BPY:
        tree_gen.visualize_tree(tree)
        if args.stl:
            tree_gen.save_stl(tree, args.json.replace(".json", ".stl") if args.json else "generated_tree.stl")
    elif args.stl:
        raise RuntimeError("--stl wurde angegeben, aber Blender/bpy ist nicht verfügbar (oder --no-blender gesetzt).")
