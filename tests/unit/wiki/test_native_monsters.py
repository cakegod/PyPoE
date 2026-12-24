"""Guard the temporary native monster selection adapter for both games."""

import json
from collections import UserDict
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast
from unittest.mock import patch

import pytest

from pypoe.export.options import BuilderOptions
from pypoe.wiki.poe1.monsters import MonsterParser as Monster1
from pypoe.wiki.poe2.monsters import MonsterParser as Monster2

if TYPE_CHECKING:
    from pypoe.export.context import DataContext
    from pypoe.wiki.selection import Row


class FakeRow(UserDict[str, str]):
    def __init__(self, number: int) -> None:
        super().__init__(Id=f"Metadata/Monsters/Test_{number}")
        self.rowid = number


def _reply(*args: str) -> SimpleNamespace:
    records = [
        [int(number), f"Metadata/Monsters/Test_{number}", "draft text", "", False, False, []]
        for number in args[6:]
    ]
    return SimpleNamespace(returncode=0, stdout="\n".join(map(json.dumps, records)), stderr="")


@pytest.mark.parametrize(("game", "cls"), [(1, Monster1), (2, Monster2)])
def test_native_monsters_preserve_game_order_and_duplicate_rows(
    game: int, cls: type[Monster1 | Monster2]
) -> None:
    source = object.__new__(cls)
    source.data_context = cast(
        "DataContext",
        cast("object", SimpleNamespace(base_path="source", patch=None, language="English")),
    )
    rows = [FakeRow(i) for i in [9, 3, 9, *range(248)]]
    args = BuilderOptions(game=game, format="module")
    with patch("pypoe.wiki.native_records.native.run", side_effect=_reply) as worker:
        pages = source.export(args, cast("list[Row]", cast("object", rows)))
    first, second = worker.call_args_list
    assert first.args[:6] == ("monster-rows-worker", "source", "", "English", str(game), "lua")
    chunk_size = 250
    assert len(first.args[6:]) == chunk_size
    assert second.args[6:] == ("247",)
    assert [page.internal_name for page in pages] == [row["Id"] for row in rows]
    assert pages[0].title == "Monster:Metadata/Monsters/Test~9"
    assert pages[0].game == game
    assert pages[0].out_file == "monster_Metadata_Monsters_Test_9.txt"


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (
            SimpleNamespace(returncode=1, stdout="partial", stderr="Error: invalid relation"),
            "invalid relation",
        ),
        (SimpleNamespace(returncode=0, stdout="", stderr=""), "Incomplete monster export"),
        (
            SimpleNamespace(
                returncode=0, stdout='[0,"wrong","draft","",false,false,[]]', stderr=""
            ),
            "changed at row",
        ),
    ],
)
def test_native_monsters_fail_closed(response: SimpleNamespace, error: str) -> None:
    source = object.__new__(Monster1)
    source.data_context = cast(
        "DataContext",
        cast("object", SimpleNamespace(base_path="source", patch=None, language="English")),
    )
    with (
        patch("pypoe.wiki.native_records.native.run", return_value=response),
        pytest.raises(RuntimeError, match=error),
    ):
        source.export(BuilderOptions(game=1), [cast("Row", cast("object", FakeRow(0)))])
