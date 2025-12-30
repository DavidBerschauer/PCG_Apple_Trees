from __future__ import annotations

import os
import shutil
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


def apply_bark_material(
    object_name: str,
    *,
    image_path: str,
    material_name: str = "BarkMaterial",
    uv_scale: float = 1.0,
) -> None:
    """Create/assign a bark material using the given PNG image."""

    if not HAS_BPY:
        raise RuntimeError("Material assignment requires Blender (bpy).")
    assert bpy is not None

    obj = bpy.data.objects.get(object_name)
    if obj is None or obj.type != "MESH":
        raise RuntimeError(f"Object not found or not a mesh: {object_name}")

    img = bpy.data.images.load(os.path.abspath(image_path), check_existing=True)
    # Ensure sRGB for diffuse
    try:
        img.colorspace_settings.name = "sRGB"
    except Exception:
        pass

    mat = bpy.data.materials.get(material_name)
    if mat is None:
        mat = bpy.data.materials.new(material_name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    # Reuse existing Principled if possible
    principled = None
    out = None
    for n in nodes:
        if n.type == "BSDF_PRINCIPLED":
            principled = n
        elif n.type == "OUTPUT_MATERIAL":
            out = n
    if principled is None:
        principled = nodes.new("ShaderNodeBsdfPrincipled")
        principled.location = (0, 0)
    if out is None:
        out = nodes.new("ShaderNodeOutputMaterial")
        out.location = (300, 0)

    # Image texture node
    tex = None
    for n in nodes:
        if n.type == "TEX_IMAGE" and getattr(n, "image", None) == img:
            tex = n
            break
    if tex is None:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.location = (-300, 0)

    # Ensure UV coordinates are used explicitly.
    texcoord = None
    for n in nodes:
        if n.type == "TEX_COORD":
            texcoord = n
            break
    if texcoord is None:
        texcoord = nodes.new("ShaderNodeTexCoord")
        texcoord.location = (-600, 0)

    try:
        vin = tex.inputs.get("Vector")
        if vin is not None and vin.is_linked:
            for l in list(vin.links):
                links.remove(l)
    except Exception:
        pass
    uv_out = texcoord.outputs.get("UV") or texcoord.outputs.get("Generated")
    use_mapping = abs(float(uv_scale) - 1.0) > 1e-6
    if use_mapping:
        mapping = None
        for n in nodes:
            if n.type == "MAPPING":
                mapping = n
                break
        if mapping is None:
            mapping = nodes.new("ShaderNodeMapping")
            mapping.location = (-450, 0)
        try:
            mapping.vector_type = "POINT"
        except Exception:
            pass
        try:
            s = float(uv_scale)
            mapping.inputs.get("Scale").default_value = (s, s, s)
        except Exception:
            pass

        if uv_out is not None and mapping.inputs.get("Vector") is not None:
            # Ensure single connection into Mapping
            try:
                vin = mapping.inputs.get("Vector")
                if vin is not None and vin.is_linked:
                    for l in list(vin.links):
                        links.remove(l)
            except Exception:
                pass
            links.new(uv_out, mapping.inputs.get("Vector"))

        if mapping.outputs.get("Vector") is not None and tex.inputs.get("Vector") is not None:
            links.new(mapping.outputs.get("Vector"), tex.inputs.get("Vector"))
    else:
        if uv_out is not None and tex.inputs.get("Vector") is not None:
            links.new(uv_out, tex.inputs.get("Vector"))

    # Link texture -> base color
    try:
        for l in list(links):
            if l.to_node == principled and l.to_socket.name == "Base Color":
                links.remove(l)
    except Exception:
        pass
    links.new(tex.outputs.get("Color"), principled.inputs.get("Base Color"))

    # A bit of roughness for bark
    try:
        principled.inputs.get("Roughness").default_value = 0.85
    except Exception:
        pass

    # Ensure output connection
    if not principled.outputs.get("BSDF").is_linked:
        links.new(principled.outputs.get("BSDF"), out.inputs.get("Surface"))
    else:
        # If linked elsewhere, still ensure surface is linked
        if not out.inputs.get("Surface").is_linked:
            links.new(principled.outputs.get("BSDF"), out.inputs.get("Surface"))

    # Assign to object
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)


def prepare_mesh_for_uv(object_name: str) -> None:
    """Apply modifiers (Skin/Subsurf) so the mesh has final geometry for UVs."""

    if not HAS_BPY:
        raise RuntimeError("Mesh preparation requires Blender (bpy).")
    assert bpy is not None

    obj = bpy.data.objects.get(object_name)
    if obj is None or obj.type != "MESH":
        raise RuntimeError(f"Object not found or not a mesh: {object_name}")

    # Make object active and selected
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    # Apply modifiers if possible
    for mod in list(obj.modifiers):
        try:
            bpy.ops.object.modifier_apply(modifier=mod.name)
        except Exception:
            pass


def unwrap_uv_smart(object_name: str, *, island_margin: float = 0.02) -> None:
    """Generate UVs using Smart UV Project (robust default)."""

    if not HAS_BPY:
        raise RuntimeError("UV unwrap requires Blender (bpy).")
    assert bpy is not None

    obj = bpy.data.objects.get(object_name)
    if obj is None or obj.type != "MESH":
        raise RuntimeError(f"Object not found or not a mesh: {object_name}")

    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    # Ensure UV layer exists
    if not obj.data.uv_layers:
        obj.data.uv_layers.new(name="UVMap")

    # Switch to edit mode for unwrap
    try:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=66.0, island_margin=float(island_margin))
    finally:
        try:
            bpy.ops.object.mode_set(mode="OBJECT")
        except Exception:
            pass


def export_obj_with_materials(
    object_name: str,
    *,
    obj_path: str,
    texture_path: Optional[str] = None,
) -> None:
    """Export selected object as OBJ+MTL.

    Note: ensures texture file sits next to the OBJ for reliable MTL references.
    """

    if not HAS_BPY:
        raise RuntimeError("OBJ export requires Blender (bpy).")
    assert bpy is not None

    obj = bpy.data.objects.get(object_name)
    if obj is None or obj.type != "MESH":
        raise RuntimeError(f"Object not found or not a mesh: {object_name}")

    abs_obj = os.path.abspath(obj_path)
    out_dir = os.path.dirname(abs_obj) or "."
    os.makedirs(out_dir, exist_ok=True)

    # Copy texture next to OBJ (so MTL can reference it with a simple filename)
    if texture_path is not None:
        src = os.path.abspath(texture_path)
        dst = os.path.join(out_dir, os.path.basename(src))
        if os.path.exists(src) and src != dst:
            try:
                shutil.copy2(src, dst)
            except Exception:
                pass

    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    def _call_filtered(op, **kwargs):
        try:
            props = set(op.get_rna_type().properties.keys())
            filtered = {k: v for k, v in kwargs.items() if k in props}
            return op(**filtered)
        except Exception:
            return op(**kwargs)

    exported = False

    # Blender 4+: wm.obj_export
    if hasattr(bpy.ops.wm, "obj_export"):
        _call_filtered(
            bpy.ops.wm.obj_export,
            filepath=abs_obj,
            export_selected_objects=True,
            export_materials=True,
            path_mode="COPY",
        )
        exported = True

    # Older: export_scene.obj
    elif hasattr(bpy.ops.export_scene, "obj"):
        _call_filtered(
            bpy.ops.export_scene.obj,
            filepath=abs_obj,
            use_selection=True,
            use_materials=True,
            path_mode="COPY",
        )
        exported = True

    if not exported:
        raise RuntimeError("No OBJ export operator found (wm.obj_export / export_scene.obj).")

    # Post-process MTL for maximum compatibility:
    # - Ensure map_Kd uses only a filename (no absolute path)
    # - Strip any unsupported flags (e.g. `-s` scaling)
    try:
        mtl_path = os.path.splitext(abs_obj)[0] + ".mtl"
        if texture_path is not None and os.path.exists(mtl_path):
            tex_name = os.path.basename(os.path.abspath(texture_path))
            lines_out = []
            with open(mtl_path, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    s = line.lstrip()
                    if s.startswith("map_Kd"):
                        lines_out.append(f"map_Kd {tex_name}\n")
                    else:
                        lines_out.append(line)
            with open(mtl_path, "w", encoding="utf-8") as f:
                f.writelines(lines_out)
    except Exception:
        pass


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
