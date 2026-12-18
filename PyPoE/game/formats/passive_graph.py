"""Read the passive tree layout shared by both games."""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from struct import Struct, error
from typing import Generic, TypeVar

from PyPoE.game.formats.common import AbstractFileReadOnly, ReadBuffer
from PyPoE.game.formats.dat import Table

PSG_COL = "PassiveSkillGraphId"
Ref = TypeVar("Ref")
_COUNT = Struct("<I")
_ROOT = Struct("<II")
_GROUP = Struct("<ffIIbI")
_NODE = Struct("<IIII")
_EDGE = Struct("<Ii")


@dataclass(slots=True)
class GraphGroup(Generic[Ref]):
    x: float
    y: float
    id: int
    flag: int
    nodes: list[GraphGroupNode[Ref]] = field(default_factory=list)


@dataclass(slots=True)
class GraphGroupNode(Generic[Ref]):
    parent: GraphGroup[Ref] = field(repr=False)
    passive_skill: Ref
    radius: int
    position: int
    connections: list[Ref]
    splines: list[int]


class PSGFile(AbstractFileReadOnly[None], Generic[Ref]):
    """Use integer graph IDs by default. Supply a PassiveSkills table for row references."""

    def __init__(self, table: Table | None = None):
        self.unk = (0, 0)
        self.skills_per_orbit: tuple[int, ...] = ()
        self.root_passives: list[Ref] = []
        self.groups: list[GraphGroup[Ref]] = []
        self.table = table

    @property
    def is_read(self) -> bool:
        return bool(self.groups)

    def _read(self, buffer: ReadBuffer, *_args: object, **_kwargs: object) -> None:
        data = buffer.read()
        offset = 0

        def take(layout: Struct):
            nonlocal offset
            values = layout.unpack_from(data, offset)
            offset += layout.size
            return values

        index = None
        if self.table is not None:
            self.table.ensure_index(PSG_COL)
            index = self.table.index[PSG_COL]

        def resolve(key):
            return key if index is None else index[key]

        major, minor, orbits = take(Struct("<BBB"))
        orbit_sizes = take(Struct(f"<{orbits}B"))
        (root_count,) = take(_COUNT)
        if root_count > 1000:
            msg = f"root_length is unrealistically large at {root_count}"
            raise ValueError(msg)
        roots = []
        for _ in range(root_count):
            key, curvature = take(_ROOT)
            if curvature:
                msg = f"Unknown extra value {curvature} set for root passive {key} at offset {offset - _ROOT.size}"
                raise ValueError(msg)
            roots.append(resolve(key))

        groups = []
        (group_count,) = take(_COUNT)
        for group_id in range(group_count):
            x, y, flag, _, _, size = take(_GROUP)
            group: GraphGroup[Ref] = GraphGroup(x, y, group_id, flag)
            for _ in range(size):
                key, radius, position, count = take(_NODE)
                node = GraphGroupNode(group, resolve(key), radius, position, [], [])
                if count > 1000:
                    if offset + _EDGE.size * count > len(data):
                        msg = f"Truncated connections for passive {key}"
                        raise error(msg)
                    warnings.warn(f"Skipping {count} connections for passive {key}")
                    offset += _EDGE.size * count
                else:
                    for _ in range(count):
                        target, curve = take(_EDGE)
                        node.connections.append(resolve(target))
                        node.splines.append(curve)
                group.nodes.append(node)
            groups.append(group)
        self.unk = major, minor
        self.skills_per_orbit = orbit_sizes
        self.root_passives = roots
        self.groups = groups
