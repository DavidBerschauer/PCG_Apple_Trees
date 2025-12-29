from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Optional

from ..decorations import Instance, TreeDecorations
from ..model import Tree
from ..vector_math import v_norm
from .base import DetailFeature
from .scatter import clamp_scale, iter_tips, scatter_around_axis


@dataclass(frozen=True)
class LeavesFeature(DetailFeature):
    """Erzeugt Blatt-Instanzen (heuristisch) an Ast-Enden.

    Das ist bewusst simpel und post-process:
    - Uses 'tips' (degree=1 nodes) als primäre Anker
    - setzt mehrere Blätter pro Tip mit Jitter

    Später kann man das auf Knospen/Spur-Holz/Alter ausweiten.
    """

    leaves_per_tip: int = 6
    max_tips: int = 600
    min_z: float = 0.65  # oberhalb Stammfreiheit
    jitter_m: float = 0.06
    scale_min: float = 0.015
    scale_max: float = 0.045
    kind: str = "leaf"

    def apply(self, tree: Tree, *, seed: Optional[int] = None) -> TreeDecorations:
        rng = random.Random(seed)
        tips = list(iter_tips(tree, min_z=self.min_z))
        # Unterteile/kappt optional die Tip-Anzahl
        if len(tips) > self.max_tips:
            rng.shuffle(tips)
            tips = tips[: self.max_tips]

        out = TreeDecorations.empty()
        for t in tips:
            for _ in range(max(0, int(self.leaves_per_tip))):
                # Place mostly on the branch surface (Skin radius) instead of free 3D jitter.
                pos = scatter_around_axis(
                    rng,
                    t.position,
                    axis=t.direction,
                    radius=t.radius,
                    radial_jitter=self.jitter_m,
                    axial_jitter=self.jitter_m * 0.35,
                    surface_offset=max(0.002, t.radius * 0.35),
                )
                # leichte Random-Richtung um die Astachse
                d = v_norm(
                    (
                        t.direction[0] + rng.uniform(-0.35, 0.35),
                        t.direction[1] + rng.uniform(-0.35, 0.35),
                        t.direction[2] + rng.uniform(-0.35, 0.35),
                    )
                )
                s = clamp_scale(rng.uniform(self.scale_min, self.scale_max), self.scale_min, self.scale_max)
                out.add(Instance(kind=self.kind, position=pos, direction=d, scale=float(s)))

        return out
