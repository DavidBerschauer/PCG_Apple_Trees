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
class BlossomsFeature(DetailFeature):
    """Erzeugt Blüten-Instanzen (heuristisch) an Ast-Enden.

    Typisch: deutlich weniger als Blätter. Auch hier rein post-process.
    """

    blossoms_per_tip: int = 2
    max_tips: int = 350
    min_z: float = 0.70
    jitter_m: float = 0.04
    scale_min: float = 0.010
    scale_max: float = 0.030
    kind: str = "blossom"

    def apply(self, tree: Tree, *, seed: Optional[int] = None) -> TreeDecorations:
        rng = random.Random(seed)
        tips = list(iter_tips(tree, min_z=self.min_z))
        if len(tips) > self.max_tips:
            rng.shuffle(tips)
            tips = tips[: self.max_tips]

        out = TreeDecorations.empty()
        for t in tips:
            for _ in range(max(0, int(self.blossoms_per_tip))):
                pos = scatter_around_axis(
                    rng,
                    t.position,
                    axis=t.direction,
                    radius=t.radius,
                    radial_jitter=self.jitter_m,
                    axial_jitter=self.jitter_m * 0.25,
                    surface_offset=max(0.001, t.radius * 0.25),
                )
                d = v_norm(
                    (
                        t.direction[0] + rng.uniform(-0.25, 0.25),
                        t.direction[1] + rng.uniform(-0.25, 0.25),
                        t.direction[2] + rng.uniform(-0.25, 0.25),
                    )
                )
                s = clamp_scale(rng.uniform(self.scale_min, self.scale_max), self.scale_min, self.scale_max)
                out.add(Instance(kind=self.kind, position=pos, direction=d, scale=float(s)))

        return out
