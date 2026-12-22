"""Shared projection rules at the DAT and wiki boundary."""

from collections import UserDict
from typing import override

import pytest

from pypoe.wiki.columns import Column, lua_column, merge_rows, project
lazy from tests._native import Native


def _fraction(n: int) -> float:
    return n / 100


def _above_one(n: int) -> bool:
    return n > 1


@pytest.mark.shared_native
def test_projection_selects_raw_values_and_keeps_source_order(native: Native | None) -> None:
    columns = (
        Column("Power", "fraction", _fraction, when=_above_one),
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
    if native is not None:
        assert native(
            "columns.project",
            {"Power": 25, "Zero": 0, "Empty": ""},
            [
                ["Power", "fraction", "fraction", "above_one"],
                ["Missing", "obsolete"],
                ["Power", "amount"],
                ["Zero", "zero", "lua"],
                ["Empty", "empty", "lua"],
                ["Empty", "count", "int", "bool"],
            ],
            False,
        ) == [["fraction", 0.25], ["amount", 25], ["zero", 0]]


@pytest.mark.shared_native
def test_missing_columns_differ_from_broken_references(native: Native | None) -> None:
    class BrokenReference(UserDict[str, int]):
        def __init__(self) -> None:
            super().__init__({"Parent": 1})

        @override
        def __getitem__(self, key: str) -> int:
            message = "unresolved relationship"
            raise KeyError(message)

    columns = (Column("Parent", "parent_id"),)
    with pytest.raises(KeyError, match="unresolved relationship"):
        pytest.fail(str(project(BrokenReference(), columns)))
    with pytest.raises(KeyError, match="Parent"):
        pytest.fail(str(project({}, columns, required=True)))
    if native is not None:
        assert "unresolved relationship" in native.reject(
            "columns.project",
            {"Parent": {"error": "unresolved relationship"}},
            [["Parent", "parent_id"]],
            False,
        )
        assert "Parent" in native.reject("columns.project", {}, [["Parent", "parent_id"]], True)


@pytest.mark.shared_native
def test_scaling_joins_by_level_and_rejects_duplicate_rows(native: Native | None) -> None:
    reader: dict[str, list[dict[str, int]]] = {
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
        pytest.fail(str(merge_rows(reader, columns, level="MapLevel")))
    if native is not None:
        schema = {"Maps": [["Life", "life"]], "Bosses": [["Bonus", "boss_life"]]}
        assert "duplicate MapLevel 66" in native.reject("columns.join", reader, schema, "MapLevel")
        reader["Bosses"].pop()
        assert native("columns.join", reader, schema, "MapLevel") == merge_rows(
            reader, columns, level="MapLevel"
        )
