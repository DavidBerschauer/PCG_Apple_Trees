"""Create a procedural tree in Blender, apply young apple bark texture, export as OBJ+MTL.

This is intended to be executed inside Blender (e.g. via Blender MCP).

Output files (default):
- PCG_Trees/out/apple_tree_bark.png
- PCG_Trees/out/apple_tree_bark.obj
- PCG_Trees/out/apple_tree_bark.mtl

The PNG is generated procedurally and then used as an Image Texture.
"""

from __future__ import annotations

import os
import sys


def _ensure_import_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    pcg_root = os.path.abspath(os.path.join(here, ".."))
    if pcg_root not in sys.path:
        sys.path.insert(0, pcg_root)
    return pcg_root


def _cleanup_previous_run() -> None:
    try:
        import bpy  # type: ignore
    except Exception:
        return

    # Remove prior tree + details
    for obj in list(bpy.data.objects):
        if obj.name.startswith("ProceduralAppleTree") or obj.name.startswith("leaf") or obj.name.startswith("blossom"):
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception:
                pass

    # Remove prior collections (optional)
    for col_name in ("TreeDetails", "TreeDetailAssets"):
        col = bpy.data.collections.get(col_name)
        if col is not None:
            try:
                bpy.data.collections.remove(col)
            except Exception:
                pass


def main() -> None:
    pcg_root = _ensure_import_path()
    _cleanup_previous_run()

    # Ensure workspace version is used (Blender caches modules)
    for mod_name in list(sys.modules.keys()):
        if mod_name == "pcg_trees" or mod_name.startswith("pcg_trees."):
            del sys.modules[mod_name]

    from pcg_trees import TreeGenerator
    from pcg_trees.blender_io import apply_bark_material, export_obj_with_materials, prepare_mesh_for_uv, unwrap_uv_smart

    # Ensure there's at least one light for viewport/render previews
    try:
        import bpy  # type: ignore

        if not [o for o in bpy.data.objects if o.type == "LIGHT"]:
            light_data = bpy.data.lights.new(name="Sun", type="SUN")
            light_obj = bpy.data.objects.new(name="Sun", object_data=light_data)
            light_obj.location = (4.0, -4.0, 6.0)
            bpy.context.collection.objects.link(light_obj)
    except Exception:
        pass

    out_dir = os.path.join(pcg_root, "out")
    os.makedirs(out_dir, exist_ok=True)

    tex_path = os.path.join(out_dir, "apple_tree_bark.png")
    obj_path = os.path.join(out_dir, "apple_tree_bark.obj")

    # 1) Generate bark texture
    # NOTE: Texture generation at 2048x2048 can be slow inside Blender and may
    # cause MCP timeouts. Prefer pre-generating the PNG outside Blender and
    # letting this script reuse it.
    force_regen = "--regen-tex" in sys.argv
    if force_regen or not os.path.exists(tex_path):
        from pcg_trees.textures.bark import generate_young_apple_bark_rgb, write_png_rgb

        tex_size = 2048
        rgb = generate_young_apple_bark_rgb(
            width=tex_size,
            height=tex_size,
            seed=21,
            tileable=True,
            detail_scale=2.5,
        )
        write_png_rgb(tex_path, width=tex_size, height=tex_size, rgb=rgb)

    # 2) Create tree mesh
    tg = TreeGenerator(seed=42)
    tree = tg.generate_tree(height=3.5, width=1.2, thickness=0.10, branching_factor=3.0)
    tg.visualize_tree(tree, name="ProceduralAppleTree")

    # 3) Apply modifiers -> unwrap -> material -> export
    prepare_mesh_for_uv("ProceduralAppleTree")
    unwrap_uv_smart("ProceduralAppleTree", island_margin=0.02)
    # Keep MTL compatible with downstream tools: avoid writing map_Kd `-s` flags.
    # (Blender will emit `-s` when non-1 texture scaling is used.)
    apply_bark_material("ProceduralAppleTree", image_path=tex_path, uv_scale=1.0)
    export_obj_with_materials("ProceduralAppleTree", obj_path=obj_path, texture_path=tex_path)

    print("Exported:", obj_path)


if __name__ == "__main__":
    main()
