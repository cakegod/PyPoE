"""Focused test for zero spirit values on items."""

from collections import OrderedDict, UserDict
from typing import TYPE_CHECKING, ClassVar, cast, final

lazy import pytest

from pypoe.game.formats.dat import DatRecord
from pypoe.game.schemas.fields import TableSpec
from pypoe.wiki.poe2.items import ItemsParser

if TYPE_CHECKING:
    from collections.abc import Callable

    from pypoe.game.formats.dat import DatRecordParent
    from pypoe.wiki.selection import Row


@final
class _Table:
    def __init__(self, index: dict[str, object]) -> None:
        self.index = index
        self.built: list[str] = []

    def build_index(self, column: str) -> None:
        self.built.append(column)
        self.index[column] = {}

    def ensure_index(self, column: str) -> None:
        if column not in self.index:
            self.build_index(column)


class _Record(UserDict[str, object]):
    rowid: int

    def __init__(self, rowid: int, **values: object) -> None:
        super().__init__(**values)
        self.rowid = rowid


@final
class _SpiritParent:
    file_name: str = "ItemSpirit.dat64"
    table_columns: ClassVar[dict[str, int]] = {"SpiritGranted": 0}
    specification: TableSpec = TableSpec()


def _base_item(cls_id: str = "Sceptre", rowid: int = 1) -> _Record:
    return _Record(
        rowid,
        Id="Metadata/Items/Test",
        Name="Test Item",
        ItemClass={"Id": cls_id},
    )


@pytest.mark.shared_native("ItemsParser._type_spirit")
@pytest.mark.usefixtures("compare_builders")
def test_zero_spirit_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    parent = cast("object", _SpiritParent())
    record = DatRecord(cast("DatRecordParent", parent), 1)
    record.append(0)
    spirit = _Table({"BaseItemType": {1: [record]}})
    parser = object.__new__(ItemsParser)
    monkeypatch.setattr(parser, "rr", {"ItemSpirit.dat64": spirit}, raising=False)

    infobox: OrderedDict[str, object] = OrderedDict()
    handler = cast(
        "Callable[[ItemsParser, OrderedDict[str, object], Row], bool]",
        vars(ItemsParser)["_type_spirit"],
    )
    assert handler(parser, infobox, cast("Row", cast("object", _base_item()))) is True
    assert infobox["spirit"] == 0
