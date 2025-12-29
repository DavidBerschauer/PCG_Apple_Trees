from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, List, Mapping, MutableMapping, Sequence

from .vector_math import Vec3


@dataclass(frozen=True)
class Instance:
    """Eine generische Instanz (Blatt, Blüte, Apfel, ...).

    Diese Struktur ist absichtlich render-/engine-agnostisch: Blender (oder andere)
    können daraus später Geometrie/Instancing bauen.
    """

    kind: str
    position: Vec3
    direction: Vec3
    scale: float

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TreeDecorations:
    """Sammlung von Instanzen, gruppiert nach `kind`."""

    instances_by_kind: MutableMapping[str, List[Instance]]

    @staticmethod
    def empty() -> "TreeDecorations":
        return TreeDecorations(instances_by_kind={})

    def add(self, inst: Instance) -> None:
        self.instances_by_kind.setdefault(inst.kind, []).append(inst)

    def extend(self, kind: str, inst: Sequence[Instance]) -> None:
        self.instances_by_kind.setdefault(kind, []).extend(inst)

    def merged(self, other: "TreeDecorations") -> "TreeDecorations":
        out = TreeDecorations.empty()
        for k, v in self.instances_by_kind.items():
            out.instances_by_kind[k] = list(v)
        for k, v in other.instances_by_kind.items():
            out.instances_by_kind.setdefault(k, []).extend(v)
        return out

    def to_dict(self) -> dict:
        return {
            "instances": {
                k: [i.to_dict() for i in v] for k, v in self.instances_by_kind.items()
            }
        }

    @staticmethod
    def from_mapping(mapping: Mapping[str, Sequence[Instance]]) -> "TreeDecorations":
        td = TreeDecorations.empty()
        for k, v in mapping.items():
            td.instances_by_kind[k] = list(v)
        return td
