"""Shared projection rules at the DAT and wiki boundary."""

import pytest

from PyPoE.wiki.columns import Column, lua_column, project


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
