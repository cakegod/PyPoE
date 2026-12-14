"""Shared projection rules at the DAT and wiki boundary."""

import pytest

from PyPoE.wiki.columns import Column, lua_column, merge_rows, project


def test_projection_selects_raw_values_and_keeps_source_order():
    columns = (
        Column("Power", "fraction", lambda n: n / 100, when=lambda n: n > 1),
        Column("Missing", "obsolete"),
        Column("Power", "amount"),
        lua_column("Zero", "zero"),
        lua_column("Empty", "empty"),
        Column("Empty", "count", int, when=bool),
    )
    assert list(project({"Power": 25, "Zero": 0, "Empty": ""}, columns).items()) == [
        ("fraction", 0.25),
        ("amount", 25),
        ("zero", 0),
    ]


def test_missing_columns_differ_from_broken_references():
    class BrokenReference(dict):
        def __getitem__(self, key):
            raise KeyError("unresolved relationship")

    columns = (Column("Parent", "parent_id"),)
    with pytest.raises(KeyError, match="unresolved relationship"):
        project(BrokenReference(Parent=1), columns)
    with pytest.raises(KeyError, match="Parent"):
        project({}, columns, required=True)


def test_scaling_joins_by_level_and_rejects_duplicate_rows():
    reader = {
        "Maps": [{"MapLevel": 66, "Life": 0}],
        "Bosses": [{"MapLevel": 66, "Bonus": 20}, {"MapLevel": 1, "Bonus": 50}],
    }
    columns = {"Maps": (lua_column("Life", "life"),), "Bosses": (lua_column("Bonus", "boss_life"),)}
    assert merge_rows(reader, columns, level="MapLevel") == [
        {"level": 1, "boss_life": 50},
        {"level": 66, "life": 0, "boss_life": 20},
    ]
    reader["Bosses"].append({"MapLevel": 66, "Bonus": 80})
    with pytest.raises(ValueError, match=r"Bosses.*duplicate MapLevel 66"):
        merge_rows(reader, columns, level="MapLevel")
