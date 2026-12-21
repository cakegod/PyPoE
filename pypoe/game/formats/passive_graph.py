"""Read the passive tree layout shared by both games."""

import warnings
from dataclasses import dataclass, field
from struct import Struct, error
from typing import TYPE_CHECKING, cast, final, override

from pypoe.game.storage.common import AbstractFileReadOnly, ReadBuffer

if TYPE_CHECKING:
    from collections.abc import Iterator

    from pypoe.game.formats.dat import IndexMap, Table

PSG_COL = "PassiveSkillGraphId"

_HEADER = Struct("<BBB")
_COUNT = Struct("<I")
_ROOT = Struct("<II")
_GROUP = Struct("<ffI5xI")
_NODE = Struct("<IIII")
_EDGE = Struct("<Ii")
_MAX_ITEMS = 1000


@final
@dataclass(slots=True)
class GraphGroup[Ref]:
    x: float
    y: float
    id: int
    flag: int
    nodes: list[GraphGroupNode[Ref]] = field(default_factory=list)


@final
@dataclass(slots=True)
class GraphGroupNode[Ref]:
    parent: GraphGroup[Ref] = field(repr=False)
    passive_skill: Ref
    radius: int
    position: int
    connections: list[Ref]
    splines: list[int]


@dataclass(frozen=True, slots=True)
class _GraphData[Ref]:
    unk: tuple[int, int]
    skills_per_orbit: tuple[int, ...]
    root_passives: list[Ref | int]
    groups: list[GraphGroup[Ref | int]]


class _GraphReader[Ref]:
    """Decode a passive graph buffer while keeping parsing state local."""

    data: memoryview
    index: IndexMap | None
    offset: int

    def __init__(self, data: bytes, index: IndexMap | None) -> None:
        self.data = memoryview(data)
        self.index = index
        self.offset = 0

    def integers(self, layout: Struct) -> tuple[int, ...]:
        values: tuple[int, ...] = layout.unpack_from(self.data, self.offset)
        self.offset += layout.size
        return values

    def resolve(self, key: int) -> Ref | int:
        if self.index is None:
            return key
        return cast("Ref", self.index[key])

    def read(self) -> _GraphData[Ref]:
        major, minor, orbits = self.integers(_HEADER)
        orbit_sizes = self.integers(Struct(f"<{orbits}B"))
        roots = self._read_roots()
        groups = self._read_groups()
        return _GraphData(
            unk=(major, minor),
            skills_per_orbit=orbit_sizes,
            root_passives=roots,
            groups=groups,
        )

    def _read_roots(self) -> list[Ref | int]:
        (root_count,) = self.integers(_COUNT)
        if root_count > _MAX_ITEMS:
            raise ValueError(f"root_length is unrealistically large at {root_count}")
        roots: list[Ref | int] = []
        for _ in range(root_count):
            key, curvature_value = self.integers(_ROOT)
            if curvature_value:
                raise ValueError(
                    f"Unknown extra value {curvature_value} set for root passive {key} at offset {self.offset - _ROOT.size}"
                )
            roots.append(self.resolve(key))
        return roots

    def _read_groups(self) -> list[GraphGroup[Ref | int]]:
        (group_count,) = self.integers(_COUNT)
        return [self._read_group(group_id) for group_id in range(group_count)]

    def _read_group(self, group_id: int) -> GraphGroup[Ref | int]:
        header: tuple[float, float, int, int] = _GROUP.unpack_from(self.data, self.offset)
        self.offset += _GROUP.size
        x, y, flag, size = header
        group: GraphGroup[Ref | int] = GraphGroup(x, y, group_id, flag)
        for _ in range(size):
            group.nodes.append(self._read_node(group))
        return group

    def _read_node(self, group: GraphGroup[Ref | int]) -> GraphGroupNode[Ref | int]:
        key, radius, position, count = self.integers(_NODE)
        node: GraphGroupNode[Ref | int] = GraphGroupNode(
            group, self.resolve(key), radius, position, [], []
        )
        end = self.offset + _EDGE.size * count
        if end > len(self.data):
            raise error(f"Truncated connections for passive {key}")
        if count > _MAX_ITEMS:
            warnings.warn(f"Skipping {count} connections for passive {key}", stacklevel=2)
        elif count:
            edges: Iterator[tuple[int, int]] = _EDGE.iter_unpack(self.data[self.offset : end])
            for target, curve in edges:
                node.connections.append(self.resolve(target))
                node.splines.append(curve)
        self.offset = end
        return node


class PSGFile[Ref](AbstractFileReadOnly[None]):
    """Use integer graph IDs by default. Supply a PassiveSkills table for row references."""

    unk: tuple[int, int]
    table: Table | None

    def __init__(self, table: Table | None = None) -> None:
        self.unk = (0, 0)
        self.skills_per_orbit: tuple[int, ...] = ()
        self.root_passives: list[Ref | int] = []
        self.groups: list[GraphGroup[Ref | int]] = []
        self.table = table

    @property
    def is_read(self) -> bool:
        return bool(self.groups)

    @override
    def _read(self, buffer: ReadBuffer, *args: object, **kwargs: object) -> None:
        del args, kwargs
        data = buffer.read()
        index = None
        if self.table is not None:
            self.table.ensure_index(PSG_COL)
            index = self.table.index[PSG_COL]
        parsed = _GraphReader[Ref](data, index).read()
        self.unk = parsed.unk
        self.skills_per_orbit = parsed.skills_per_orbit
        self.root_passives = parsed.root_passives
        self.groups = parsed.groups
