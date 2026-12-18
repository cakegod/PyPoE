"""Focused test for zero spirit values on items."""

from collections import OrderedDict

import pytest

from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.schemas.fields import TableSpec
from PyPoE.wiki.poe2.items import ItemsParser


class _Table:
    def __init__(self, index) -> None:
        self.index = index
        self.built = []

    def build_index(self, column: str) -> None:
        self.built.append(column)
        self.index[column] = {}

    def ensure_index(self, column: str) -> None:
        if column not in self.index:
            self.build_index(column)


class _Record(dict):
    def __init__(self, rowid: int, **values) -> None:
        super().__init__(**values)
        self.rowid = rowid


class _SpiritParent:
    file_name = "ItemSpirit.dat64"
    table_columns = {"SpiritGranted": 0}
    specification = TableSpec()


def _base_item(cls_id="Sceptre", rowid: int = 1):
    return _Record(
        rowid,
        Id="Metadata/Items/Test",
        Name="Test Item",
        ItemClass={"Id": cls_id},
    )


def test_zero_spirit_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    record = DatRecord(_SpiritParent(), 1)
    record.append(0)
    spirit = _Table({"BaseItemType": {1: [record]}})
    parser = object.__new__(ItemsParser)
    monkeypatch.setattr(parser, "rr", {"ItemSpirit.dat64": spirit}, raising=False)

    infobox = OrderedDict()
    assert ItemsParser._type_spirit(parser, infobox, _base_item()) is True
    assert infobox["spirit"] == 0
