import pytest

lazy from tests._native import Native

"""Focused tests for the PoE 2 wiki performance changes."""

from collections import UserDict
from typing import TYPE_CHECKING, cast

from pypoe.wiki.poe2 import parser

from ._checks import expect_result

if TYPE_CHECKING:
    from collections.abc import Callable

    from pypoe.game.formats.dat import RelationalReader


class _Table:
    def __init__(self) -> None:
        self.index: dict[str, dict[str, object]] = {}
        self.built: list[str] = []

    def ensure_index(self, column: str) -> None:
        if column not in self.index:
            self.built.append(column)
            self.index[column] = {}


class _Reader(UserDict[str, object]):
    pass


def _tag_handler_for(reader: _Reader) -> object:
    handler = cast("Callable[[RelationalReader], object]", vars(parser)["_tag_handler_for"])
    return handler(cast("RelationalReader", cast("object", reader)))


@pytest.mark.shared_native
def test_tag_handler_reuses_reader_indexes(native: Native | None) -> None:
    reader = _Reader()
    base_items = _Table()
    words = _Table()
    reader["BaseItemTypes.dat64"] = base_items
    reader["Words.dat64"] = words

    first = _tag_handler_for(reader)
    second = _tag_handler_for(reader)

    assert first is second
    assert base_items.built == ["Name"]
    assert words.built == ["Text"]
    if native is not None:
        assert native("item.tag_indexes", [[], []], [0, 0]) == [1, [base_items.built, words.built]]


@pytest.mark.shared_native
def test_tag_handler_keeps_existing_indexes(native: Native | None) -> None:
    reader = _Reader()
    base_items = _Table()
    words = _Table()
    base_items.index["Name"] = {}
    words.index["Text"] = {}
    reader["BaseItemTypes.dat64"] = base_items
    reader["Words.dat64"] = words

    expect_result(_tag_handler_for(reader))

    assert base_items.built == []
    assert words.built == []
    if native is not None:
        assert native("item.tag_indexes", [["Name"], ["Text"]], [0]) == [1, [[], []]]
