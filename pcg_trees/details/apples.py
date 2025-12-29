from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ..decorations import TreeDecorations
from ..model import Tree
from .base import DetailFeature


@dataclass(frozen=True)
class ApplesFeature(DetailFeature):
    """Platzhalter für Äpfel.

    Idee: später z.B. auf Sporne/kurze Triebe (oder bestimmte Radien/Alter-Heuristiken)
    platzieren. Aktuell: gibt leer zurück (API-Stabilität / Pipeline-Slot).
    """

    kind: str = "apple"

    def apply(self, tree: Tree, *, seed: Optional[int] = None) -> TreeDecorations:
        _ = (tree, seed)
        return TreeDecorations.empty()
