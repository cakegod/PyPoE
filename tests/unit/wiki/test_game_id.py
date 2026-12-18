import pytest

from PyPoE.game.formats.dat import DatCell, DatRecord
from PyPoE.game.formats.identity import GameId
from PyPoE.game.schemas.fields import TableSpec
from PyPoE.wiki.game_id import data_title, game_id
from PyPoE.wiki.selection import filter_ids


class _Parent:
    file_name: str = "Test.dat64"

    def __init__(self) -> None:
        self.table_columns: dict[str, int] = {"Id": 0}
        self.specification: TableSpec = TableSpec()


def _record(value: DatCell, rowid: int = 3) -> DatRecord:
    record = DatRecord(_Parent(), rowid)
    record.append(value)
    return record


def test_game_id_returns_a_game_id() -> None:
    value = game_id({"Id": "Metadata/Items/Test"})

    assert value == GameId("Metadata/Items/Test")
    assert isinstance(value, str)


def test_game_id_rejects_a_non_string_id() -> None:
    with pytest.raises(TypeError, match="column 'Id'"):
        pytest.fail(str(game_id({"Id": 7})))


def test_game_id_error_names_the_table_and_row() -> None:
    with pytest.raises(TypeError, match=r"Test\.dat64 row 3 column 'Id'"):
        pytest.fail(str(game_id(_record(7))))


def test_id_column_filter_uses_the_typed_matcher() -> None:
    item = _record("Metadata/Items/Test")
    assert list(filter_ids([item, _record("Other/Item")], "^Metadata/")) == [item]
    with pytest.raises(TypeError, match=r"Test\.dat64 row 3"):
        pytest.fail(str(list(filter_ids([_record(7)], "^Metadata/"))))


def test_data_title_is_injective_and_avoids_signature_syntax() -> None:
    identities = [
        "a_b",
        "a b",
        "a~b",
        "a-b",
        "___",
        "~~~",
        "_~~_~~_",
        "a-_",
        "a~",
        "a__b",
        "a____b",
    ]
    titles = [data_title("Skill", identity) for identity in identities]
    assert len(set(titles)) == len(identities)
    assert data_title("Skill", "a_b") == "Skill:a~b"
    assert all("~~~" not in title and "_" not in title for title in titles)
