from __future__ import annotations

import json
import math
import os
import random
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

from . import blender_io
from .model import Tree, TreeNode, TreeSegment
from .vector_math import (
    Vec3,
    clamp,
    dir_from_angles,
    lerp,
    orthonormal_basis,
    v_add,
    v_len,
    v_mul,
    v_norm,
    v_sub,
)

if TYPE_CHECKING:
    from .decorations import TreeDecorations


class TreeGenerator:
    """Prozeduraler Apfelbaum-Generator.

    Ziel der ersten Iteration: eine einfache, "stachelige" Winter-Silhouette
    (Stamm + zufällige, aber plausible Äste). Spätere Iterationen können dann
    organische Krümmungen, Astprofile, Knubbel und feinere Verzweigungen ergänzen.
    """

    def __init__(self, seed: Optional[int] = None):
        self.seed = seed
        self._rng = random.Random(seed)

    def generate_tree(
        self,
        height: float,
        width: float,
        thickness: float,
        branching_factor: float,
        *,
        seed: Optional[int] = None,
    ) -> Tree:
        """Generate a procedural 3D apple tree structure.

        Parameter-Interpretation (erste, einfache Version):
        - height: Gesamthöhe
        - width: grober Kronenradius/Seitenausdehnung
        - thickness: Stammdicke (als Durchmesser interpretiert)
        - branching_factor: steuert primäre Astanzahl und sekundäre Verzweigungen
        """

        rng = self._rng if seed is None else random.Random(seed)

        MIN_BRANCH_DIAMETER_M = 0.005
        MIN_BRANCH_RADIUS_M = MIN_BRANCH_DIAMETER_M * 0.5
        YOUNG_DIAMETER_MIN_M = 0.005
        YOUNG_DIAMETER_MAX_M = 0.010
        YOUNG_RADIUS_MIN_M = YOUNG_DIAMETER_MIN_M * 0.5
        YOUNG_RADIUS_MAX_M = YOUNG_DIAMETER_MAX_M * 0.5

        crown_radius_base = max(0.05, width * 0.5)
        crown_radius_top = max(0.03, width * 0.25)

        TRUNK_CLEARANCE_M = 0.50
        trunk_clear_t = clamp(TRUNK_CLEARANCE_M / max(1e-6, height), 0.0, 0.95)

        def crown_radius_at(t: float) -> float:
            tt = clamp(t, 0.0, 1.0)
            return lerp(crown_radius_base, crown_radius_top, tt**1.15)

        base_radius = max(0.002, thickness * 0.5)
        top_radius = base_radius * 0.22

        trunk_segments = int(clamp(height * 5.0, 10.0, 28.0))
        sway_amp = clamp(width * 0.12, 0.04, 0.18)

        nodes: Dict[int, TreeNode] = {}
        segments: List[TreeSegment] = []
        next_id = 0

        trunk_ids: List[int] = []
        x, y = 0.0, 0.0
        vel_x, vel_y = 0.0, 0.0
        lean = v_norm((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), 0.0))

        graft_z = clamp(height * 0.05, 0.10, 0.30)
        graft_sigma = max(0.030, height * 0.011)
        graft_bulge = rng.uniform(0.65, 0.95)
        graft_offset_dir = v_norm((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), 0.0))
        graft_offset = width * rng.uniform(0.020, 0.050)
        graft_stub_done = False

        cut_count = 1 if rng.random() < 0.25 else 2
        cut_indices: List[int] = []
        for _ in range(cut_count):
            ci = int(rng.uniform(trunk_segments * 0.74, trunk_segments * 0.95))
            cut_indices.append(int(clamp(ci, 2, trunk_segments - 2)))
        cut_indices = sorted(set(cut_indices))
        cut_set = set(cut_indices)
        leader = v_norm((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), 0.0))

        bend_remaining = 0
        bend_total = 0
        bend_target_vx = 0.0
        bend_target_vy = 0.0

        for i in range(trunk_segments + 1):
            t = i / trunk_segments
            z = height * t
            sway_scale = (t**1.14) * sway_amp

            graft_w = math.exp(-((z - graft_z) / graft_sigma) ** 2)
            if graft_w > 1e-4 and 0 < i < trunk_segments:
                vel_x += leader[0] * graft_w * sway_amp * 0.010
                vel_y += leader[1] * graft_w * sway_amp * 0.010
                x += graft_offset_dir[0] * graft_w * graft_offset
                y += graft_offset_dir[1] * graft_w * graft_offset

            if i in cut_set and 2 < i < trunk_segments - 1:
                prev_dir = v_norm((vel_x, vel_y, 0.0))
                if v_len(prev_dir) < 1e-6:
                    prev_dir = v_norm((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), 0.0))
                stub_len = clamp(width * rng.uniform(0.06, 0.14), 0.04, 0.18)
                stub_dir = v_norm((prev_dir[0], prev_dir[1], rng.uniform(0.35, 0.75)))

                make_stub = True
                stub_dir_local = stub_dir
                stub_len_local = stub_len

                to_center = v_norm((-x, -y, 0.0))
                if v_len(to_center) < 1e-6:
                    to_center = v_norm((-prev_dir[0], -prev_dir[1], 0.0))
                noise2 = v_norm((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), 0.0))
                leader = v_norm(v_add(v_mul(to_center, 0.75), v_mul(noise2, 0.25)))

                bend_total = int(rng.uniform(4, 8))
                bend_remaining = bend_total
                target_impulse = sway_scale * rng.uniform(0.45, 0.70)
                bend_target_vx = leader[0] * target_impulse
                bend_target_vy = leader[1] * target_impulse
                vel_x *= 0.55
                vel_y *= 0.55
            else:
                make_stub = False
                stub_dir_local = (0.0, 0.0, 0.0)
                stub_len_local = 0.0

            if 0 < i < trunk_segments:
                accel = sway_scale * 0.14
                vel_x = vel_x * 0.82 + rng.uniform(-1.0, 1.0) * accel
                vel_y = vel_y * 0.82 + rng.uniform(-1.0, 1.0) * accel
                vel_x += lean[0] * accel * 0.15
                vel_y += lean[1] * accel * 0.15

                restore = lerp(0.008, 0.035, t) * sway_amp
                vel_x += (-x) * restore
                vel_y += (-y) * restore

                if bend_remaining > 0:
                    u = 1.0 - (bend_remaining / max(1, bend_total))
                    blend = lerp(0.18, 0.38, u)
                    vel_x = lerp(vel_x, bend_target_vx, blend)
                    vel_y = lerp(vel_y, bend_target_vy, blend)
                    bend_remaining -= 1

                x += vel_x
                y += vel_y

                r_xy = math.sqrt(x * x + y * y)
                if r_xy > sway_amp:
                    scale = sway_amp / max(1e-9, r_xy)
                    x *= scale
                    y *= scale
                    vel_x *= 0.5
                    vel_y *= 0.5

            radius = lerp(base_radius, top_radius, t)
            radius *= 1.0 + graft_bulge * graft_w

            nid = next_id
            next_id += 1
            nodes[nid] = TreeNode(id=nid, position=(x, y, z), radius=radius)
            trunk_ids.append(nid)
            if i > 0:
                segments.append(TreeSegment(start=trunk_ids[i - 1], end=nid, depth=0))

            if (
                (not graft_stub_done)
                and (graft_w > 0.55)
                and (1 < i < trunk_segments - 2)
                and (z >= TRUNK_CLEARANCE_M)
            ):
                graft_stub_done = True
                scar_dir = v_norm(
                    (
                        graft_offset_dir[0] + rng.uniform(-0.4, 0.4),
                        graft_offset_dir[1] + rng.uniform(-0.4, 0.4),
                        rng.uniform(0.05, 0.35),
                    )
                )
                scar_len = clamp(width * rng.uniform(0.03, 0.06), 0.02, 0.08)
                scar_pos = v_add((x, y, z), v_mul(scar_dir, scar_len))
                scar_id = next_id
                next_id += 1
                scar_r = min(YOUNG_RADIUS_MAX_M, max(MIN_BRANCH_RADIUS_M, radius * rng.uniform(0.08, 0.14)))
                nodes[scar_id] = TreeNode(id=scar_id, position=scar_pos, radius=scar_r)
                segments.append(TreeSegment(start=nid, end=scar_id, depth=2))

            if make_stub:
                stub_pos = v_add((x, y, z), v_mul(stub_dir_local, stub_len_local))
                stub_id = next_id
                next_id += 1
                nodes[stub_id] = TreeNode(id=stub_id, position=stub_pos, radius=radius * rng.uniform(0.45, 0.65))
                segments.append(TreeSegment(start=nid, end=stub_id, depth=1))

        major_count = int(clamp(16 + branching_factor * 4.6 + rng.uniform(-2.0, 2.5), 18.0, 32.0))
        spur_count = int(clamp(8 + branching_factor * 2.6 + rng.uniform(-2.0, 3.5), 8.0, 22.0))

        used_angles_by_band: Dict[int, List[float]] = {}

        def pick_azimuth(h_t: float) -> float:
            band = int(h_t * 6)
            used = used_angles_by_band.setdefault(band, [])
            for _ in range(12):
                a = rng.uniform(0.0, math.tau)
                if all(abs(((a - u + math.pi) % (2 * math.pi)) - math.pi) > math.radians(18) for u in used):
                    used.append(a)
                    return a
            a = rng.uniform(0.0, math.tau)
            used.append(a)
            return a

        def add_node(pos: Vec3, radius: float) -> int:
            nonlocal next_id
            nid = next_id
            next_id += 1
            nodes[nid] = TreeNode(id=nid, position=pos, radius=max(MIN_BRANCH_RADIUS_M, radius))
            return nid

        def add_segment(a: int, b: int, depth: int) -> None:
            segments.append(TreeSegment(start=a, end=b, depth=depth))

        def branch_profile(trunk_r: float, depth: int) -> Tuple[float, float]:
            if depth <= 1:
                r0 = trunk_r * rng.uniform(0.22, 0.40)
            else:
                r0 = trunk_r * rng.uniform(0.10, 0.20)
            r1 = r0 * rng.uniform(0.22, 0.42)
            return r0, r1

        major_attach_min = int(trunk_segments * 0.18)
        major_attach_max = int(trunk_segments * 0.98)
        major_attach_min = clamp(major_attach_min, 1, trunk_segments - 2)
        major_attach_max = clamp(major_attach_max, major_attach_min + 1, trunk_segments - 1)

        clear_i = 1
        for idx, nid in enumerate(trunk_ids):
            if nodes[nid].position[2] >= TRUNK_CLEARANCE_M:
                clear_i = idx
                break
        clear_i = int(clamp(clear_i, 1, trunk_segments - 2))
        major_attach_min = max(int(major_attach_min), clear_i)

        spur_attach_min = int(trunk_segments * 0.12)
        spur_attach_max = int(trunk_segments * 0.90)
        spur_attach_min = clamp(spur_attach_min, 1, trunk_segments - 2)
        spur_attach_max = clamp(spur_attach_max, spur_attach_min + 1, trunk_segments - 1)
        spur_attach_min = max(int(spur_attach_min), clear_i)

        max_nodes = int(clamp(1200 + branching_factor * 240, 1200, 2200))
        min_branch_radius = max(MIN_BRANCH_RADIUS_M, base_radius * 0.06)
        min_branch_length = max(width * 0.12, 0.10)

        SLENDERNESS_MAIN = 115.0
        SLENDERNESS_SECONDARY = 95.0
        SLENDERNESS_SPUR = 70.0

        trunk_attach_counts: Dict[int, int] = {}

        def pick_trunk_node(attach_i: int, *, limit: int, lo_i: int, hi_i: int) -> int:
            lo = int(clamp(lo_i, 1, trunk_segments - 2))
            hi = int(clamp(hi_i, lo + 1, trunk_segments - 1))
            center = int(clamp(attach_i, lo, hi))

            candidates = (0, 1, -1, 2, -2, 3, -3)
            for off in candidates:
                j = int(clamp(center + off, lo, hi))
                nid = trunk_ids[j]
                if trunk_attach_counts.get(nid, 0) < limit:
                    trunk_attach_counts[nid] = trunk_attach_counts.get(nid, 0) + 1
                    return j

            nid = trunk_ids[center]
            trunk_attach_counts[nid] = trunk_attach_counts.get(nid, 0) + 1
            return center

        def _one_year_shoot(
            parent_node: int,
            axis: Vec3,
            *,
            base_radius: float,
            length: float,
            depth: int,
        ) -> None:
            nonlocal next_id
            if next_id + 2 >= max_nodes:
                return

            parent_pos = nodes[parent_node].position

            side, side2 = orthonormal_basis(axis)

            a = rng.uniform(0.0, math.tau)
            out = v_norm(v_add(v_mul(side, math.cos(a)), v_mul(side2, math.sin(a) * 0.35)))

            theta = math.radians(rng.uniform(45.0, 100.0))
            d = v_norm(v_add(v_mul(out, math.sin(theta)), v_mul(axis, math.cos(theta))))

            mid = v_add(parent_pos, v_mul(d, length * 0.55))
            tip = v_add(parent_pos, v_mul(d, length))
            r0 = clamp(base_radius, YOUNG_RADIUS_MIN_M, YOUNG_RADIUS_MAX_M)
            r1 = max(MIN_BRANCH_RADIUS_M, r0 * rng.uniform(0.60, 0.80))
            n1 = add_node(mid, radius=r0)
            n2 = add_node(tip, radius=r1)
            add_segment(parent_node, n1, depth=depth)
            add_segment(n1, n2, depth=depth)

        def _grow_branch(
            attach_node: int,
            direction: Vec3,
            length: float,
            *,
            depth: int,
            age: int,
            max_depth: int,
            is_spur: bool = False,
        ) -> List[int]:
            nonlocal next_id
            if next_id >= max_nodes:
                return [attach_node]

            attach_pos = nodes[attach_node].position
            parent_r = nodes[attach_node].radius
            attach_t = clamp((attach_pos[2] / max(1e-6, height)), 0.0, 1.0)

            r0, r_end = branch_profile(parent_r, depth=depth)
            age_scale = 1.0 + 0.06 * clamp(age - 1, 0, 12)
            r0 = min(parent_r * 0.85, r0 * age_scale)
            r_end = r_end * (0.85 + 0.05 * age)

            if is_spur or age <= 2:
                r0 = clamp(r0, YOUNG_RADIUS_MIN_M, YOUNG_RADIUS_MAX_M)
                r_end = clamp(r_end, YOUNG_RADIUS_MIN_M, YOUNG_RADIUS_MAX_M)

            r0 = max(min_branch_radius, r0)
            r0 = min(parent_r * 0.90, r0)
            r_end = max(min_branch_radius, min(r0 * 0.85, r_end))

            slender = SLENDERNESS_SPUR if is_spur else (SLENDERNESS_MAIN if depth <= 1 else SLENDERNESS_SECONDARY)
            max_len_by_slenderness = max(0.06, min(r0, r_end) * slender)
            if not is_spur:
                length = min(length, max(min_branch_length, max_len_by_slenderness))
            else:
                length = min(length, max(0.08, max_len_by_slenderness))

            if (r0 < min_branch_radius) or (length < min_branch_length and (not is_spur)):
                return [attach_node]

            collar1_len = clamp(length * 0.05, width * 0.02, width * 0.06)
            collar2_len = clamp(length * 0.16, width * 0.05, width * 0.18)
            collar1_r = r0 * rng.uniform(0.45, 0.62)
            collar2_r = r0 * rng.uniform(0.85, 0.98)

            collar1_r = max(min_branch_radius, collar1_r)
            collar2_r = max(min_branch_radius, collar2_r)

            collar1_pos = v_add(attach_pos, v_mul(direction, collar1_len))
            collar2_pos = v_add(attach_pos, v_mul(direction, collar2_len))

            c1 = add_node(collar1_pos, radius=collar1_r)
            c2 = add_node(collar2_pos, radius=collar2_r)
            add_segment(attach_node, c1, depth=depth)
            add_segment(c1, c2, depth=depth)

            remaining = max(0.0, length - collar2_len)
            steps_min = 7 if (not is_spur) else 4
            steps_max = 14 if (not is_spur) else 7
            steps_max = max(5, int(steps_max * (0.82 ** (depth - 1))))
            steps = int(clamp(remaining / max(width * 0.075, 1e-6), steps_min, steps_max))
            step_len = remaining / max(1, steps)

            prune_events = 0
            if not is_spur:
                prune_events = int(
                    clamp((age - 2) * 0.55 + branching_factor * 0.20 + rng.uniform(-0.6, 1.3), 0, 3)
                )
            event_indices: List[int] = []
            if prune_events > 0 and steps > 6:
                tries = 0
                while len(event_indices) < prune_events and tries < 25:
                    tries += 1
                    cand_i = int(rng.uniform(2, steps - 2))
                    if all(abs(cand_i - e) >= 3 for e in event_indices):
                        event_indices.append(cand_i)
                event_indices = sorted(event_indices)

            path_ids = [attach_node, c1, c2]
            pos = collar2_pos
            forward = direction

            shoot_count = 0
            last_shoot_step = -10_000
            shoot_budget = 0
            if (not is_spur) and depth <= 2:
                density = lerp(0.85, 1.20, clamp(age / 7.0, 0.0, 1.0))
                shoot_budget = int(clamp((length / 0.18) * density, 0, 10))
            shoot_min_step_gap = 4
            attachments_per_node: Dict[int, int] = {}

            for si in range(steps):
                if next_id >= max_nodes:
                    break

                progress = (si + 1) / steps
                wobble = lerp(0.04, 0.30, progress) * (1.0 if not is_spur else 0.75)
                down_bias = lerp(0.03, -0.10, attach_t)
                if is_spur:
                    down_bias = lerp(0.03, -0.04, attach_t)
                up_bias = down_bias * lerp(0.65, 1.00, progress)

                noise = v_norm((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), rng.uniform(-0.5, 0.9)))
                cand = v_add(v_mul(forward, 1.0 - wobble), v_mul(noise, wobble))
                cand = (cand[0], cand[1], cand[2] + up_bias)
                cand = v_norm(cand)

                blend = lerp(0.12, 0.34, progress)
                cand = v_norm(v_add(v_mul(forward, 1.0 - blend), v_mul(cand, blend)))

                min_down = lerp(-0.35, -0.85, attach_t)
                if is_spur:
                    min_down = max(min_down, -0.35)
                if cand[2] < min_down:
                    cand = v_norm((cand[0], cand[1], min_down))

                if si in event_indices:
                    stub_len = clamp(width * rng.uniform(0.03, 0.08), 0.02, 0.12)
                    stub_dir = v_norm(
                        (
                            forward[0] + rng.uniform(-0.25, 0.25),
                            forward[1] + rng.uniform(-0.25, 0.25),
                            rng.uniform(0.15, 0.55),
                        )
                    )
                    stub_pos = v_add(pos, v_mul(stub_dir, stub_len))
                    stub_r = max(min_branch_radius, lerp(r0, r_end, progress) * rng.uniform(0.55, 0.80))
                    stub_len = min(stub_len, max(0.03, stub_r * SLENDERNESS_SPUR))
                    stub_pos = v_add(pos, v_mul(stub_dir, stub_len))
                    stub_id = add_node(stub_pos, radius=stub_r)
                    add_segment(path_ids[-1], stub_id, depth=depth + 1)
                    attachments_per_node[path_ids[-1]] = attachments_per_node.get(path_ids[-1], 0) + 1

                    side, side2 = orthonormal_basis(forward)
                    a = rng.uniform(0.0, math.tau)
                    turn = rng.uniform(0.35, 0.75)
                    turn_vec = v_norm(v_add(v_mul(side, math.cos(a)), v_mul(side2, math.sin(a))))
                    new_dir = v_norm(v_add(v_mul(forward, 1.0 - turn), v_mul(turn_vec, turn)))
                    min_z = -0.55 if not is_spur else -0.25
                    new_dir = v_norm(
                        (
                            new_dir[0],
                            new_dir[1],
                            max(
                                min_z,
                                new_dir[2]
                                + rng.uniform(0.00, 0.25)
                                - lerp(0.05, 0.25, attach_t),
                            ),
                        )
                    )
                    cand = v_norm(v_add(v_mul(cand, 0.55), v_mul(new_dir, 0.45)))

                forward = cand
                pos = v_add(pos, v_mul(forward, step_len))

                r = lerp(
                    r0,
                    r_end,
                    clamp((collar2_len + remaining * progress) / max(length, 1e-6), 0.0, 1.0),
                )
                nid = add_node(pos, radius=r)
                add_segment(path_ids[-1], nid, depth=depth)
                path_ids.append(nid)

                if (
                    (not is_spur)
                    and depth <= 2
                    and shoot_count < shoot_budget
                    and si >= 2
                    and (si - last_shoot_step) >= shoot_min_step_gap
                    and all(abs(si - e) >= 2 for e in event_indices)
                    and (0.18 <= progress <= 0.92)
                    and attachments_per_node.get(nid, 0) == 0
                    and rng.random() < lerp(0.07, 0.16, clamp(age / 8.0, 0.0, 1.0))
                ):
                    axis = forward
                    shoot_len = rng.uniform(0.08, 0.16)
                    shoot_r = rng.uniform(YOUNG_RADIUS_MIN_M, YOUNG_RADIUS_MAX_M)
                    _one_year_shoot(nid, axis, base_radius=shoot_r, length=shoot_len, depth=depth + 2)
                    shoot_count += 1
                    last_shoot_step = si
                    attachments_per_node[nid] = 1

            if (
                depth < max_depth
                and (not is_spur)
                and age >= 3
                and len(path_ids) >= 9
                and next_id < max_nodes
            ):
                base_children = int(
                    clamp((age - 3) * 0.30 + branching_factor * 0.20 + rng.uniform(-0.8, 1.0), 0, 3)
                )
                base_children = int(clamp(base_children * (0.55 ** (depth - 1)), 0, 2))
                if base_children > 0:
                    candidate_indices = list(range(4, len(path_ids) - 3))
                    rng.shuffle(candidate_indices)
                    used = 0
                    for idx in candidate_indices:
                        if used >= base_children or next_id >= max_nodes:
                            break
                        frac = idx / max(1, len(path_ids) - 1)
                        if frac < 0.45 and rng.random() < 0.65:
                            continue

                        parent_node = path_ids[idx]
                        prev_id = path_ids[idx - 1]
                        next_id_local = path_ids[idx + 1]
                        axis = v_norm(v_sub(nodes[next_id_local].position, nodes[prev_id].position))
                        if v_len(axis) < 1e-6:
                            continue

                        side, side2 = orthonormal_basis(axis)
                        a = rng.uniform(0.0, math.tau)
                        out = v_norm(v_add(v_mul(side, math.cos(a)), v_mul(side2, math.sin(a))))
                        child_dir = v_norm(v_add(v_mul(out, 0.78), v_mul(axis, 0.22)))
                        child_dir = v_norm(
                            (
                                child_dir[0],
                                child_dir[1],
                                max(-0.06, child_dir[2] + rng.uniform(0.05, 0.30)),
                            )
                        )

                        child_age = max(1, age - rng.randint(1, 3))
                        child_len = length * rng.uniform(0.50, 0.85) * ((child_age / max(1, age)) ** 0.70)
                        child_len = clamp(child_len, width * 0.14, width * 1.00)
                        if child_len < min_branch_length:
                            continue

                        _grow_branch(
                            attach_node=parent_node,
                            direction=child_dir,
                            length=child_len,
                            depth=depth + 1,
                            age=child_age,
                            max_depth=max_depth,
                            is_spur=False,
                        )
                        used += 1
                        attachments_per_node[parent_node] = attachments_per_node.get(parent_node, 0) + 1

            return path_ids

        max_depth = 2

        scaffold_count = int(clamp(2 + branching_factor * 0.4 + rng.uniform(-0.2, 1.2), 2, 4))
        for _ in range(scaffold_count):
            u = rng.random() ** 0.80
            attach_t = lerp(max(0.14, trunk_clear_t), 0.32, u)
            attach_i_raw = int(clamp(attach_t * trunk_segments, major_attach_min, major_attach_max))
            attach_i = pick_trunk_node(attach_i_raw, limit=2, lo_i=major_attach_min, hi_i=major_attach_max)
            attach_node = trunk_ids[attach_i]
            attach_t = attach_i / trunk_segments

            az = pick_azimuth(attach_t)
            angle_from_vertical = rng.uniform(math.radians(80), math.radians(125))
            direction = dir_from_angles(az, angle_from_vertical)
            direction = v_norm((direction[0], direction[1], direction[2] - rng.uniform(0.18, 0.35)))

            max_len = crown_radius_at(attach_t) * rng.uniform(0.95, 1.18)
            length = clamp(max_len, crown_radius_top * 0.60, crown_radius_base * 1.12)
            age = int(clamp(5 + branching_factor * 1.2 + rng.uniform(-1.0, 2.5), 4, 10))
            _grow_branch(
                attach_node=attach_node,
                direction=direction,
                length=length,
                depth=1,
                age=age,
                max_depth=max_depth,
                is_spur=False,
            )

        primary_lower_count = int(clamp(3 + branching_factor * 0.3 + rng.uniform(-0.5, 1.5), 3, 5))
        for _ in range(primary_lower_count):
            u = rng.random() ** 0.75
            attach_t = lerp(max(0.14, trunk_clear_t), 0.32, u)
            attach_i_raw = int(clamp(attach_t * trunk_segments, major_attach_min, major_attach_max))
            attach_i = pick_trunk_node(attach_i_raw, limit=2, lo_i=major_attach_min, hi_i=major_attach_max)
            attach_node = trunk_ids[attach_i]
            attach_t = attach_i / trunk_segments

            az = pick_azimuth(attach_t)
            angle_from_vertical = rng.uniform(math.radians(82), math.radians(132))
            direction = dir_from_angles(az, angle_from_vertical)
            direction = v_norm((direction[0], direction[1], direction[2] - rng.uniform(0.22, 0.45)))

            max_len = crown_radius_at(attach_t) * rng.uniform(1.10, 1.45)
            length = clamp(max_len, crown_radius_top * 0.70, crown_radius_base * 1.28)

            age = int(clamp(4 + branching_factor * 0.9 + rng.uniform(-1.0, 1.5), 3, 8))
            _grow_branch(
                attach_node=attach_node,
                direction=direction,
                length=length,
                depth=1,
                age=age,
                max_depth=1,
                is_spur=False,
            )

        major_attach_ts: List[float] = []
        bins = int(clamp(7 + branching_factor * 0.8, 7, 10))
        t_lo, t_hi = max(0.18, trunk_clear_t), 0.92
        for b in range(bins):
            band_t0 = lerp(t_lo, t_hi, b / bins)
            band_t1 = lerp(t_lo, t_hi, (b + 1) / bins)
            per_band = int(round(lerp(3.0, 1.0, b / max(1, bins - 1))))
            if b <= 2 and rng.random() < 0.50:
                per_band += 1
            for _ in range(per_band):
                major_attach_ts.append(rng.uniform(band_t0, band_t1))
        while len(major_attach_ts) < major_count:
            u = rng.random() ** 0.70
            major_attach_ts.append(lerp(0.16, 0.84, u))
        rng.shuffle(major_attach_ts)

        for attach_t in major_attach_ts[:major_count]:
            attach_i_raw = int(clamp(attach_t * trunk_segments, major_attach_min, major_attach_max))
            attach_i = pick_trunk_node(attach_i_raw, limit=2, lo_i=major_attach_min, hi_i=major_attach_max)
            attach_node = trunk_ids[attach_i]
            attach_t = attach_i / trunk_segments

            az = pick_azimuth(attach_t)
            max_ang = lerp(math.radians(110), math.radians(135), attach_t)
            angle_from_vertical = rng.uniform(math.radians(70), max_ang)
            direction = dir_from_angles(az, angle_from_vertical)
            droop = lerp(0.18, 0.70, attach_t)
            direction = v_norm((direction[0], direction[1], direction[2] - droop))

            max_len = crown_radius_at(attach_t) * rng.uniform(0.78, 1.05)
            length = clamp(max_len, crown_radius_top * 0.60, crown_radius_base * 1.05)

            age = int(clamp(2 + branching_factor * 1.2 + rng.uniform(-1.5, 2.0), 2, 7))
            _grow_branch(
                attach_node=attach_node,
                direction=direction,
                length=length,
                depth=1,
                age=age,
                max_depth=max_depth,
                is_spur=False,
            )

        top_count = int(clamp(14 + branching_factor * 2.6 + rng.uniform(-1.0, 5.0), 14, 30))
        for _ in range(top_count):
            u = rng.random() ** 0.95
            attach_t = lerp(0.60, 0.96, u)
            attach_i_raw = int(clamp(attach_t * trunk_segments, major_attach_min, major_attach_max))
            attach_i = pick_trunk_node(attach_i_raw, limit=3, lo_i=major_attach_min, hi_i=major_attach_max)
            attach_node = trunk_ids[attach_i]
            attach_t = attach_i / trunk_segments

            az = pick_azimuth(attach_t)
            angle_from_vertical = rng.uniform(math.radians(60), math.radians(145))
            direction = dir_from_angles(az, angle_from_vertical)
            if rng.random() < 0.22:
                lift = rng.uniform(-0.10, 0.10)
                direction = v_norm((direction[0], direction[1], direction[2] + lift))
            else:
                direction = v_norm((direction[0], direction[1], direction[2] - rng.uniform(0.35, 0.80)))

            max_len = crown_radius_at(attach_t) * rng.uniform(0.35, 0.60)
            length = clamp(max_len, crown_radius_top * 0.25, crown_radius_top * 0.85)
            age = int(clamp(2 + rng.uniform(0.0, 3.0), 2, 5))
            _grow_branch(
                attach_node=attach_node,
                direction=direction,
                length=length,
                depth=1,
                age=age,
                max_depth=1,
                is_spur=False,
            )

        apex_count = int(clamp(2 + branching_factor * 0.7 + rng.uniform(-0.5, 1.5), 2, 6))
        for _ in range(apex_count):
            u = rng.random() ** 0.85
            attach_t = lerp(0.88, 0.995, u)
            attach_i_raw = int(clamp(attach_t * trunk_segments, major_attach_min, trunk_segments - 1))
            attach_i = pick_trunk_node(attach_i_raw, limit=3, lo_i=major_attach_min, hi_i=trunk_segments - 1)
            attach_node = trunk_ids[attach_i]
            attach_t = attach_i / trunk_segments

            az = pick_azimuth(attach_t)
            angle_from_vertical = rng.uniform(math.radians(25), math.radians(85))
            direction = dir_from_angles(az, angle_from_vertical)
            direction = v_norm(
                (
                    direction[0] + rng.uniform(-0.12, 0.12),
                    direction[1] + rng.uniform(-0.12, 0.12),
                    direction[2] + rng.uniform(0.05, 0.25),
                )
            )

            max_len = crown_radius_top * rng.uniform(0.55, 1.05)
            length = clamp(max_len, 0.14, crown_radius_top * 1.35)
            age = int(clamp(2 + rng.uniform(0.0, 2.0), 2, 4))
            _grow_branch(
                attach_node=attach_node,
                direction=direction,
                length=length,
                depth=1,
                age=age,
                max_depth=1,
                is_spur=False,
            )

        for _ in range(spur_count):
            u = rng.random() ** 0.85
            attach_i_raw = int(spur_attach_min + u * (spur_attach_max - spur_attach_min))
            attach_i = pick_trunk_node(attach_i_raw, limit=4, lo_i=spur_attach_min, hi_i=spur_attach_max)
            attach_node = trunk_ids[attach_i]
            attach_t = attach_i / trunk_segments

            az = pick_azimuth(attach_t)
            angle_from_vertical = rng.uniform(math.radians(65), math.radians(115))
            direction = dir_from_angles(az, angle_from_vertical)
            direction = v_norm((direction[0], direction[1], max(-0.40, direction[2] - lerp(0.05, 0.25, attach_t))))

            length = clamp(crown_radius_at(attach_t) * rng.uniform(0.16, 0.35), 0.10, 0.32)
            age = int(clamp(1 + rng.uniform(0.5, 3.0), 1, 4))
            _grow_branch(
                attach_node=attach_node,
                direction=direction,
                length=length,
                depth=1,
                age=age,
                max_depth=1,
                is_spur=True,
            )

        return Tree(
            nodes=nodes,
            segments=segments,
            meta={
                "height": float(height),
                "width": float(width),
                "thickness": float(thickness),
                "branching_factor": float(branching_factor),
                "seed": int(seed if seed is not None else (self.seed if self.seed is not None else -1)),
                "generator": "TreeGenerator:v22_apex_branches_no_top_gap",
            },
        )

    def visualize_tree(self, tree: Tree, *, name: str = "ProceduralAppleTree") -> Optional[str]:
        return blender_io.visualize_tree(tree, name=name)

    def save_tree(self, tree: Tree, filename: str, decorations: Optional["TreeDecorations"] = None) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(filename)) or ".", exist_ok=True)
        payload = tree.to_dict()
        if decorations is not None:
            payload["decorations"] = decorations.to_dict()

        with open(filename, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

    def save_stl(self, tree: Tree, filename: str, *, object_name: str = "ProceduralAppleTree") -> None:
        blender_io.save_stl(tree, filename, object_name=object_name)
