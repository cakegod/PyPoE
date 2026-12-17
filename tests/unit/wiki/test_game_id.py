import pytest

from PyPoE.game.formats.dat import ColumnIndex, DatRecord
from PyPoE.game.formats.identity import GameId
from PyPoE.game.schemas.fields import TableSpec
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.selection import filter_ids


class _Parent:
    file_name = "Test.dat64"
    table_columns = {"Id": {"index": ColumnIndex(0)}}
    specification = TableSpec()


def _record(value: object, rowid: int = 3) -> DatRecord:
    record = DatRecord(_Parent(), rowid)
    record.append(value)
    return record


def test_game_id_returns_a_game_id() -> None:
    value = game_id({"Id": "Metadata/Items/Test"})

    assert value == GameId("Metadata/Items/Test")
    assert isinstance(value, str)


def test_game_id_rejects_a_non_string_id() -> None:
    with pytest.raises(TypeError, match="column 'Id'"):
        game_id({"Id": 7})


def test_game_id_error_names_the_table_and_row() -> None:
    with pytest.raises(TypeError, match=r"Test\.dat64 row 3 column 'Id'"):
        game_id(_record(7))


def test_id_column_filter_uses_the_typed_matcher() -> None:
    item = _record("Metadata/Items/Test")
    assert list(filter_ids([item, _record("Other/Item")], "^Metadata/")) == [item]
    with pytest.raises(TypeError, match=r"Test\.dat64 row 3"):
        list(filter_ids([_record(7)], "^Metadata/"))
