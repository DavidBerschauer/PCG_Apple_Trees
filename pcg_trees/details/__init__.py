"""Detail-Features (Blätter, Blüten, später Äpfel).

Ziel: Details als separaten Schritt *nach* der Aststruktur zu erzeugen.
Die Features erzeugen generische `Instance`s, die Blender/Renderer dann instanzieren.
"""

from .base import DetailFeature
from .pipeline import apply_features
from .leaves import LeavesFeature
from .blossoms import BlossomsFeature
from .apples import ApplesFeature

__all__ = [
    "DetailFeature",
    "apply_features",
    "LeavesFeature",
    "BlossomsFeature",
    "ApplesFeature",
]
