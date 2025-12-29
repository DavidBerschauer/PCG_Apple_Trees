"""PCG_Trees – prozeduraler Apfelbaum-Generator.

Dieses Paket enthält die Logik aus dem ursprünglichen `generate_trees.py`,
aufgeteilt in Submodule (Vektormath, Datamodelle, Generator, Blender-IO, CLI).

Der öffentliche Einstiegspunkt ist `TreeGenerator`.
"""

from .model import Tree, TreeNode, TreeSegment
from .decorations import Instance, TreeDecorations
from .generator import TreeGenerator
from .details import (
    DetailFeature,
    apply_features,
    LeavesFeature,
    BlossomsFeature,
    ApplesFeature,
)

__all__ = [
    "Tree",
    "TreeNode",
    "TreeSegment",
    "Instance",
    "TreeDecorations",
    "TreeGenerator",
    "DetailFeature",
    "apply_features",
    "LeavesFeature",
    "BlossomsFeature",
    "ApplesFeature",
]
