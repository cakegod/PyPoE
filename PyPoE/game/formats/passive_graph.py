"""Read the passive tree layout shared by both games."""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from struct import Struct, error
from typing import TYPE_CHECKING, Generic, TypeVar, final, overload

from typing_extensions import override

from PyPoE.game.storage.common import AbstractFileReadOnly, ReadBuffer

if TYPE_CHECKING:
    from PyPoE.game.formats.dat import IndexMap, Table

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
        offset = 0

        def take(layout: Struct) -> tuple[int | float, ...]:
            nonlocal offset
            values: tuple[int | float, ...] = layout.unpack_from(data, offset)
            offset += layout.size
            return values

        def integer(value: object) -> int:
            if not isinstance(value, int) or isinstance(value, bool):
                msg = f"Expected integer, got {type(value).__name__}"
                raise TypeError(msg)
            return value

        def number(value: float) -> float:
            return float(value)

        index = None
        if self.table is not None:
            self.table.ensure_index(PSG_COL)
            index = self.table.index[PSG_COL]

        @overload
        def resolve(key: int, source: None) -> int: ...

        @overload
        def resolve(key: int, source: IndexMap) -> Ref: ...

        def resolve(key: int, source: IndexMap | None) -> object:
            if source is None:
                return key
            return source[key]

        major, minor, orbits = take(Struct("<BBB"))
        orbit_count = integer(orbits)
        orbit_sizes = tuple(integer(value) for value in take(Struct(f"<{orbit_count}B")))
        (root_count_value,) = take(_COUNT)
        root_count = integer(root_count_value)
        if root_count > _MAX_ITEMS:
            msg = f"root_length is unrealistically large at {root_count}"
            raise ValueError(msg)
        roots: list[Ref | int] = []
        for _ in range(root_count):
            key_value, curvature_value = take(_ROOT)
            key = integer(key_value)
            if curvature_value:
                msg = f"Unknown extra value {curvature_value} set for root passive {key} at offset {offset - _ROOT.size}"
                raise ValueError(msg)
            roots.append(resolve(key, None) if index is None else resolve(key, index))

        groups: list[GraphGroup[Ref | int]] = []
        (group_count_value,) = take(_COUNT)
        group_count = integer(group_count_value)
        for group_id in range(group_count):
            x_value, y_value, flag_value, _, _, size_value = take(_GROUP)
            x, y, flag, size = (
                number(x_value),
                number(y_value),
                integer(flag_value),
                integer(size_value),
            )
            group: GraphGroup[Ref | int] = GraphGroup(x, y, group_id, flag)
            for _ in range(size):
                key_value, radius_value, position_value, count_value = take(_NODE)
                key, radius, position, count = (
                    integer(key_value),
                    integer(radius_value),
                    integer(position_value),
                    integer(count_value),
                )
                passive = resolve(key, None) if index is None else resolve(key, index)
                node: GraphGroupNode[Ref | int] = GraphGroupNode(
                    group, passive, radius, position, [], []
                )
                if count > _MAX_ITEMS:
                    if offset + _EDGE.size * count > len(data):
                        msg = f"Truncated connections for passive {key}"
                        raise error(msg)
                    warnings.warn(f"Skipping {count} connections for passive {key}", stacklevel=2)
                    offset += _EDGE.size * count
                else:
                    for _ in range(count):
                        target_value, curve_value = take(_EDGE)
                        target = integer(target_value)
                        connection = (
                            resolve(target, None) if index is None else resolve(target, index)
                        )
                        node.connections.append(connection)
                        node.splines.append(integer(curve_value))
                group.nodes.append(node)
            groups.append(group)
        self.unk = (integer(major), integer(minor))
        self.skills_per_orbit = orbit_sizes
        self.root_passives = roots
        self.groups = groups
