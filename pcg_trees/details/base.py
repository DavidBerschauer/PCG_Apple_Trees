from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from ..decorations import TreeDecorations
from ..model import Tree


class DetailFeature(ABC):
    """Basis-Klasse für post-process Detail Features.

    Ein Feature darf:
    - aus der bestehenden Baumstruktur Platzierungen (Instanzen) ableiten
    - optional vorhandene Decorations erweitern

    Es soll *nicht* die Aststruktur verändern.
    """

    @abstractmethod
    def apply(self, tree: Tree, *, seed: Optional[int] = None) -> TreeDecorations:
        raise NotImplementedError
