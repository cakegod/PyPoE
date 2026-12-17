from types import SimpleNamespace
from typing import cast

import pytest

from PyPoE.game.formats.dat import IndexMap
from PyPoE.game.formats.identity import GameId
from PyPoE.game.formats.passive_graph import GraphGroupNode
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.wiki import selection
from PyPoE.wiki.poe2.passives import PassiveSkillParser
from PyPoE.wiki.selection import PassiveNodeId, add_tree_links, normalize


def test_buff_follows_linked_zero_slots_without_renumbering_normal_stats(monkeypatch):
    parser = object.__new__(PassiveSkillParser)
    parser.page_issues = []
    parser.specification = SimpleNamespace(poe2_patch=None)
    monkeypatch.setattr(
        parser,
        "_get_stats",
        lambda stats, values, **kwargs: [
            stat for stat, value in zip(stats, values, strict=True) if value
        ],
    )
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
    fields = {}
    text = parser._stats(passive, fields)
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


def test_graph_membership_is_distinct_from_edges_and_checks_every_tree(monkeypatch):
    source = object.__new__(PassiveSkillParser)
    source._skill_trees = {
        "Default": {1: SimpleNamespace(connections=[]), 2: SimpleNamespace(connections=[3])},
        "Atlas": {2: SimpleNamespace(connections=[4])},
    }
    source._complete_trees = False
    source._hidden_nodes = {"Hidden"}
    source._graph_replacements = set()
    by_id = {3: {"Id": "Visible"}, 4: {"Id": "Hidden"}}
    monkeypatch.setattr(source, "_index_for", lambda *_: by_id)
    for number, expected in ((1, ""), (2, "hidden passive Hidden"), (5, "absent from all")):
        source.page_issues = []
        source._connections({"Id": "example", "PassiveSkillGraphId": number, "SkillType": 0}, {})
        if expected:
            assert expected in source.page_issues[0]
        else:
            assert not source.page_issues


def test_tree_links_handle_duplicate_rows_and_missing_connections(monkeypatch):
    class Row:
        def __init__(self, id, rowid):
            self.id, self.rowid = id, rowid

        def __getitem__(self, key):
            assert key == "Id"
            return self.id

    trees = cast(
        dict[GameId, dict[PassiveNodeId, GraphGroupNode[int]]],
        {"Default": {1: SimpleNamespace(connections=[2, 3, 4])}},
    )
    by_id = cast(
        IndexMap,
        {2: [Row("Hidden", 5), Row("Visible", 3)], 3: [Row("Only", 4)]},
    )
    fields = {}
    add_tree_links(fields, normalize(1), trees, by_id)
    assert fields == {
        "tree1_id": "Default",
        "tree1_connections": "Visible,Only",
        "connections": "Visible,Only",
    }
    with pytest.raises(ValueError, match="out of range"):
        normalize(65536)
    assert normalize(65535) == 65535


def test_passive_graph_merges_duplicates_and_drops_unknown_edges(monkeypatch):
    class Graph:
        @classmethod
        def __class_getitem__(cls, item):
            return cls

        def __init__(self):
            self.groups = []

        def read(self, data):
            duplicate = SimpleNamespace(passive_skill=2, connections=[1, 99])
            first = SimpleNamespace(passive_skill=2, connections=[3])
            other = SimpleNamespace(passive_skill=3, connections=[])
            self.groups = [SimpleNamespace(nodes=[first, duplicate, other])]

    monkeypatch.setattr(selection, "PSGFile", Graph)
    file_system = cast(FileSystem, SimpleNamespace(get_file=lambda _: b""))
    nodes = selection.index_passive_graph(file_system, "tree.psg")
    assert nodes[normalize(2)].connections == [3]
    assert nodes[normalize(3)].connections == [2]


def test_replacements_require_a_graph_anchor_and_an_owner(monkeypatch):
    source = object.__new__(PassiveSkillParser)
    source._skill_trees = {"Default": {12: SimpleNamespace(connections=[])}}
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
    assert source._graph_replacements == {"valid", "base_variant"}


def test_only_complete_graphs_can_identify_unplaced_passives():
    parser = object.__new__(PassiveSkillParser)
    parser.rr = {"PassiveSkillTrees.dat64": [{}, {}]}
    parser._skill_trees = {"Default": {1: object()}, "Atlas": {}}
    parser._graph_replacements = {"override"}
    node = {"PassiveSkillGraphId": 2, "Id": "old"}
    assert not parser._local_only(node)
    del parser._complete_trees
    parser._skill_trees["Atlas"][3] = object()
    assert parser._local_only(node)
    assert not parser._local_only(dict(node, Id="override"))
    assert not parser._local_only(dict(node, PassiveSkillGraphId=3))
