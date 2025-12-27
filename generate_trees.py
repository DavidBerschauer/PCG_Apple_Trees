
from __future__ import annotations

import argparse
import json
import math
import os
import random
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Sequence, Tuple


try:
    import bpy  # type: ignore

    _HAS_BPY = True
except Exception:
    bpy = None  # type: ignore
    _HAS_BPY = False


Vec3 = Tuple[float, float, float]


def _v_add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _v_sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _v_mul(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def _v_len(a: Vec3) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def _v_norm(a: Vec3) -> Vec3:
    l = _v_len(a)
    if l <= 1e-12:
        return (0.0, 0.0, 0.0)
    return (a[0] / l, a[1] / l, a[2] / l)


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _dir_from_angles(azimuth: float, angle_from_vertical: float) -> Vec3:
    # angle_from_vertical: 0 = straight up, pi/2 = horizontal
    sin_t = math.sin(angle_from_vertical)
    cos_t = math.cos(angle_from_vertical)
    return (math.cos(azimuth) * sin_t, math.sin(azimuth) * sin_t, cos_t)


@dataclass(frozen=True)
class TreeNode:
    id: int
    position: Vec3
    radius: float


@dataclass(frozen=True)
class TreeSegment:
    start: int
    end: int
    depth: int


@dataclass
class Tree:
    nodes: Dict[int, TreeNode]
    segments: List[TreeSegment]
    meta: Dict[str, float | int | str]

    def to_dict(self) -> dict:
        return {
            "nodes": {str(k): asdict(v) for k, v in self.nodes.items()},
            "segments": [asdict(s) for s in self.segments],
            "meta": self.meta,
        }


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

        # Apfelbaum-Heuristiken (Winter): keine „Dornen“.
        # Mindestdurchmesser: 0,5 cm => Radius 0,0025 m.
        MIN_BRANCH_DIAMETER_M = 0.005
        MIN_BRANCH_RADIUS_M = MIN_BRANCH_DIAMETER_M * 0.5
        # Einjähriges Holz: typ. 0,5–1,0 cm Durchmesser.
        YOUNG_DIAMETER_MIN_M = 0.005
        YOUNG_DIAMETER_MAX_M = 0.010
        YOUNG_RADIUS_MIN_M = YOUNG_DIAMETER_MIN_M * 0.5
        YOUNG_RADIUS_MAX_M = YOUNG_DIAMETER_MAX_M * 0.5

        # Interpretation: width ist der DURCHMESSER der Krone nahe der Basis (in Metern).
        # Pyramidal: unten ~width, oben ~0.5*width (kein Tannenbaum, aber deutlich weniger oben).
        crown_radius_base = max(0.05, width * 0.5)
        crown_radius_top = max(0.03, width * 0.25)

        # Stammfuß: erste ~50cm sollen in der Regel astfrei bleiben (Orchard-Training).
        TRUNK_CLEARANCE_M = 0.50
        trunk_clear_t = _clamp(TRUNK_CLEARANCE_M / max(1e-6, height), 0.0, 0.95)

        def crown_radius_at(t: float) -> float:
            tt = _clamp(t, 0.0, 1.0)
            # oben etwas schneller verjüngen
            return _lerp(crown_radius_base, crown_radius_top, tt**1.15)
        base_radius = max(0.002, thickness * 0.5)  # thickness ~ Durchmesser
        top_radius = base_radius * 0.22

        # Stamm: segmentierte Polyline, bewusst "krumm und schief" aber ohne Zickzack.
        trunk_segments = int(_clamp(height * 5.0, 10.0, 28.0))
        # Breite ist Kronen-DURCHMESSER: Stamm-Drift darf die Krone nicht „verdoppeln“.
        sway_amp = _clamp(width * 0.12, 0.04, 0.18)
        nodes: Dict[int, TreeNode] = {}
        segments: List[TreeSegment] = []
        next_id = 0

        trunk_ids: List[int] = []
        x, y = 0.0, 0.0
        vel_x, vel_y = 0.0, 0.0
        # globaler Lean, damit der Stamm nicht immer "zentriert" wirkt
        lean = _v_norm((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), 0.0))

        # Veredelungsstelle (Graft-Union): knapp über dem Boden als Verdickung
        graft_z = _clamp(height * 0.05, 0.10, 0.30)  # Meter
        # enger + stärker, damit die Veredelungsstelle klar erkennbar ist
        graft_sigma = max(0.030, height * 0.011)
        graft_bulge = rng.uniform(0.65, 0.95)
        graft_offset_dir = _v_norm((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), 0.0))
        graft_offset = width * rng.uniform(0.020, 0.050)
        graft_stub_done = False

        # Wiederholtes Kappen: 1–2 "Leader-Wechsel" im oberen Drittel erzeugen stärkere Knicke.
        # Wir wählen Segment-Indizes, an denen die Stammrichtung abrupt neu "ansetzt".
        cut_count = 1 if rng.random() < 0.25 else 2
        cut_indices: List[int] = []
        for _ in range(cut_count):
            # bewusst sehr weit oben, damit "wiederholtes Kappen" sichtbar wird
            ci = int(rng.uniform(trunk_segments * 0.74, trunk_segments * 0.95))
            cut_indices.append(int(_clamp(ci, 2, trunk_segments - 2)))
        cut_indices = sorted(set(cut_indices))
        cut_set = set(cut_indices)
        leader = _v_norm((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), 0.0))

        # Nach Kapp-Schnitt: neue Mitte wird über mehrere Segmente "zurück erzogen"
        bend_remaining = 0
        bend_total = 0
        bend_target_vx = 0.0
        bend_target_vy = 0.0
        for i in range(trunk_segments + 1):
            t = i / trunk_segments
            z = height * t
            # geglätteter Drift ("wachsend"), oben stärker; unten stabil
            sway_scale = (t**1.14) * sway_amp

            # Veredelung: kleine Richtungsänderung + Bulge um graft_z
            graft_w = math.exp(-((z - graft_z) / graft_sigma) ** 2)
            if graft_w > 1e-4 and 0 < i < trunk_segments:
                # kleine Richtungsänderung und seitliche "Stufe" an der Veredelung
                vel_x += leader[0] * graft_w * sway_amp * 0.010
                vel_y += leader[1] * graft_w * sway_amp * 0.010
                x += graft_offset_dir[0] * graft_w * graft_offset
                y += graft_offset_dir[1] * graft_w * graft_offset

            # Leader-Wechsel / Kapp-Schnitt: neuer Leittrieb, aber ohne "Teleport".
            # Der Knick entsteht, weil die aktuelle Mitte "abhaut" und danach über mehrere Segmente
            # zur besseren Richtung zurückgeführt wird.
            if i in cut_set and 2 < i < trunk_segments - 1:
                # "abgeschnittener" alter Leittrieb als kurzer Stub
                prev_dir = _v_norm((vel_x, vel_y, 0.0))
                if _v_len(prev_dir) < 1e-6:
                    prev_dir = _v_norm((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), 0.0))
                stub_len = _clamp(width * rng.uniform(0.06, 0.14), 0.04, 0.18)
                # Stub leicht nach oben, damit es wie abgeschnittene Spitze wirkt
                stub_dir = _v_norm((prev_dir[0], prev_dir[1], rng.uniform(0.35, 0.75)))

                # Wir erzeugen den Stub am Ende der vorherigen Position (x,y,z) erst nachdem der Node existiert.
                # Daher merken wir uns, dass wir gleich danach einen Stub anlegen.
                make_stub = True
                stub_dir_local = stub_dir
                stub_len_local = stub_len

                # "richtige" Richtung: zurück Richtung Stamm-Mitte (Erziehung), mit etwas Variation
                to_center = _v_norm((-x, -y, 0.0))
                if _v_len(to_center) < 1e-6:
                    to_center = _v_norm((-prev_dir[0], -prev_dir[1], 0.0))
                noise2 = _v_norm((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), 0.0))
                leader = _v_norm(_v_add(_v_mul(to_center, 0.75), _v_mul(noise2, 0.25)))

                # Bend-Phase: mehrere Segmente lang Richtung wechseln (weniger "Haken")
                bend_total = int(rng.uniform(4, 8))
                bend_remaining = bend_total
                target_impulse = sway_scale * rng.uniform(0.45, 0.70)
                bend_target_vx = leader[0] * target_impulse
                bend_target_vy = leader[1] * target_impulse
                # Dämpfen statt Springen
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
                # leichter Lean-Anteil, der mit der Höhe zunimmt
                vel_x += lean[0] * accel * 0.15
                vel_y += lean[1] * accel * 0.15

                # Erziehung: sanfte Rückstellkraft Richtung (0,0) – oben etwas stärker
                restore = _lerp(0.008, 0.035, t) * sway_amp
                vel_x += (-x) * restore
                vel_y += (-y) * restore

                # Bend-Phase nach Kapp-Schnitt: graduell zur neuen Mitte
                if bend_remaining > 0:
                    u = 1.0 - (bend_remaining / max(1, bend_total))
                    blend = _lerp(0.18, 0.38, u)
                    vel_x = _lerp(vel_x, bend_target_vx, blend)
                    vel_y = _lerp(vel_y, bend_target_vy, blend)
                    bend_remaining -= 1

                x += vel_x
                y += vel_y

                # Begrenzen, damit der Stamm innerhalb einer plausiblen Auslenkung bleibt
                r_xy = math.sqrt(x * x + y * y)
                if r_xy > sway_amp:
                    scale = sway_amp / max(1e-9, r_xy)
                    x *= scale
                    y *= scale
                    vel_x *= 0.5
                    vel_y *= 0.5

            radius = _lerp(base_radius, top_radius, t)
            # Veredelungsstelle als lokale Verdickung
            radius *= 1.0 + graft_bulge * graft_w
            nid = next_id
            next_id += 1
            nodes[nid] = TreeNode(id=nid, position=(x, y, z), radius=radius)
            trunk_ids.append(nid)
            if i > 0:
                segments.append(TreeSegment(start=trunk_ids[i - 1], end=nid, depth=0))

            # Veredelungsstelle zusätzlich als kleine "Narbe" markieren
            if (not graft_stub_done) and (graft_w > 0.55) and (1 < i < trunk_segments - 2) and (z >= TRUNK_CLEARANCE_M):
                graft_stub_done = True
                # Narbe eher seitlich, leicht nach oben
                scar_dir = _v_norm((
                    graft_offset_dir[0] + rng.uniform(-0.4, 0.4),
                    graft_offset_dir[1] + rng.uniform(-0.4, 0.4),
                    rng.uniform(0.05, 0.35),
                ))
                # Keine dicken "Unteräste" am Stammfuß: Narbe nur als kleiner, kurzer Nub.
                scar_len = _clamp(width * rng.uniform(0.03, 0.06), 0.02, 0.08)
                scar_pos = _v_add((x, y, z), _v_mul(scar_dir, scar_len))
                scar_id = next_id
                next_id += 1
                scar_r = min(YOUNG_RADIUS_MAX_M, max(MIN_BRANCH_RADIUS_M, radius * rng.uniform(0.08, 0.14)))
                nodes[scar_id] = TreeNode(id=scar_id, position=scar_pos, radius=scar_r)
                segments.append(TreeSegment(start=nid, end=scar_id, depth=2))

            # Stub nach dem Erzeugen dieses Trunk-Nodes anlegen
            if make_stub:
                stub_pos = _v_add((x, y, z), _v_mul(stub_dir_local, stub_len_local))
                stub_id = next_id
                next_id += 1
                nodes[stub_id] = TreeNode(id=stub_id, position=stub_pos, radius=radius * rng.uniform(0.45, 0.65))
                segments.append(TreeSegment(start=nid, end=stub_id, depth=1))

        # Äste: Apfelbäume (Winter) haben wenige große Leitäste + Verzweigungen und einige kurze Triebe.
        # branching_factor steuert grob Komplexität (mehr/kräftiger/verzweigter).
        # Ziel: mehr Äste, aber weniger komplex (weniger Rekursion, mehr direkte Ansätze am Stamm).
        major_count = int(_clamp(16 + branching_factor * 4.6 + rng.uniform(-2.0, 2.5), 18.0, 32.0))
        spur_count = int(_clamp(8 + branching_factor * 2.6 + rng.uniform(-2.0, 3.5), 8.0, 22.0))

        # Einfache Vermeidung von unplausibler Ballung: Azimuth-Abstand pro Höhenband.
        used_angles_by_band: Dict[int, List[float]] = {}

        def pick_azimuth(h_t: float) -> float:
            band = int(h_t * 6)  # 0..5
            used = used_angles_by_band.setdefault(band, [])
            for _ in range(12):
                a = rng.uniform(0.0, math.tau)
                # dichter packen, um "Lücken" am Stamm zu reduzieren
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
            # Branch-/Trieb-Nodes: niemals dünner als 0,5 cm Durchmesser.
            nodes[nid] = TreeNode(id=nid, position=pos, radius=max(MIN_BRANCH_RADIUS_M, radius))
            return nid

        def add_segment(a: int, b: int, depth: int) -> None:
            segments.append(TreeSegment(start=a, end=b, depth=depth))

        def branch_profile(trunk_r: float, depth: int) -> Tuple[float, float]:
            # Depth 1: primäre Äste, Depth 2: sekundär.
            if depth <= 1:
                # Hauptäste dürfen deutlich kräftiger sein; der "Tropfen" wird über collar1_r abgefangen.
                r0 = trunk_r * rng.uniform(0.22, 0.40)
            else:
                r0 = trunk_r * rng.uniform(0.10, 0.20)
            r1 = r0 * rng.uniform(0.22, 0.42)
            return r0, r1

        # Äste nur im oberen Teil für große Leitäste, plus wenige kurze Sporne weiter unten.
        # Größte Äste sollen etwa ~1m über Boden beginnen (bei 3.5m -> t≈0.29),
        # darunter trotzdem einige Äste. Insgesamt mehr unten als oben.
        major_attach_min = int(trunk_segments * 0.18)
        # Bis nahe an die Spitze zulassen, sonst entsteht oben ein "astfreier" Stammbereich.
        major_attach_max = int(trunk_segments * 0.98)
        major_attach_min = _clamp(major_attach_min, 1, trunk_segments - 2)
        major_attach_max = _clamp(major_attach_max, major_attach_min + 1, trunk_segments - 1)

        # Astfreier Stammfuß: robusten Index finden (Rundung über int() kann sonst < 50cm erlauben)
        clear_i = 1
        for idx, nid in enumerate(trunk_ids):
            if nodes[nid].position[2] >= TRUNK_CLEARANCE_M:
                clear_i = idx
                break
        clear_i = int(_clamp(clear_i, 1, trunk_segments - 2))
        major_attach_min = max(int(major_attach_min), clear_i)

        spur_attach_min = int(trunk_segments * 0.12)
        spur_attach_max = int(trunk_segments * 0.90)
        spur_attach_min = _clamp(spur_attach_min, 1, trunk_segments - 2)
        spur_attach_max = _clamp(spur_attach_max, spur_attach_min + 1, trunk_segments - 1)
        spur_attach_min = max(int(spur_attach_min), clear_i)

        # Sicherheitsbudget gegen explodierende Rekursion (branching_factor skaliert moderat)
        max_nodes = int(_clamp(1200 + branching_factor * 240, 1200, 2200))
        min_branch_radius = max(MIN_BRANCH_RADIUS_M, base_radius * 0.06)
        min_branch_length = max(width * 0.12, 0.10)

        # Verhindert „dünn aber endlos lang“: maximale Schlankheit (Länge ~ Faktor * Radius).
        # Diese Bremse greift vor allem bei sehr dünnen Ästen nahe MIN_BRANCH_RADIUS_M.
        SLENDERNESS_MAIN = 115.0
        SLENDERNESS_SECONDARY = 95.0
        SLENDERNESS_SPUR = 70.0

        # Verhindert Ballungen am Stamm: nicht zu viele große Äste vom exakt gleichen Trunk-Node.
        trunk_attach_counts: Dict[int, int] = {}

        def pick_trunk_node(attach_i: int, *, limit: int, lo_i: int, hi_i: int) -> int:
            """Find a nearby trunk index that is not over-used yet.

            Respects [lo_i, hi_i] so trunk clearance cannot be violated by offsets.
            """

            lo = int(_clamp(lo_i, 1, trunk_segments - 2))
            hi = int(_clamp(hi_i, lo + 1, trunk_segments - 1))
            center = int(_clamp(attach_i, lo, hi))

            candidates = (0, 1, -1, 2, -2, 3, -3)
            for off in candidates:
                j = int(_clamp(center + off, lo, hi))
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
            """Einjähriges Holz: kurze Triebe (ca. 8–16cm), Abgang 45–100° zur Astachse."""

            nonlocal next_id
            if next_id + 2 >= max_nodes:
                return

            parent_pos = nodes[parent_node].position

            # Basis im lokalen Orthonormal-System
            up = (0.0, 0.0, 1.0)
            side = _v_norm((
                axis[1] * up[2] - axis[2] * up[1],
                axis[2] * up[0] - axis[0] * up[2],
                axis[0] * up[1] - axis[1] * up[0],
            ))
            if _v_len(side) < 1e-6:
                side = (1.0, 0.0, 0.0)
            side2 = _v_norm((
                axis[1] * side[2] - axis[2] * side[1],
                axis[2] * side[0] - axis[0] * side[2],
                axis[0] * side[1] - axis[1] * side[0],
            ))

            a = rng.uniform(0.0, math.tau)
            # Seitlicher Bias: eher links/rechts als nach oben/unten.
            out = _v_norm(_v_add(_v_mul(side, math.cos(a)), _v_mul(side2, math.sin(a) * 0.35)))

            # Winkel relativ zur Astachse: 45°..100° (nicht immer exakt 90°, auch leicht vor/zurück).
            # Konstruktion über Komponenten entlang/orthogonal zur Achse.
            theta = math.radians(rng.uniform(45.0, 100.0))
            d = _v_norm(_v_add(_v_mul(out, math.sin(theta)), _v_mul(axis, math.cos(theta))))

            # 2 Segmente für etwas Form, aber ohne Rekursion
            mid = _v_add(parent_pos, _v_mul(d, length * 0.55))
            tip = _v_add(parent_pos, _v_mul(d, length))
            r0 = _clamp(base_radius, YOUNG_RADIUS_MIN_M, YOUNG_RADIUS_MAX_M)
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
            """Rekursiver Ast: organisch meandernde Polyline + Schnitt-Ereignisse + Sub-Branches."""

            nonlocal next_id
            if next_id >= max_nodes:
                return [attach_node]

            attach_pos = nodes[attach_node].position
            parent_r = nodes[attach_node].radius
            attach_t = _clamp((attach_pos[2] / max(1e-6, height)), 0.0, 1.0)

            # Dicke/Profil: mit Alter etwas kräftiger, aber immer unterhalb parent
            r0, r_end = branch_profile(parent_r, depth=depth)
            age_scale = 1.0 + 0.06 * _clamp(age - 1, 0, 12)
            r0 = min(parent_r * 0.85, r0 * age_scale)
            r_end = r_end * (0.85 + 0.05 * age)

            # Sporne/Jungtriebe: niemals dornartig dünn.
            if is_spur or age <= 2:
                # Und: auch niemals wie "dicke Äste" wirken – gerade nahe am Stammfuß.
                r0 = _clamp(r0, YOUNG_RADIUS_MIN_M, YOUNG_RADIUS_MAX_M)
                r_end = _clamp(r_end, YOUNG_RADIUS_MIN_M, YOUNG_RADIUS_MAX_M)

            # Mindeststärke erzwingen
            r0 = max(min_branch_radius, r0)
            r0 = min(parent_r * 0.90, r0)
            r_end = max(min_branch_radius, min(r0 * 0.85, r_end))

            # Anti-„Dürrast“: begrenze Länge über Schlankheit (greift v.a. bei sehr dünnen Ästen).
            slender = SLENDERNESS_SPUR if is_spur else (SLENDERNESS_MAIN if depth <= 1 else SLENDERNESS_SECONDARY)
            # Verwende die kleinere Radius-Seite, damit dünne Enden keine langen Peitschen werden.
            max_len_by_slenderness = max(0.06, min(r0, r_end) * slender)
            if not is_spur:
                length = min(length, max(min_branch_length, max_len_by_slenderness))
            else:
                # Sporne dürfen kurz sein, aber nicht „Stacheln“; Länge dennoch begrenzen.
                length = min(length, max(0.08, max_len_by_slenderness))

            # winzige Zweige gar nicht erst erzeugen
            if (r0 < min_branch_radius) or (length < min_branch_length and (not is_spur)):
                return [attach_node]

            # Gerader Ansatz am Stamm
            collar1_len = _clamp(length * 0.05, width * 0.02, width * 0.06)
            collar2_len = _clamp(length * 0.16, width * 0.05, width * 0.18)
            collar1_r = r0 * rng.uniform(0.45, 0.62)
            collar2_r = r0 * rng.uniform(0.85, 0.98)

            collar1_r = max(min_branch_radius, collar1_r)
            collar2_r = max(min_branch_radius, collar2_r)

            collar1_pos = _v_add(attach_pos, _v_mul(direction, collar1_len))
            collar2_pos = _v_add(attach_pos, _v_mul(direction, collar2_len))

            c1 = add_node(collar1_pos, radius=collar1_r)
            c2 = add_node(collar2_pos, radius=collar2_r)
            add_segment(attach_node, c1, depth=depth)
            add_segment(c1, c2, depth=depth)

            remaining = max(0.0, length - collar2_len)
            # Trotz kürzerer Äste: genug Segmente für Haken/Knicke.
            steps_min = 7 if (not is_spur) else 4
            steps_max = 14 if (not is_spur) else 7
            # höhere Tiefe bekommt weniger Schritte
            steps_max = max(5, int(steps_max * (0.82 ** (depth - 1))))
            steps = int(_clamp(remaining / max(width * 0.075, 1e-6), steps_min, steps_max))
            step_len = remaining / max(1, steps)

            # Schnitt-Ereignisse: je älter, desto häufiger Richtungswechsel.
            prune_events = 0
            if not is_spur:
                # Kürzere Äste -> mehr sichtbare Kapp-/Haken-Ereignisse pro Meter.
                prune_events = int(_clamp((age - 2) * 0.55 + branching_factor * 0.20 + rng.uniform(-0.6, 1.3), 0, 3))
            event_indices: List[int] = []
            if prune_events > 0 and steps > 6:
                # Ereignisse nicht zu dicht (verhindert Stub-/Trieb-Cluster)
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

            # Einjähriges Holz: keine „Sammlungen“.
            # - Max. Anzahl pro Ast
            # - Mindestabstand entlang der Polyline (Index-Gap)
            shoot_count = 0
            last_shoot_step = -10_000
            shoot_budget = 0
            if (not is_spur) and depth <= 2:
                # grob: 1 Trieb pro ~14–20cm Astlänge, skaliert mit Alter (nicht unendlich).
                density = _lerp(0.85, 1.20, _clamp(age / 7.0, 0.0, 1.0))
                shoot_budget = int(_clamp((length / 0.18) * density, 0, 10))
            shoot_min_step_gap = 4
            # Pro Node maximal ein „Attachment“ (Trieb/Stub/Abzweig), um Ballungen zu vermeiden.
            attachments_per_node: Dict[int, int] = {}

            # Lokale Seitenvektoren für Abzweigungen
            def _orthonormal_basis(dirv: Vec3) -> Tuple[Vec3, Vec3]:
                up = (0.0, 0.0, 1.0)
                side = _v_norm((
                    dirv[1] * up[2] - dirv[2] * up[1],
                    dirv[2] * up[0] - dirv[0] * up[2],
                    dirv[0] * up[1] - dirv[1] * up[0],
                ))
                if _v_len(side) < 1e-6:
                    side = (1.0, 0.0, 0.0)
                side2 = _v_norm((
                    dirv[1] * side[2] - dirv[2] * side[1],
                    dirv[2] * side[0] - dirv[0] * side[2],
                    dirv[0] * side[1] - dirv[1] * side[0],
                ))
                return side, side2

            for si in range(steps):
                if next_id >= max_nodes:
                    break

                progress = (si + 1) / steps
                wobble = _lerp(0.04, 0.30, progress) * (1.0 if not is_spur else 0.75)
                # Größere Äste sollen häufiger nach unten wachsen ("abgesenkt" erzogen).
                down_bias = _lerp(0.03, -0.10, attach_t)
                if is_spur:
                    down_bias = _lerp(0.03, -0.04, attach_t)
                up_bias = down_bias * _lerp(0.65, 1.00, progress)

                noise = _v_norm((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), rng.uniform(-0.5, 0.9)))
                cand = _v_add(_v_mul(forward, 1.0 - wobble), _v_mul(noise, wobble))
                cand = (cand[0], cand[1], cand[2] + up_bias)
                cand = _v_norm(cand)

                # Richtungswechsel pro Schritt begrenzen
                blend = _lerp(0.12, 0.34, progress)
                cand = _v_norm(_v_add(_v_mul(forward, 1.0 - blend), _v_mul(cand, blend)))

                # nicht nach unten
                # Apfelbäume werden oft „abgesenkt“ erzogen: besonders oben mehr nach unten.
                min_down = _lerp(-0.35, -0.85, attach_t)
                if is_spur:
                    min_down = max(min_down, -0.35)
                if cand[2] < min_down:
                    cand = _v_norm((cand[0], cand[1], min_down))

                # Schnitt: neuer Trieb wächst aus anderer Richtung weiter
                if si in event_indices:
                    # kleiner abgeschnittener Stub
                    stub_len = _clamp(width * rng.uniform(0.03, 0.08), 0.02, 0.12)
                    stub_dir = _v_norm((forward[0] + rng.uniform(-0.25, 0.25), forward[1] + rng.uniform(-0.25, 0.25), rng.uniform(0.15, 0.55)))
                    stub_pos = _v_add(pos, _v_mul(stub_dir, stub_len))
                    stub_r = max(min_branch_radius, _lerp(r0, r_end, progress) * rng.uniform(0.55, 0.80))
                    # Stub-Länge ebenfalls über Schlankheit begrenzen.
                    stub_len = min(stub_len, max(0.03, stub_r * SLENDERNESS_SPUR))
                    stub_pos = _v_add(pos, _v_mul(stub_dir, stub_len))
                    stub_id = add_node(stub_pos, radius=stub_r)
                    add_segment(path_ids[-1], stub_id, depth=depth + 1)
                    attachments_per_node[path_ids[-1]] = attachments_per_node.get(path_ids[-1], 0) + 1

                    # neuer Leittrieb: deutlich anderer Winkel, aber glatt über 1 Schritt
                    side, side2 = _orthonormal_basis(forward)
                    a = rng.uniform(0.0, math.tau)
                    turn = rng.uniform(0.35, 0.75)
                    turn_vec = _v_norm(_v_add(_v_mul(side, math.cos(a)), _v_mul(side2, math.sin(a))))
                    new_dir = _v_norm(_v_add(_v_mul(forward, 1.0 - turn), _v_mul(turn_vec, turn)))
                    min_z = -0.55 if not is_spur else -0.25
                    new_dir = _v_norm((
                        new_dir[0],
                        new_dir[1],
                        max(min_z, new_dir[2] + rng.uniform(0.00, 0.25) - _lerp(0.05, 0.25, attach_t)),
                    ))
                    cand = _v_norm(_v_add(_v_mul(cand, 0.55), _v_mul(new_dir, 0.45)))

                forward = cand
                pos = _v_add(pos, _v_mul(forward, step_len))

                r = _lerp(r0, r_end, _clamp((collar2_len + remaining * progress) / max(length, 1e-6), 0.0, 1.0))
                nid = add_node(pos, radius=r)
                add_segment(path_ids[-1], nid, depth=depth)
                path_ids.append(nid)

                # Einjähriges Holz entlang mehrjähriger Äste, aber ohne Ballungen.
                if (
                    (not is_spur)
                    and depth <= 2
                    and shoot_count < shoot_budget
                    and si >= 2
                    and (si - last_shoot_step) >= shoot_min_step_gap
                    and all(abs(si - e) >= 2 for e in event_indices)
                    and (0.18 <= progress <= 0.92)
                    and attachments_per_node.get(nid, 0) == 0
                    and rng.random() < _lerp(0.07, 0.16, _clamp(age / 8.0, 0.0, 1.0))
                ):
                    axis = forward
                    shoot_len = rng.uniform(0.08, 0.16)
                    shoot_r = rng.uniform(YOUNG_RADIUS_MIN_M, YOUNG_RADIUS_MAX_M)
                    _one_year_shoot(nid, axis, base_radius=shoot_r, length=shoot_len, depth=depth + 2)
                    shoot_count += 1
                    last_shoot_step = si
                    attachments_per_node[nid] = 1

            # Sub-Branches rekursiv: bewusst nur "größere" Verzweigungen
            if depth < max_depth and (not is_spur) and age >= 3 and len(path_ids) >= 9 and next_id < max_nodes:
                # Anzahl größerer Verzweigungen (Apfelbaum: wenige, klare Struktur)
                base_children = int(_clamp((age - 3) * 0.30 + branching_factor * 0.20 + rng.uniform(-0.8, 1.0), 0, 3))
                # pro Tiefe deutlich weniger
                base_children = int(_clamp(base_children * (0.55 ** (depth - 1)), 0, 2))
                if base_children > 0:
                    candidate_indices = list(range(4, len(path_ids) - 3))
                    rng.shuffle(candidate_indices)
                    used = 0
                    for idx in candidate_indices:
                        if used >= base_children or next_id >= max_nodes:
                            break
                        frac = idx / max(1, len(path_ids) - 1)
                        # eher im äußeren Bereich verzweigen
                        if frac < 0.45 and rng.random() < 0.65:
                            continue

                        parent_node = path_ids[idx]
                        prev_id = path_ids[idx - 1]
                        next_id_local = path_ids[idx + 1]
                        axis = _v_norm(_v_sub(nodes[next_id_local].position, nodes[prev_id].position))
                        if _v_len(axis) < 1e-6:
                            continue

                        side, side2 = _orthonormal_basis(axis)
                        a = rng.uniform(0.0, math.tau)
                        out = _v_norm(_v_add(_v_mul(side, math.cos(a)), _v_mul(side2, math.sin(a))))
                        # stärker seitlich als "mitlaufend" für sichtbare Verzweigungen
                        child_dir = _v_norm(_v_add(_v_mul(out, 0.78), _v_mul(axis, 0.22)))
                        child_dir = _v_norm((child_dir[0], child_dir[1], max(-0.06, child_dir[2] + rng.uniform(0.05, 0.30))))

                        child_age = max(1, age - rng.randint(1, 3))
                        child_len = length * rng.uniform(0.50, 0.85) * ((child_age / max(1, age)) ** 0.70)
                        child_len = _clamp(child_len, width * 0.14, width * 1.00)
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

        # Maximale Verzweigungstiefe: bewusst klein halten (größere Äste statt Twig-Spray)
        max_depth = 2

        # Untere Gerüstäste: kräftige Leitäste im unteren/mittleren Bereich, um den
        # Durchmesser (width) besser zu treffen und unten mehr Struktur zu haben.
        scaffold_count = int(_clamp(2 + branching_factor * 0.4 + rng.uniform(-0.2, 1.2), 2, 4))
        for _ in range(scaffold_count):
            # Schwerpunkt um ~1m: bei 3.5m ist t≈0.29; plus einige darunter.
            u = rng.random() ** 0.80
            attach_t = _lerp(max(0.14, trunk_clear_t), 0.32, u)
            attach_i_raw = int(_clamp(attach_t * trunk_segments, major_attach_min, major_attach_max))
            attach_i = pick_trunk_node(attach_i_raw, limit=2, lo_i=major_attach_min, hi_i=major_attach_max)
            attach_node = trunk_ids[attach_i]
            attach_t = attach_i / trunk_segments

            az = pick_azimuth(attach_t)
            # Gerüstäste eher horizontal bis leicht hängend.
            angle_from_vertical = rng.uniform(math.radians(80), math.radians(125))
            direction = _dir_from_angles(az, angle_from_vertical)
            direction = _v_norm((direction[0], direction[1], direction[2] - rng.uniform(0.18, 0.35)))

            max_len = crown_radius_at(attach_t) * rng.uniform(0.95, 1.18)
            length = _clamp(max_len, crown_radius_top * 0.60, crown_radius_base * 1.12)
            age = int(_clamp(5 + branching_factor * 1.2 + rng.uniform(-1.0, 2.5), 4, 10))
            _grow_branch(
                attach_node=attach_node,
                direction=direction,
                length=length,
                depth=1,
                age=age,
                max_depth=max_depth,
                is_spur=False,
            )

        # Primäre Unteräste: wenige, kräftige und längere Äste, die den unteren Kronenradius
        # stark prägen (0,5–1,1m über Boden bei height≈3,5m). Diese sollen simpel bleiben:
        # keine zusätzliche Rekursion -> max_depth=1.
        primary_lower_count = int(_clamp(3 + branching_factor * 0.3 + rng.uniform(-0.5, 1.5), 3, 5))
        for _ in range(primary_lower_count):
            # t≈0.14..0.32 entspricht grob 0.5..1.1m bei 3.5m
            u = rng.random() ** 0.75
            attach_t = _lerp(max(0.14, trunk_clear_t), 0.32, u)
            attach_i_raw = int(_clamp(attach_t * trunk_segments, major_attach_min, major_attach_max))
            attach_i = pick_trunk_node(attach_i_raw, limit=2, lo_i=major_attach_min, hi_i=major_attach_max)
            attach_node = trunk_ids[attach_i]
            attach_t = attach_i / trunk_segments

            az = pick_azimuth(attach_t)
            # Unteräste eher horizontal bis deutlich hängend
            angle_from_vertical = rng.uniform(math.radians(82), math.radians(132))
            direction = _dir_from_angles(az, angle_from_vertical)
            direction = _v_norm((direction[0], direction[1], direction[2] - rng.uniform(0.22, 0.45)))

            # Länger als normale Hauptäste, aber geklemmt, damit width nicht "explodiert".
            max_len = crown_radius_at(attach_t) * rng.uniform(1.10, 1.45)
            length = _clamp(max_len, crown_radius_top * 0.70, crown_radius_base * 1.28)

            # Kräftig, aber nicht zu "alt" damit es nicht zu viele Haken bekommt
            age = int(_clamp(4 + branching_factor * 0.9 + rng.uniform(-1.0, 1.5), 3, 8))
            _grow_branch(
                attach_node=attach_node,
                direction=direction,
                length=length,
                depth=1,
                age=age,
                max_depth=1,
                is_spur=False,
            )

        # Hauptäste: bewusst über Höhenbänder verteilt (weniger große "Lücken").
        major_attach_ts: List[float] = []
        bins = int(_clamp(7 + branching_factor * 0.8, 7, 10))
        t_lo, t_hi = max(0.18, trunk_clear_t), 0.92
        for b in range(bins):
            band_t0 = _lerp(t_lo, t_hi, b / bins)
            band_t1 = _lerp(t_lo, t_hi, (b + 1) / bins)
            # unten mehr, oben weniger
            per_band = int(round(_lerp(3.0, 1.0, b / max(1, bins - 1))))
            if b <= 2 and rng.random() < 0.50:
                per_band += 1
            for _ in range(per_band):
                major_attach_ts.append(rng.uniform(band_t0, band_t1))
        while len(major_attach_ts) < major_count:
            u = rng.random() ** 0.70
            major_attach_ts.append(_lerp(0.16, 0.84, u))
        rng.shuffle(major_attach_ts)

        for attach_t in major_attach_ts[:major_count]:
            attach_i_raw = int(_clamp(attach_t * trunk_segments, major_attach_min, major_attach_max))
            attach_i = pick_trunk_node(attach_i_raw, limit=2, lo_i=major_attach_min, hi_i=major_attach_max)
            attach_node = trunk_ids[attach_i]
            attach_t = attach_i / trunk_segments

            az = pick_azimuth(attach_t)
            # Oben stärker nach unten erzogen, unten eher horizontal.
            max_ang = _lerp(math.radians(110), math.radians(135), attach_t)
            angle_from_vertical = rng.uniform(math.radians(70), max_ang)
            direction = _dir_from_angles(az, angle_from_vertical)
            droop = _lerp(0.18, 0.70, attach_t)
            direction = _v_norm((direction[0], direction[1], direction[2] - droop))

            # Länge: skaliert mit crown radius an der Ansatzhöhe (width ist Durchmesser!).
            # Zurück zu längeren Ästen: Ziel ist ~width unten und ~0.5*width oben, ohne zu "explodieren".
            max_len = crown_radius_at(attach_t) * rng.uniform(0.78, 1.05)
            length = _clamp(max_len, crown_radius_top * 0.60, crown_radius_base * 1.05)

            # mehr Äste, aber weniger "Komplexitätsdruck" über Alter
            age = int(_clamp(2 + branching_factor * 1.2 + rng.uniform(-1.5, 2.0), 2, 7))
            _grow_branch(
                attach_node=attach_node,
                direction=direction,
                length=length,
                depth=1,
                age=age,
                max_depth=max_depth,
                is_spur=False,
            )

        # Oben fehlen oft Äste: zusätzliche Top-Äste im oberen Drittel.
        # Ziel: in der Spitze sichtbar dichter (wie bei realen Obstbäumen im Winter).
        top_count = int(_clamp(14 + branching_factor * 2.6 + rng.uniform(-1.0, 5.0), 14, 30))
        for _ in range(top_count):
            u = rng.random() ** 0.95
            attach_t = _lerp(0.60, 0.96, u)
            attach_i_raw = int(_clamp(attach_t * trunk_segments, major_attach_min, major_attach_max))
            # In der Spitze darf etwas dichter am selben Node hängen, ohne unten zu beeinflussen.
            attach_i = pick_trunk_node(attach_i_raw, limit=3, lo_i=major_attach_min, hi_i=major_attach_max)
            attach_node = trunk_ids[attach_i]
            attach_t = attach_i / trunk_segments

            az = pick_azimuth(attach_t)
            # Manche Triebe gehen oben auch leicht nach oben/über die Spitze hinaus.
            angle_from_vertical = rng.uniform(math.radians(60), math.radians(145))
            direction = _dir_from_angles(az, angle_from_vertical)
            # oben oft abgesenkt, aber nicht immer: ein Teil darf neutral/leicht aufwärts.
            if rng.random() < 0.22:
                lift = rng.uniform(-0.10, 0.10)
                direction = _v_norm((direction[0], direction[1], direction[2] + lift))
            else:
                direction = _v_norm((direction[0], direction[1], direction[2] - rng.uniform(0.35, 0.80)))

            max_len = crown_radius_at(attach_t) * rng.uniform(0.35, 0.60)
            length = _clamp(max_len, crown_radius_top * 0.25, crown_radius_top * 0.85)
            age = int(_clamp(2 + rng.uniform(0.0, 3.0), 2, 5))
            _grow_branch(
                attach_node=attach_node,
                direction=direction,
                length=length,
                depth=1,
                age=age,
                max_depth=1,
                is_spur=False,
            )

        # Apex-Äste: direkt an/nahe der Spitze zusätzliche Triebe, die auch über Stammhöhe gehen können.
        apex_count = int(_clamp(2 + branching_factor * 0.7 + rng.uniform(-0.5, 1.5), 2, 6))
        for _ in range(apex_count):
            u = rng.random() ** 0.85
            attach_t = _lerp(0.88, 0.995, u)
            attach_i_raw = int(_clamp(attach_t * trunk_segments, major_attach_min, trunk_segments - 1))
            attach_i = pick_trunk_node(attach_i_raw, limit=3, lo_i=major_attach_min, hi_i=trunk_segments - 1)
            attach_node = trunk_ids[attach_i]
            attach_t = attach_i / trunk_segments

            az = pick_azimuth(attach_t)
            # eher aufwärts/seitlich
            angle_from_vertical = rng.uniform(math.radians(25), math.radians(85))
            direction = _dir_from_angles(az, angle_from_vertical)
            # kleines seitliches "Ausbrechen" damit es nicht wie zweite Spitze aussieht
            direction = _v_norm((direction[0] + rng.uniform(-0.12, 0.12), direction[1] + rng.uniform(-0.12, 0.12), direction[2] + rng.uniform(0.05, 0.25)))

            # Länge bewusst so, dass die Spitze teilweise überragt
            max_len = crown_radius_top * rng.uniform(0.55, 1.05)
            length = _clamp(max_len, 0.14, crown_radius_top * 1.35)
            age = int(_clamp(2 + rng.uniform(0.0, 2.0), 2, 4))
            _grow_branch(
                attach_node=attach_node,
                direction=direction,
                length=length,
                depth=1,
                age=age,
                max_depth=1,
                is_spur=False,
            )

        # Kurze Sporne (kaum Verzweigung)
        for _ in range(spur_count):
            u = rng.random() ** 0.85
            attach_i_raw = int(spur_attach_min + u * (spur_attach_max - spur_attach_min))
            attach_i = pick_trunk_node(attach_i_raw, limit=4, lo_i=spur_attach_min, hi_i=spur_attach_max)
            attach_node = trunk_ids[attach_i]
            attach_t = attach_i / trunk_segments

            az = pick_azimuth(attach_t)
            angle_from_vertical = rng.uniform(math.radians(65), math.radians(115))
            direction = _dir_from_angles(az, angle_from_vertical)
            direction = _v_norm((direction[0], direction[1], max(-0.40, direction[2] - _lerp(0.05, 0.25, attach_t))))

            # Sporne = zurückgeschnittene/junge Triebe, nicht dornig: kurz, aber sichtbar dick.
            length = _clamp(crown_radius_at(attach_t) * rng.uniform(0.16, 0.35), 0.10, 0.32)
            age = int(_clamp(1 + rng.uniform(0.5, 3.0), 1, 4))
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
        """Visualize the generated tree structure.

        Wenn `bpy` verfügbar ist (Script läuft in Blender), wird ein Mesh mit Skin-Modifier
        erzeugt. Außerhalb von Blender: kein Rendering, aber die Struktur kann weiterhin als JSON gespeichert werden.
        """

        if not _HAS_BPY:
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

        # Skin modifier für "Rohr"-Geometrie aus Linien.
        skin = obj.modifiers.new(name="Skin", type='SKIN')
        _ = skin

        # Radii setzen: Skin speichert pro Vertex ein 2D-Radius (x/y).
        # Zugriff erst nach Modifier-Erstellung.
        if obj.data.skin_vertices:
            layer = obj.data.skin_vertices[0].data
            for i, r in enumerate(radii):
                layer[i].radius = (r, r)

        subsurf = obj.modifiers.new(name="Subsurf", type='SUBSURF')
        subsurf.levels = 1
        subsurf.render_levels = 2

        # Smooth shading
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        try:
            bpy.ops.object.shade_smooth()
        except Exception:
            pass

        return obj.name

    def save_tree(self, tree: Tree, filename: str) -> None:
        """Save the generated tree structure to a JSON file."""
        os.makedirs(os.path.dirname(os.path.abspath(filename)) or ".", exist_ok=True)
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(tree.to_dict(), f, indent=2)

    def save_stl(self, tree: Tree, filename: str, *, object_name: str = "ProceduralAppleTree") -> None:
        """Save the generated tree structure as an STL file.

        Hinweis: STL-Export ist nur möglich, wenn das Script in Blender läuft (`bpy` verfügbar).
        """

        if not _HAS_BPY:
            raise RuntimeError(
                "STL-Export benötigt Blender (`bpy`). Starte z.B.: blender --background --python generate_trees.py -- --stl out.stl"
            )

        assert bpy is not None
        os.makedirs(os.path.dirname(os.path.abspath(filename)) or ".", exist_ok=True)

        # STL-Exporter ist je nach Blender-Version/Add-on unterschiedlich benannt.
        # Versuche, das STL Add-on zu aktivieren, falls Operator fehlt.
        def _ensure_stl_exporter() -> None:
            try:
                if hasattr(bpy.ops.wm, "stl_export") or hasattr(bpy.ops.export_mesh, "stl"):
                    return
                # Add-on aktivieren (falls vorhanden)
                bpy.ops.preferences.addon_enable(module="io_mesh_stl")
            except Exception:
                # Ignorieren; wir prüfen danach nochmal auf Operatoren.
                pass

        _ensure_stl_exporter()

        # Falls noch nicht visualisiert, erst erzeugen
        obj = bpy.data.objects.get(object_name)
        if obj is None:
            created = self.visualize_tree(tree, name=object_name)
            if created is None:
                raise RuntimeError("Konnte Objekt in Blender nicht erzeugen.")
            obj = bpy.data.objects.get(created)
        if obj is None:
            raise RuntimeError("Baum-Objekt nicht gefunden.")

        # Nur dieses Objekt selektieren
        for o in bpy.context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj

        # Modifier anwenden für Export (robuster für STL)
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


def _parse_script_args() -> List[str]:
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
    
    
def main():
    parser = argparse.ArgumentParser(description="Procedural Apple Tree Generator (v1: spiky)")
    parser.add_argument("--height", type=float, default=3.5)
    parser.add_argument("--width", type=float, default=1.0)
    parser.add_argument("--thickness", type=float, default=0.10)
    parser.add_argument("--branching-factor", type=float, default=3.0)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--json", type=str, default="generated_tree.json")
    parser.add_argument("--stl", action="store_true", default=None)
    parser.add_argument("--no-blender", action="store_true", help="Skip visualize/export steps requiring bpy")

    # Blender übergibt eigene Args; alles nach "--" ist für uns.
    args = parser.parse_args(_parse_script_args())

    tree_gen = TreeGenerator(seed=args.seed)
    tree = tree_gen.generate_tree(
        height=args.height,
        width=args.width,
        thickness=args.thickness,
        branching_factor=args.branching_factor,
    )

    if args.json:
        tree_gen.save_tree(tree, args.json)

    if not args.no_blender and _HAS_BPY:
        tree_gen.visualize_tree(tree)
        if args.stl:
            tree_gen.save_stl(tree, args.json.replace(".json", ".stl") if args.json else "generated_tree.stl")
    elif args.stl:
        raise RuntimeError("--stl wurde angegeben, aber Blender/bpy ist nicht verfügbar (oder --no-blender gesetzt).")


if __name__ == "__main__":
    main()
