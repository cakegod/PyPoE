import pytest

from pypoe.game.formats.dat import DatCell, DatRecord
from pypoe.game.formats.identity import GameId
from pypoe.game.schemas.fields import TableSpec
from pypoe.wiki.game_id import data_title, game_id
from pypoe.wiki.selection import filter_ids
lazy from tests._native import Native


class _Parent:
    file_name: str = "Test.dat64"

    def __init__(self) -> None:
        self.table_columns: dict[str, int] = {"Id": 0}
        self.specification: TableSpec = TableSpec()


def _record(value: DatCell, rowid: int = 3) -> DatRecord:
    record = DatRecord(_Parent(), rowid)
    record.append(value)
    return record


@pytest.mark.shared_native
def test_game_id_returns_a_game_id(native: Native | None) -> None:
    value = game_id({"Id": "Metadata/Items/Test"})

    assert value == GameId("Metadata/Items/Test")
    assert isinstance(value, str)
    if native is not None:
        assert native("row.id", {"Id": "Metadata/Items/Test"}) == value


@pytest.mark.shared_native
def test_game_id_rejects_a_non_string_id(native: Native | None) -> None:
    with pytest.raises(TypeError, match="column 'Id'"):
        pytest.fail(str(game_id({"Id": 7})))
    if native is not None:
        assert "column 'Id'" in native.reject("row.id", {"Id": 7})


@pytest.mark.shared_native
def test_game_id_error_names_the_table_and_row(native: Native | None) -> None:
    with pytest.raises(TypeError, match=r"Test\.dat64 row 3 column 'Id'"):
        pytest.fail(str(game_id(_record(7))))
    if native is not None:
        assert "Test.dat64 row 3 column 'Id'" in native.reject("row.id", {"Id": 7}, "Test.dat64", 3)


@pytest.mark.shared_native
def test_id_column_filter_uses_the_typed_matcher(native: Native | None) -> None:
    item = _record("Metadata/Items/Test")
    assert list(filter_ids([item, _record("Other/Item")], "^Metadata/")) == [item]
    with pytest.raises(TypeError, match=r"Test\.dat64 row 3"):
        pytest.fail(str(list(filter_ids([_record(7)], "^Metadata/"))))
    if native is not None:
        assert native(
            "row.filter",
            [{"Id": "Metadata/Items/Test"}, {"Id": "Other/Item"}],
            "^Metadata/",
            "Test.dat64",
            3,
        ) == [0]
        assert "Test.dat64 row 3" in native.reject(
            "row.filter", [{"Id": 7}], "^Metadata/", "Test.dat64", 3
        )


@pytest.mark.shared_native
def test_data_title_is_injective_and_avoids_signature_syntax(native: Native | None) -> None:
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
    if native is not None:
        assert native("row.titles", "Skill", identities) == titles
