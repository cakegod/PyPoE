"""Read the passive tree layout shared by both games."""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from struct import Struct, error
from typing import TYPE_CHECKING, Generic, TypeVar, cast, final

from typing_extensions import override

from pypoe.game.storage.common import AbstractFileReadOnly, ReadBuffer

if TYPE_CHECKING:
    from pypoe.game.formats.dat import IndexMap, Table

PSG_COL = "PassiveSkillGraphId"
Ref = TypeVar("Ref")
_COUNT = Struct("<I")
_ROOT = Struct("<II")
_GROUP = Struct("<ffIIbI")
_NODE = Struct("<IIII")
_EDGE = Struct("<Ii")
_MAX_ITEMS = 1000


@final
@dataclass(slots=True)
class GraphGroup(Generic[Ref]):
    x: float
    y: float
    id: int
    flag: int
    nodes: list[GraphGroupNode[Ref]] = field(default_factory=list)


@final
@dataclass(slots=True)
class GraphGroupNode(Generic[Ref]):
    parent: GraphGroup[Ref] = field(repr=False)
    passive_skill: Ref
    radius: int
    position: int
    connections: list[Ref]
    splines: list[int]


@dataclass(frozen=True, slots=True)
class _GraphData(Generic[Ref]):
    unk: tuple[int, int]
    skills_per_orbit: tuple[int, ...]
    root_passives: list[Ref | int]
    groups: list[GraphGroup[Ref | int]]


class _GraphReader(Generic[Ref]):
    """Decode a passive graph buffer while keeping parsing state local."""

    data: bytes
    index: IndexMap | None
    offset: int

    def __init__(self, data: bytes, index: IndexMap | None) -> None:
        self.data = data
        self.index = index
        self.offset = 0

    def take(self, layout: Struct) -> tuple[int | float, ...]:
        values: tuple[int | float, ...] = layout.unpack_from(self.data, self.offset)
        self.offset += layout.size
        return values

    @staticmethod
    def integer(value: object) -> int:
        if not isinstance(value, int) or isinstance(value, bool):
            raise TypeError(f"Expected integer, got {type(value).__name__}")
        return value

    @staticmethod
    def number(value: float) -> float:
        return float(value)

    def resolve(self, key: int) -> Ref | int:
        if self.index is None:
            return key
        return cast("Ref", self.index[key])

    def read(self) -> _GraphData[Ref]:
        major, minor, orbits = self.take(Struct("<BBB"))
        orbit_count = self.integer(orbits)
        orbit_sizes = tuple(self.integer(value) for value in self.take(Struct(f"<{orbit_count}B")))
        roots = self._read_roots()
        groups = self._read_groups()
        return _GraphData(
            unk=(self.integer(major), self.integer(minor)),
            skills_per_orbit=orbit_sizes,
            root_passives=roots,
            groups=groups,
        )

    def _read_roots(self) -> list[Ref | int]:
        (root_count_value,) = self.take(_COUNT)
        root_count = self.integer(root_count_value)
        if root_count > _MAX_ITEMS:
            raise ValueError(f"root_length is unrealistically large at {root_count}")
        roots: list[Ref | int] = []
        for _ in range(root_count):
            key_value, curvature_value = self.take(_ROOT)
            key = self.integer(key_value)
            if curvature_value:
                raise ValueError(
                    f"Unknown extra value {curvature_value} set for root passive {key} at offset {self.offset - _ROOT.size}"
                )
            roots.append(self.resolve(key))
        return roots

    def _read_groups(self) -> list[GraphGroup[Ref | int]]:
        (group_count_value,) = self.take(_COUNT)
        group_count = self.integer(group_count_value)
        return [self._read_group(group_id) for group_id in range(group_count)]

    def _read_group(self, group_id: int) -> GraphGroup[Ref | int]:
        x_value, y_value, flag_value, _, _, size_value = self.take(_GROUP)
        x = self.number(x_value)
        y = self.number(y_value)
        flag = self.integer(flag_value)
        size = self.integer(size_value)
        group: GraphGroup[Ref | int] = GraphGroup(x, y, group_id, flag)
        for _ in range(size):
            group.nodes.append(self._read_node(group))
        return group

    def _read_node(self, group: GraphGroup[Ref | int]) -> GraphGroupNode[Ref | int]:
        key_value, radius_value, position_value, count_value = self.take(_NODE)
        key = self.integer(key_value)
        radius = self.integer(radius_value)
        position = self.integer(position_value)
        count = self.integer(count_value)
        node: GraphGroupNode[Ref | int] = GraphGroupNode(
            group, self.resolve(key), radius, position, [], []
        )
        if count > _MAX_ITEMS:
            self._skip_edges(key, count)
        else:
            self._read_edges(node, count)
        return node

    def _skip_edges(self, key: int, count: int) -> None:
        if self.offset + _EDGE.size * count > len(self.data):
            raise error(f"Truncated connections for passive {key}")
        warnings.warn(f"Skipping {count} connections for passive {key}", stacklevel=2)
        self.offset += _EDGE.size * count

    def _read_edges(self, node: GraphGroupNode[Ref | int], count: int) -> None:
        for _ in range(count):
            target_value, curve_value = self.take(_EDGE)
            target = self.integer(target_value)
            node.connections.append(self.resolve(target))
            node.splines.append(self.integer(curve_value))


class PSGFile(AbstractFileReadOnly[None], Generic[Ref]):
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
