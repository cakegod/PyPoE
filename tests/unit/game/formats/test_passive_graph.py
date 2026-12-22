"""Tests for pypoe.game.formats.passive_graph"""

import struct
from typing import TYPE_CHECKING, cast

import pytest

from pypoe.game.formats import passive_graph as psg
lazy from pypoe.game.storage.filesystem import FileSystem
lazy from tests._native import Native

if TYPE_CHECKING:
    from pypoe.game.formats.dat import RelationalReader, Table


@pytest.mark.shared_native
def test_psg(native: Native | None, file_system: FileSystem, rr: RelationalReader) -> None:
    path = "Metadata/PassiveSkillGraph.psg"
    try:
        raw = file_system.get_file(path)
    except FileNotFoundError:
        pytest.skip(f"{path} is not in this data-only cache (data root: {file_system.root_path})")
    f = cast("psg.PSGFile[object]", psg.PSGFile(rr["PassiveSkills.dat"]))
    f.read(raw)
    if native is not None:
        assert native("graph.read", raw) == True


def passive_graph(root_curvature: int = 0) -> bytes:
    header = bytes((7, 8, 2, 1, 6))
    roots = struct.pack("<III", 1, 12, root_curvature)
    group = struct.pack("<IffIIbI", 1, 2.5, -4.0, 1, 0, 0, 1)
    node = struct.pack("<IIIIIi", 12, 2, 3, 1, 34, -1)
    return header + roots + group + node


@pytest.mark.ported("passive_graph.goose")
def test_psg_decodes_local_graph() -> None:
    graph: psg.PSGFile[int] = psg.PSGFile()
    assert not graph.is_read
    graph.read(passive_graph())
    assert graph.is_read
    assert graph.unk == (7, 8)
    assert graph.skills_per_orbit == (1, 6)
    assert graph.root_passives == [12]
    (group,) = graph.groups
    assert type(group) is psg.GraphGroup
    assert (group.id, (group.x, group.y), group.flag) == (0, (2.5, -4.0), 1)
    (node,) = group.nodes
    assert type(node) is psg.GraphGroupNode
    assert node.parent is group
    assert (node.passive_skill, node.radius, node.position) == (12, 2, 3)
    assert node.connections == [34]
    assert node.splines == [-1]

    with pytest.raises(
        ValueError, match="Unknown extra value 1 set for root passive 12 at offset 9"
    ):
        graph.read(passive_graph(root_curvature=1))
    assert graph.root_passives == [12]  # Bad input leaves the last complete graph intact.


@pytest.mark.shared_native
def test_optional_table_preserves_record_identity(native: Native | None) -> None:
    root, connection = object(), object()

    class _Table:
        def __init__(self) -> None:
            self.index: dict[str, dict[int, object]] = {
                "PassiveSkillGraphId": {12: root, 34: connection}
            }
            self.ensured: list[str] = []

        def ensure_index(self, column: str) -> None:
            self.ensured.append(column)

    reader = _Table()
    graph: psg.PSGFile[object] = psg.PSGFile(cast("Table", cast("object", reader)))
    graph.read(passive_graph())
    assert reader.ensured == ["PassiveSkillGraphId"]
    assert graph.table is reader
    assert graph.root_passives[0] is root
    assert graph.groups[0].nodes[0].passive_skill is root
    assert graph.groups[0].nodes[0].connections[0] is connection
    if native is not None:
        assert native("graph.resolve", passive_graph(), [12, 34]) == [
            ["PassiveSkillGraphId"],
            [0],
            0,
            [1],
        ]


@pytest.mark.ported("passive_graph.goose")
def test_truncated_records_do_not_replace_the_last_tree() -> None:
    graph: psg.PSGFile[int] = psg.PSGFile()
    data = passive_graph()
    graph.read(data)
    groups = graph.groups
    for end in range(len(data)):
        with pytest.raises(struct.error):
            graph.read(data[:end])
        assert graph.groups is groups


@pytest.mark.ported("passive_graph.goose")
@pytest.mark.parametrize(("count", "kept"), [(0, 0), (1, 1), (1000, 1000), (1001, 0)])
def test_edge_run_ends_exactly_at_next_node(count: int, kept: int) -> None:
    header = bytes((7, 8, 0)) + struct.pack("<IIffIIbI", 0, 1, 2.5, -4.0, 1, 27, -3, 2)
    node = struct.pack("<IIII", 12, 2, 3, count)
    edges = b"".join(struct.pack("<Ii", i + 34, -i) for i in range(count))
    final = struct.pack("<IIIIIi", 11, 4, 5, 1, 12, -2147483648)
    data = header + node + edges + final
    graph: psg.PSGFile[int] = psg.PSGFile()
    if count > kept:
        with pytest.warns(UserWarning, match="Skipping 1001 connections for passive 12"):
            graph.read(data)
    else:
        graph.read(data)
    first, second = graph.groups[0].nodes
    assert first.connections == list(range(34, 34 + kept))
    assert first.splines == [-i for i in range(kept)]
    assert (second.passive_skill, second.connections, second.splines) == (11, [12], [-2147483648])
    if count:
        with pytest.raises(struct.error, match="Truncated connections for passive 12"):
            graph.read(header + node + edges[:-1])
        assert graph.groups[0].nodes[0] is first
