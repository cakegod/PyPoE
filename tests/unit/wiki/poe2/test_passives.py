from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from pypoe.game.formats.identity import GameId
from pypoe.wiki import selection
from pypoe.wiki.selection import add_tree_links, normalize

from ._checks import expect_result

if TYPE_CHECKING:
    from pypoe.game.formats.dat import IndexMap
    from pypoe.game.storage.filesystem import FileSystem
    from pypoe.wiki.selection import PassiveNodeId


MAX_PASSIVE_ID = 65535


@pytest.mark.ported("passive_links.goose")
def test_tree_links_handle_duplicate_rows_and_missing_connections() -> None:
    class Row:
        id: str
        rowid: int

        def __init__(self, item_id: str, rowid: int) -> None:
            self.id, self.rowid = item_id, rowid

        def __getitem__(self, key: str) -> object:
            assert key == "Id"
            return self.id

    trees: dict[GameId, dict[PassiveNodeId, list[int]]] = {
        GameId("Empty"): {normalize(1): []},
        GameId("Missing"): {normalize(1): [4]},
        GameId("Default"): {normalize(1): [2, 3, 4]},
        GameId("Atlas"): {normalize(1): [3, 2]},
    }
    by_id = cast(
        "IndexMap",
        {2: [Row("Hidden", 5), Row("Visible", 3), Row("", 1)], 3: [Row("Only", 4)]},
    )
    fields: dict[str, object] = {}
    assert add_tree_links(fields, normalize(1), trees, by_id)
    assert not add_tree_links({}, normalize(99), trees, by_id)
    assert fields == {
        "tree1_id": "Default",
        "tree1_connections": "Visible,Only",
        "tree2_id": "Atlas",
        "tree2_connections": "Only,Visible",
        "connections": "Visible,Only",
    }
    with pytest.raises(ValueError, match="out of range"):
        expect_result(normalize(65536))
    assert normalize(MAX_PASSIVE_ID) == MAX_PASSIVE_ID


@pytest.mark.ported("passive_nodes.goose")
def test_passive_graph_merges_duplicates_and_drops_unknown_edges(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Graph:
        @classmethod
        def __class_getitem__(cls, item: object) -> type[Graph]:
            del item
            return cls

        def __init__(self) -> None:
            self.groups: list[SimpleNamespace] = []

        def read(self, _data: object) -> None:
            duplicate = SimpleNamespace(passive_skill=2, connections=[5, 3, 99, 5])
            first = SimpleNamespace(passive_skill=2, connections=[3, 3])
            isolated = SimpleNamespace(passive_skill=4, connections=[])
            others = [SimpleNamespace(passive_skill=i, connections=[]) for i in (3, 5)]
            self.groups = [SimpleNamespace(nodes=[first, *others, isolated, duplicate])]

    monkeypatch.setattr(selection, "PSGFile", Graph)

    def get_file(_name: str) -> bytes:
        return b""

    file_system = cast("FileSystem", cast("object", SimpleNamespace(get_file=get_file)))
    nodes = selection.index_passive_graph(file_system, "tree.psg")
    assert list(nodes.items()) == [(2, [3, 3, 5]), (3, [2]), (5, [2]), (4, [])]
