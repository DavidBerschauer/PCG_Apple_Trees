from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

from .decorations import Instance, TreeDecorations
from .model import Tree
from .vector_math import Vec3


try:
    import bpy  # type: ignore

    HAS_BPY = True
except Exception:
    bpy = None  # type: ignore
    HAS_BPY = False


def visualize_tree(tree: Tree, *, name: str = "ProceduralAppleTree") -> Optional[str]:
    """Visualisiert den Baum in Blender via Mesh+Skin.

    Gibt den Objekt-Namen zurück oder None, wenn `bpy` nicht verfügbar ist.
    """

    if not HAS_BPY:
        return None

    assert bpy is not None

    verts: List[Vec3] = []
    radii: List[float] = []
    id_to_idx: Dict[int, int] = {}
    for nid, node in tree.nodes.items():
        id_to_idx[nid] = len(verts)
        verts.append(node.position)
        radii.append(max(0.0005, float(node.radius)))

    edges: List[Tuple[int, int]] = [(id_to_idx[s.start], id_to_idx[s.end]) for s in tree.segments]

    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    mesh.from_pydata(verts, edges, [])
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)

    skin = obj.modifiers.new(name="Skin", type="SKIN")
    _ = skin

    if obj.data.skin_vertices:
        layer = obj.data.skin_vertices[0].data
        for i, r in enumerate(radii):
            layer[i].radius = (r, r)

    subsurf = obj.modifiers.new(name="Subsurf", type="SUBSURF")
    subsurf.levels = 1
    subsurf.render_levels = 2

    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    try:
        bpy.ops.object.shade_smooth()
    except Exception:
        pass

    return obj.name


def save_stl(tree: Tree, filename: str, *, object_name: str = "ProceduralAppleTree") -> None:
    """Exportiert den Baum als STL (nur in Blender möglich)."""

    if not HAS_BPY:
        raise RuntimeError(
            "STL-Export benötigt Blender (`bpy`). Starte z.B.: blender --background --python generate_trees.py -- --stl out.stl"
        )

    assert bpy is not None
    os.makedirs(os.path.dirname(os.path.abspath(filename)) or ".", exist_ok=True)

    def _ensure_stl_exporter() -> None:
        try:
            if hasattr(bpy.ops.wm, "stl_export") or hasattr(bpy.ops.export_mesh, "stl"):
                return
            bpy.ops.preferences.addon_enable(module="io_mesh_stl")
        except Exception:
            pass

    _ensure_stl_exporter()

    obj = bpy.data.objects.get(object_name)
    if obj is None:
        created = visualize_tree(tree, name=object_name)
        if created is None:
            raise RuntimeError("Konnte Objekt in Blender nicht erzeugen.")
        obj = bpy.data.objects.get(created)
    if obj is None:
        raise RuntimeError("Baum-Objekt nicht gefunden.")

    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    try:
        for mod in list(obj.modifiers):
            try:
                bpy.ops.object.modifier_apply(modifier=mod.name)
            except Exception:
                pass
    except Exception:
        pass

    try:
        abs_path = os.path.abspath(filename)
        if hasattr(bpy.ops.wm, "stl_export"):
            bpy.ops.wm.stl_export(filepath=abs_path, export_selected_objects=True)
        elif hasattr(bpy.ops.export_mesh, "stl"):
            bpy.ops.export_mesh.stl(filepath=abs_path, use_selection=True)
        else:
            raise RuntimeError("Kein STL-Export-Operator gefunden (wm.stl_export / export_mesh.stl).")
    except Exception as e:
        raise RuntimeError(f"STL-Export fehlgeschlagen: {e}")


def instantiate_decorations(
    decorations: TreeDecorations,
    *,
    collection_name: str = "TreeDetails",
    mode: str = "empty",
    asset_collection_name: str = "TreeDetailAssets",
) -> Optional[str]:
    """Instanziert Decorations in Blender.

    - mode="empty": erzeugt pro Instanz ein Empty (minimal, schnell)
    - mode="mesh": erzeugt pro Instanz ein verlinktes Mesh-Objekt
      (Leaf/Blossom-Assets werden einmalig erstellt und dann instanziert).
    """

    if not HAS_BPY:
        return None
    assert bpy is not None

    if mode not in {"empty", "mesh"}:
        raise ValueError(f"Unknown mode={mode!r}. Expected 'empty' or 'mesh'.")

    col = bpy.data.collections.get(collection_name)
    if col is None:
        col = bpy.data.collections.new(collection_name)
        bpy.context.scene.collection.children.link(col)

    asset_col = None
    assets = None
    if mode == "mesh":
        asset_col = bpy.data.collections.get(asset_collection_name)
        if asset_col is None:
            asset_col = bpy.data.collections.new(asset_collection_name)
            bpy.context.scene.collection.children.link(asset_col)
        assets = _ensure_detail_assets(asset_col)

    created = 0
    for kind, insts in decorations.instances_by_kind.items():
        for inst in insts:
            if mode == "empty":
                _create_empty(inst, kind=kind, collection=col)
            else:
                assert assets is not None
                _create_mesh_instance(inst, kind=kind, collection=col, assets=assets)
            created += 1

    return f"{collection_name} ({created} instances)"


def _create_empty(inst: Instance, *, kind: str, collection) -> None:
    assert bpy is not None
    obj = bpy.data.objects.new(f"{kind}", None)
    obj.empty_display_type = 'PLAIN_AXES'
    obj.location = inst.position
    s = float(inst.scale)
    obj.scale = (s, s, s)
    # Rotation: hier bewusst nicht aus direction abgeleitet (minimaler Default).
    collection.objects.link(obj)


def _ensure_detail_assets(asset_collection):
    """Creates (or reuses) base mesh assets for known kinds.

    Returns a mapping kind -> prototype object.
    """

    assert bpy is not None
    proto_by_kind = {}

    # Leaf asset: simple thin solid-ish leaf (bmesh grid + small extrude)
    leaf_name = "LeafAsset_v2"
    leaf_obj = bpy.data.objects.get(leaf_name)
    if leaf_obj is None:
        leaf_obj = _create_leaf_asset(leaf_name)
        asset_collection.objects.link(leaf_obj)
    proto_by_kind["leaf"] = leaf_obj

    # Blossom asset: small icosphere
    blossom_name = "BlossomAsset_v2"
    blossom_obj = bpy.data.objects.get(blossom_name)
    if blossom_obj is None:
        blossom_obj = _create_blossom_asset(blossom_name)
        asset_collection.objects.link(blossom_obj)
    proto_by_kind["blossom"] = blossom_obj

    return proto_by_kind


def _create_leaf_asset(name: str):
    assert bpy is not None
    import bmesh  # type: ignore

    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm = bmesh.new()

    # Unit-sized leaf: length ~1 along +Z, width ~0.25 in X.
    # The instance scale then directly becomes the leaf size in meters.
    v0 = bm.verts.new((-0.125, 0.00, 0.00))
    v1 = bm.verts.new((0.125, 0.00, 0.00))
    v2 = bm.verts.new((0.090, 0.00, 1.00))
    v3 = bm.verts.new((-0.090, 0.00, 1.00))
    face = bm.faces.new((v0, v1, v2, v3))
    bm.faces.ensure_lookup_table()

    # Give a tiny thickness (3D) by extruding along +Y
    res = bmesh.ops.extrude_face_region(bm, geom=[face])
    verts_extruded = [e for e in res["geom"] if isinstance(e, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=verts_extruded, vec=(0.0, 0.004, 0.0))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.hide_render = True
    obj.hide_viewport = True
    return obj


def _create_blossom_asset(name: str):
    assert bpy is not None
    import bmesh  # type: ignore

    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm = bmesh.new()
    # Unit sphere; instance scale becomes blossom radius in meters.
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.hide_render = True
    obj.hide_viewport = True
    return obj


def _create_mesh_instance(inst: Instance, *, kind: str, collection, assets) -> None:
    assert bpy is not None
    from mathutils import Vector  # type: ignore

    proto = assets.get(kind)
    if proto is None:
        # Fallback: unknown kind -> empty
        _create_empty(inst, kind=kind, collection=collection)
        return

    obj = bpy.data.objects.new(f"{kind}", proto.data)
    obj.location = inst.position

    # Align local +Z axis with direction (if non-zero)
    d = Vector(inst.direction)
    if d.length > 1e-8:
        d.normalize()
        rot = Vector((0.0, 0.0, 1.0)).rotation_difference(d)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = rot

    s = float(inst.scale)
    obj.scale = (s, s, s)
    collection.objects.link(obj)
