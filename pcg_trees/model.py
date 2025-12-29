from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, List, Tuple

from .vector_math import Vec3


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
