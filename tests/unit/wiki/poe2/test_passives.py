from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from pypoe.game.formats.identity import GameId
from pypoe.wiki import selection
from pypoe.wiki.poe2.passives import PassiveSkillParser
from pypoe.wiki.selection import add_tree_links, normalize
lazy from tests._native import Native

from ._access import get_attribute, set_attribute
from ._checks import expect_result

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from pypoe.game.formats.dat import IndexMap
    from pypoe.game.storage.filesystem import FileSystem
    from pypoe.wiki.selection import PassiveNodeId


MAX_PASSIVE_ID = 65535


def _private(obj: object, name: str) -> object:
    return get_attribute(obj, name)


@pytest.mark.parametrize("name", ["", "[DNT] Hidden", "[UNUSED] Disabled"])
@pytest.mark.shared_native
def test_passive_holds_unusable_granted_skill_links(
    native: Native | None, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    parser = object.__new__(PassiveSkillParser)
    parser.page_issues = []

    def no_stats(*_args: object, **_kwargs: object) -> list[str]:
        return []

    monkeypatch.setattr(parser, "_get_stats", no_stats)
    stats = cast("Callable[[object, dict[str, object]], str]", _private(parser, "_stats"))
    assert not stats({"GrantedSkill": {"BaseItemType": {"Name": name}}}, {})
    assert parser.page_issues == ["Granted skill has no visible client name"]
    if native is not None:
        assert native("passives.stats", {"GrantedSkill": {"BaseItemType": {"Name": name}}}) == [
            "",
            {},
            parser.page_issues,
        ]


@pytest.mark.shared_native
def test_buff_follows_linked_zero_slots_without_renumbering_normal_stats(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = object.__new__(PassiveSkillParser)
    parser.page_issues = []
    set_attribute(parser, "specification", SimpleNamespace(poe2_patch=None))

    def fake_stats(stats: Sequence[str], values: Sequence[object], **_kwargs: object) -> list[str]:
        return [stat for stat, value in zip(stats, values, strict=True) if value]

    monkeypatch.setattr(parser, "_get_stats", fake_stats)
    passive = {
        "Id": "test",
        "GrantedSkill": {"BaseItemType": {"Name": "Example"}},
        "SkillPointsGranted": 0,
        "WeaponPointsGranted": 0,
        "Stats": [{"Id": "unused"}, {"Id": "damage"}, {"Id": "unused"}],
        "Stat1Value": 0,
        "Stat2Value": 3,
        "Stat3Value": 0,
        "Stat4Value": 0,
        "Stat7Value": -8,
        "PassiveSkillBuffs": [
            {
                "BuffDefinition": {"Stats": [{"Id": "[[Nearby|nearby]]"}]},
                "Buff_StatValues": [10],
                "AuraRadius": 25,
            }
        ],
    }
    fields: dict[str, object] = {}
    stats = cast("Callable[[object, dict[str, object]], str]", _private(parser, "_stats"))
    text = stats(passive, fields)
    assert parser.page_issues == [
        "Stat7Value is -8 but has no stat ID",
    ]
    assert text == "Grants Skill: [[Example]]<br>damage<br>{{Radius|nearby|2.5m}}"
    assert fields == {
        "stat1_id": "unused",
        "stat1_value": 0,
        "stat2_id": "damage",
        "stat2_value": 3,
        "stat3_id": "unused",
        "stat3_value": 0,
        "stat4_id": "[[Nearby|nearby]]",
        "stat4_value": 10,
    }
    if native is not None:
        assert native("passives.stats", passive) == [text, fields, parser.page_issues]


@pytest.mark.shared_native
def test_graph_membership_is_distinct_from_edges_and_checks_every_tree(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = object.__new__(PassiveSkillParser)
    set_attribute(
        source,
        "_skill_trees",
        {
            "Default": {1: [], 2: [3]},
            "Atlas": {2: [4]},
        },
    )
    set_attribute(source, "_hidden_nodes", {"Hidden"})
    set_attribute(source, "_graph_replacements", set[object]())
    by_id: dict[int, dict[str, object]] = {
        3: {"Id": "Visible"},
        4: {"Id": "Hidden"},
    }

    def index_for(*_args: object, **_kwargs: object) -> dict[int, dict[str, object]]:
        return by_id

    monkeypatch.setattr(source, "_index_for", index_for)
    connections = cast(
        "Callable[[object, dict[str, object]], None]", _private(source, "_connections")
    )
    for number, expected in ((1, ""), (2, "hidden passive Hidden"), (5, "absent from all")):
        source.page_issues = []
        connections({"Id": "example", "PassiveSkillGraphId": number, "SkillType": 0}, {})
        if native is not None:
            assert (
                native(
                    "passives.issues", _private(source, "_skill_trees"), ["Hidden"], by_id, number
                )
                == source.page_issues
            )
        if expected:
            assert expected in source.page_issues[0]
        else:
            assert not source.page_issues


@pytest.mark.shared_native
def test_tree_links_handle_duplicate_rows_and_missing_connections(native: Native | None) -> None:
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
    if native is not None:
        rows = {2: [["Hidden", 5], ["Visible", 3], ["", 1]], 3: [["Only", 4]]}
        assert native("passives.links", trees, rows, 1) == [True, fields]
        assert native("passives.links", trees, rows, 99) == [False, {}]
        assert "out of range" in native.reject("passives.links", trees, rows, 65536)
        assert native("passives.links", trees, rows, MAX_PASSIVE_ID) == [False, {}]


@pytest.mark.shared_native
def test_passive_graph_merges_duplicates_and_drops_unknown_edges(
    native: Native | None,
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
    if native is not None:
        assert native(
            "passives.graph", [[2, [3, 3]], [3, []], [5, []], [4, []], [2, [5, 3, 99, 5]]]
        ) == [list(pair) for pair in nodes.items()]


@pytest.mark.shared_native
def test_replacements_require_a_graph_anchor_and_an_owner(
    native: Native | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = object.__new__(PassiveSkillParser)
    set_attribute(source, "_skill_trees", {"Default": {12: []}})
    base, absent = (
        {"Id": key, "Name": key, "PassiveSkillGraphId": number, "VariantType": {"Id": key}}
        for key, number in (("base", 12), ("orphan", 13))
    )
    tables = {
        source.table_name: [base, absent],
        "ClassPassiveSkillOverrides.dat": [
            {"CharacterToOverrideFor": owner, "SkillToOverride": anchor, "Override": {"Id": name}}
            for name, anchor, owner in [
                ("valid", base, {"Id": "a"}),
                ("missing", base, None),
                ("detached", absent, {"Id": "a"}),
            ]
        ],
        "AscendancyPassiveSkillOverrides.dat": [
            {
                "AscendancyToOverrideFor": {"Id": "a", "Disabled": True},
                "SkillToOverride": base,
                "Override": {"Id": "disabled"},
            }
        ],
        "PassiveSkillVariants.dat": [
            {"Type": anchor["VariantType"], "Variant": {"Id": f"{anchor['Id']}_variant"}}
            for anchor in (base, absent)
        ],
    }
    monkeypatch.setattr(source, "rr", tables, raising=False)
    monkeypatch.setattr(source, "specification", tables, raising=False)
    assert cast("set[str]", _private(source, "_graph_replacements")) == {"valid", "base_variant"}
    if native is not None:
        assert native("passives.replacements", tables, {"Default": {12: []}}) == [
            "base_variant",
            "valid",
        ]
