from __future__ import annotations

import argparse
import os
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
    parser.add_argument("--obj", action="store_true", default=False, help="Export the generated tree as OBJ+MTL")
    parser.add_argument("--no-blender", action="store_true", help="Skip visualize/export steps requiring bpy")

    # Optional: Detail-Features als Post-Process (Blätter/Blüten; Äpfel später)
    parser.add_argument(
        "--details",
        action="store_true",
        default=False,
        help="Generate extra details (leaves/blossoms) after branch generation and include them in JSON export",
    )
    parser.add_argument(
        "--details-features",
        type=str,
        default="leaves,blossoms",
        help="Comma-separated list of detail features to generate when --details is set. Supported: leaves,blossoms",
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

        requested = [p.strip().lower() for p in str(args.details_features).split(",") if p.strip()]
        features = []
        for name in requested:
            if name == "leaves":
                features.append(LeavesFeature())
            elif name == "blossoms":
                features.append(BlossomsFeature())
            else:
                raise ValueError(f"Unsupported --details-features entry: {name}. Supported: leaves,blossoms")

        decorations = apply_features(tree, features, seed=args.details_seed)

    if args.json:
        tree_gen.save_tree(tree, args.json, decorations=decorations)

    if not args.no_blender and HAS_BPY:
        object_name = tree_gen.visualize_tree(tree) or "ProceduralAppleTree"

        if args.stl:
            tree_gen.save_stl(tree, args.json.replace(".json", ".stl") if args.json else "generated_tree.stl")

        if args.obj:
            from .blender_io import apply_bark_material, export_obj_with_materials, prepare_mesh_for_uv, unwrap_uv_smart

            # Prefer the shared bark texture in PCG_Trees/out.
            pcg_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
            out_dir = os.path.join(pcg_root, "out")
            os.makedirs(out_dir, exist_ok=True)
            tex_path = os.path.join(out_dir, "apple_tree_bark.png")

            if not os.path.exists(tex_path):
                from .textures.bark import generate_young_apple_bark_rgb, write_png_rgb

                tex_size = 2048
                tex_seed = int(args.seed) if args.seed is not None else 21
                rgb = generate_young_apple_bark_rgb(
                    width=tex_size,
                    height=tex_size,
                    seed=tex_seed,
                    tileable=True,
                    detail_scale=2.5,
                )
                write_png_rgb(tex_path, width=tex_size, height=tex_size, rgb=rgb)

            obj_path = (
                os.path.splitext(args.json)[0] + ".obj" if args.json else os.path.join(out_dir, "generated_tree.obj")
            )

            prepare_mesh_for_uv(object_name)
            unwrap_uv_smart(object_name, island_margin=0.02)
            # Keep MTL compatible: do not use texture scaling (no map_Kd -s flags)
            apply_bark_material(object_name, image_path=tex_path, uv_scale=1.0)
            export_obj_with_materials(object_name, obj_path=obj_path, texture_path=tex_path)

    elif args.stl or args.obj:
        raise RuntimeError(
            "--stl/--obj wurde angegeben, aber Blender/bpy ist nicht verfügbar (oder --no-blender gesetzt)."
        )
