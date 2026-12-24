"""The temporary Python selector passes only requested rows to native rendering."""

import json
from collections import UserDict
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast
from unittest.mock import Mock, patch

import pytest

from pypoe.export.options import BuilderOptions
from pypoe.wiki.poe1.mods import ModParser

if TYPE_CHECKING:
    from pypoe.export.context import DataContext
    from pypoe.wiki.selection import Row


def _source() -> ModParser:
    source = object.__new__(ModParser)
    source.data_context = cast(
        "DataContext",
        cast("object", SimpleNamespace(base_path="source", patch=None, language="English")),
    )
    return source


class FakeRow(UserDict[str, str]):
    def __init__(self, number: int) -> None:
        super().__init__(Id=f"Mod{number}")
        self.rowid = number


def _reply(*args: str) -> SimpleNamespace:
    records = [
        [
            int(number),
            f"Mod{number}",
            "draft text",
            "held reason" if number == "9" else "",
            False,
            False,
            [],
        ]
        for number in args[5:]
    ]
    return SimpleNamespace(returncode=0, stdout="\n".join(map(json.dumps, records)), stderr="")


def test_native_modifier_rows_preserve_order_and_chunk_size() -> None:
    source = _source()
    rows = [FakeRow(i) for i in [9, 3, 9, *range(248)]]
    with patch("pypoe.wiki.poe1.mods.native.run", side_effect=_reply) as worker:
        pages = source.export(BuilderOptions(game=1), cast("list[Row]", cast("object", rows)))
    first, second = worker.call_args_list
    assert first.args[:5] == ("mod-rows-worker", "source", "", "English", "template")
    chunk_size = 250
    assert len(first.args[5:]) == chunk_size
    assert second.args[5:] == ("247",)
    assert [page.internal_name for page in pages] == [row["Id"] for row in rows]
    assert pages[0].hold == pages[2].hold == "held reason"
    assert pages[0].title == "Modifier:Mod9"
    assert pages[0].out_file == "mod_Mod9.txt"
    assert pages[0].game == 1


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (
            SimpleNamespace(returncode=1, stdout="partial", stderr="Error: conflicting"),
            "conflicting",
        ),
        (SimpleNamespace(returncode=0, stdout="", stderr=""), "Incomplete modifier export"),
        (
            SimpleNamespace(
                returncode=0, stdout='[0,"wrong","draft","",false,false,[]]', stderr=""
            ),
            "changed at row",
        ),
    ],
)
def test_native_modifier_worker_fails_closed(response: SimpleNamespace, error: str) -> None:
    with (
        patch("pypoe.wiki.poe1.mods.native.run", new=Mock(return_value=response)),
        pytest.raises(RuntimeError, match=error),
    ):
        _source().export(BuilderOptions(game=1), [cast("Row", cast("object", FakeRow(0)))])


def test_native_modifier_translates_legacy_module_format() -> None:
    with patch("pypoe.wiki.poe1.mods.native.run", side_effect=_reply) as worker:
        pages = _source().export(
            BuilderOptions(game=1, format="module"),
            [cast("Row", cast("object", FakeRow(0)))],
        )
    assert worker.call_args.args[4] == "lua"
    assert pages[0].internal_name == "Mod0"
