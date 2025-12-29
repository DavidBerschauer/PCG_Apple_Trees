"""Create a procedural tree in Blender and add details (leaves/blossoms).

This script is intended to be executed *inside Blender* (e.g. via Blender MCP).
It keeps the same sys.path approach as the other MCP helper, so it works from
arbitrary working directories.

Typical MCP usage pattern:
- Read this file content and exec() it in Blender's Python.
"""

from __future__ import annotations

import os
import sys


def _ensure_import_path() -> None:
    here = os.path.dirname(os.path.abspath(__file__))
    pcg_root = os.path.abspath(os.path.join(here, ".."))
    if pcg_root not in sys.path:
        sys.path.insert(0, pcg_root)


def _cleanup_previous_run() -> None:
    """Remove objects from previous runs to keep the scene tidy."""

    try:
        import bpy  # type: ignore
    except Exception:
        return

    # Delete previous detail objects by name prefix (robust even without scene context)
    for obj in list(bpy.data.objects):
        if obj.name.startswith("leaf") or obj.name.startswith("blossom"):
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception:
                pass

    # Delete detail collection if present (no bpy.context.scene required)
    detail_col = bpy.data.collections.get("TreeDetails")
    if detail_col is not None:
        for obj in list(getattr(detail_col, "objects", [])):
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception:
                pass
        try:
            bpy.data.collections.remove(detail_col)
        except Exception:
            pass

    # Delete asset collection (optional) and asset objects
    asset_col = bpy.data.collections.get("TreeDetailAssets")
    if asset_col is not None:
        for obj in list(getattr(asset_col, "objects", [])):
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception:
                pass
        try:
            bpy.data.collections.remove(asset_col)
        except Exception:
            pass

    for asset_name in ("LeafAsset_v2", "BlossomAsset_v2"):
        asset_obj = bpy.data.objects.get(asset_name)
        if asset_obj is not None:
            try:
                bpy.data.objects.remove(asset_obj, do_unlink=True)
            except Exception:
                pass

    # Delete previous tree objects by name prefix
    for obj in list(bpy.data.objects):
        if obj.name.startswith("ProceduralAppleTree"):
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception:
                pass


def main() -> None:
    _ensure_import_path()

    _cleanup_previous_run()

    # Blender-Sessions behalten Module oft im Cache. Falls bereits ein anderes
    # (z.B. installiertes) `pcg_trees` geladen wurde, erzwingen wir hier das
    # Neuladen aus dem Workspace-Pfad.
    for mod_name in list(sys.modules.keys()):
        if mod_name == "pcg_trees" or mod_name.startswith("pcg_trees."):
            del sys.modules[mod_name]

    from pcg_trees import (
        BlossomsFeature,
        LeavesFeature,
        TreeGenerator,
        apply_features,
    )
    from pcg_trees.blender_io import instantiate_decorations

    tg = TreeGenerator(seed=42)
    tree = tg.generate_tree(height=3.5, width=1.0, thickness=0.10, branching_factor=3.0)

    # Create trunk/branches mesh
    tg.visualize_tree(tree, name="ProceduralAppleTree")

    # Post-process details
    decorations = apply_features(tree, [LeavesFeature(), BlossomsFeature()], seed=123)

    # Instantiate as empties (lightweight placeholders)
    instantiate_decorations(decorations, collection_name="TreeDetails", mode="mesh")


if __name__ == "__main__":
    main()
