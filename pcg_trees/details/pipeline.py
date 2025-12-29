from __future__ import annotations

from typing import Iterable, Optional, Sequence

from ..decorations import TreeDecorations
from ..model import Tree
from .base import DetailFeature


def apply_features(
    tree: Tree,
    features: Sequence[DetailFeature],
    *,
    seed: Optional[int] = None,
) -> TreeDecorations:
    """Wendet mehrere Detail-Features nacheinander an.

    `seed` wird pro Feature deterministisch abgeleitet, damit die Reihenfolge
    stabil bleibt (aber trotzdem reproduzierbar ist).
    """

    out = TreeDecorations.empty()
    base = 0 if seed is None else int(seed)

    for i, f in enumerate(features):
        # per-feature seed: einfache Ableitung
        f_seed = None if seed is None else (base + 10_000 * (i + 1))
        out = out.merged(f.apply(tree, seed=f_seed))

    return out
