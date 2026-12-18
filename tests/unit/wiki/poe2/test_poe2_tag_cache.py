"""Focused tests for the PoE 2 wiki performance changes."""

from collections import UserDict

from PyPoE.wiki.poe2 import parser

from ._checks import expect_result


class _Table:
    def __init__(self) -> None:
        self.index = {}
        self.built = []

    def ensure_index(self, column: str) -> None:
        if column not in self.index:
            self.built.append(column)
            self.index[column] = {}


class _Reader(UserDict):
    pass


def test_tag_handler_reuses_reader_indexes() -> None:
    reader = _Reader()
    base_items = _Table()
    words = _Table()
    reader["BaseItemTypes.dat64"] = base_items
    reader["Words.dat64"] = words

    first = parser._tag_handler_for(reader)
    second = parser._tag_handler_for(reader)

    assert first is second
    assert base_items.built == ["Name"]
    assert words.built == ["Text"]


def test_tag_handler_keeps_existing_indexes() -> None:
    reader = _Reader()
    base_items = _Table()
    words = _Table()
    base_items.index["Name"] = {}
    words.index["Text"] = {}
    reader["BaseItemTypes.dat64"] = base_items
    reader["Words.dat64"] = words

    expect_result(parser._tag_handler_for(reader))

    assert base_items.built == []
    assert words.built == []
