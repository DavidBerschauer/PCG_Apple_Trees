from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, Iterable, List, Tuple

from ..model import Tree
from ..vector_math import Vec3, clamp, orthonormal_basis, v_add, v_len, v_mul, v_norm, v_sub


@dataclass(frozen=True)
class Tip:
    node_id: int
    position: Vec3
    direction: Vec3
    radius: float


def node_degrees(tree: Tree) -> Dict[int, int]:
    deg: Dict[int, int] = {nid: 0 for nid in tree.nodes.keys()}
    for s in tree.segments:
        deg[s.start] = deg.get(s.start, 0) + 1
        deg[s.end] = deg.get(s.end, 0) + 1
    return deg


def iter_tips(tree: Tree, *, min_z: float = 0.0) -> Iterable[Tip]:
    """Heuristik: 'Tips' = Nodes mit Degree 1 oberhalb min_z.

    Richtung wird aus dem einzigen Nachbarsegment abgeleitet.
    """

    deg = node_degrees(tree)

    # Nachbarn für Direction
    neighbors: Dict[int, List[int]] = {nid: [] for nid in tree.nodes.keys()}
    for s in tree.segments:
        neighbors[s.start].append(s.end)
        neighbors[s.end].append(s.start)

    for nid, d in deg.items():
        n = tree.nodes[nid]
        if d != 1:
            continue
        if n.position[2] < min_z:
            continue
        nb = neighbors.get(nid)
        if not nb:
            continue
        other = tree.nodes[nb[0]]
        axis = v_norm(v_sub(n.position, other.position))
        if v_len(axis) < 1e-8:
            axis = (0.0, 0.0, 1.0)
        yield Tip(node_id=nid, position=n.position, direction=axis, radius=float(n.radius))


def jitter_position(rng: random.Random, pos: Vec3, *, amount: float) -> Vec3:
    if amount <= 0:
        return pos
    j = (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))
    return v_add(pos, v_mul(v_norm(j), rng.uniform(0.0, amount)))


def scatter_around_axis(
    rng: random.Random,
    center: Vec3,
    *,
    axis: Vec3,
    radius: float,
    radial_jitter: float = 0.0,
    axial_jitter: float = 0.0,
    surface_offset: float = 0.0,
) -> Vec3:
    """Places a point mostly around (perpendicular to) an axis.

    Intended for placing leaves/blossoms on the *surface* of the tree mesh:
    - center: node position on skeleton
    - axis: branch direction at that node
    - radius: skeleton radius (used by Blender Skin modifier)
    """

    a = v_norm(axis)
    if v_len(a) < 1e-8:
        a = (0.0, 0.0, 1.0)
    u, v = orthonormal_basis(a)

    ang = rng.uniform(0.0, 6.283185307179586)
    base_r = max(0.0, float(radius) + float(surface_offset))
    r = max(0.0, base_r + rng.uniform(-radial_jitter, radial_jitter))

    # Offset around axis (surface-ish)
    off = v_add(v_mul(u, r * math.cos(ang)), v_mul(v, r * math.sin(ang)))
    # Small along-axis jitter to avoid perfect rings
    if axial_jitter > 0:
        off = v_add(off, v_mul(a, rng.uniform(-axial_jitter, axial_jitter)))

    return v_add(center, off)


def sample_subset(items: List[Tip], *, rng: random.Random, max_count: int) -> List[Tip]:
    if max_count <= 0 or not items:
        return []
    if len(items) <= max_count:
        return list(items)
    # ohne Replacement
    idxs = list(range(len(items)))
    rng.shuffle(idxs)
    return [items[i] for i in idxs[: max_count]]


def clamp_scale(x: float, lo: float, hi: float) -> float:
    return clamp(x, lo, hi)
