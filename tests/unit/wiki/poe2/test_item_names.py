"""Only matching names require resolving item classes and exclusion rules."""

from typing import TYPE_CHECKING, cast

lazy import pytest

from pypoe.export.options import BuilderOptions
from pypoe.wiki.items import ItemBuilder
from pypoe.wiki.poe2.item_constants import EXCLUSIONS
from pypoe.wiki.poe2.items import ItemsParser
lazy from pypoe.wiki.selection import Row
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pypoe.game.formats.dat import RelationalReader


def _row(fields: Mapping[str, object]) -> Row:
    return cast("Row", cast("object", fields))


def _items_named(parser: ItemsParser, reader: object, name: str) -> list[Row]:
    method = cast(
        "Callable[[ItemsParser, RelationalReader, str], list[Row]]",
        vars(ItemBuilder)["_items_named"],
    )
    return method(parser, cast("RelationalReader", reader), name)


def _visible(parser: ItemsParser, items: Sequence[object], options: BuilderOptions) -> list[Row]:
    method = cast(
        "Callable[[ItemsParser, Sequence[Row], BuilderOptions], Sequence[Row]]",
        vars(ItemsParser)["_visible"],
    )
    rows = [_row(cast("dict[str, object]", item)) for item in items]
    return list(method(parser, rows, options))


def _in_skip_list(parser: ItemsParser, item: object) -> bool:
    method = cast(
        "Callable[[ItemsParser, object], bool]",
        vars(ItemsParser)["_in_skip_list"],
    )
    return method(parser, item)


@pytest.mark.shared_native
def test_base_items_exclude_all_gem_classes_without_excluding_similarly_named_items(
    native: Native | None,
) -> None:
    assert EXCLUSIONS.matches("Example", "Active Skill Gem")
    assert EXCLUSIONS.matches("SkillGemUncut1", "UncutSkillGemStackable")
    assert EXCLUSIONS.matches("SkillGemUncut2", "UncutSkillGemStackable")
    assert not EXCLUSIONS.matches("SkillGemUnknown2", "Bow")
    if native is not None:
        assert native(
            "item.excluded",
            [
                ["Example", "Active Skill Gem"],
                ["SkillGemUncut1", "UncutSkillGemStackable"],
                ["SkillGemUncut2", "UncutSkillGemStackable"],
                ["SkillGemUnknown2", "Bow"],
            ],
        ) == [True, True, True, False]


class NameTable:
    names: dict[str, object]
    index: dict[str, dict[str, object]]
    builds: int

    def __init__(self, names: dict[str, object]) -> None:
        self.names = names
        self.index = {}
        self.builds = 0

    def ensure_index(self, column: str) -> None:
        if column not in self.index:
            self.index[column] = self.names
            self.builds += 1


@pytest.mark.shared_native
def test_name_lookup_reuses_each_readers_index_and_skips_unrelated_rows(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = object.__new__(ItemsParser)
    first = {"Id": "A", "ItemClass": {"Id": "Bow"}}
    hidden = {"Id": "Metadata/Items/Gem/SkillGemUnknown", "ItemClass": {"Id": "Active Skill Gem"}}
    second = {"Id": "B", "ItemClass": {"Id": "Boots"}}
    english = NameTable({"Alpha": [first, hidden], "Unrelated": [{}]})
    french = NameTable({"Alpha": [second]})

    reader = {"BaseItemTypes.dat64": english}
    monkeypatch.setattr(parser, "rr", reader, raising=False)
    assert _items_named(parser, reader, "Alpha") == [_row(first)]
    assert _items_named(parser, reader, "Missing") == []
    assert english.builds == 1

    reader = {"BaseItemTypes.dat64": french}
    monkeypatch.setattr(parser, "rr", reader, raising=False)
    assert _items_named(parser, reader, "Alpha") == [_row(second)]
    assert french.builds == 1
    if native is not None:
        assert native(
            "item.names",
            [{"Alpha": [first, hidden], "Unrelated": [{}]}, {"Alpha": [second]}],
            [[0, "Alpha"], [0, "Missing"], [1, "Alpha"]],
        ) == [[[first], [], [second]], [1, 1]]


@pytest.mark.shared_native
def test_gem_visibility_belongs_to_the_current_export(native: Native | None) -> None:
    builder = object.__new__(ItemsParser)
    gem = {"Id": "Example", "Name": "Gem", "ItemClass": {"Id": "Active Skill Gem"}}
    item = {"Id": "Ordinary", "Name": "Bow", "ItemClass": {"Id": "Bow"}}
    hidden = dict(gem, Name="[DNT] Reserved")
    for gems in (False, True, False):
        options = BuilderOptions(game=2, item_scope="gems" if gems else "items")
        assert _visible(builder, [gem, item, hidden], options) == [
            _row(gem) if gems else _row(item)
        ]
    if native is not None:
        assert native("item.scope", [gem, item, hidden], ["items", "gems", "items"]) == [
            [item],
            [gem],
            [item],
        ]


@pytest.mark.shared_native
def test_base_families_use_client_ids_and_tags_in_every_language(native: Native | None) -> None:
    from pypoe.game.constants.poe2 import ModDomain

    def equipment(key: str, name: str, *tags: str) -> dict[str, object]:
        return {
            "Id": "Metadata/Items/" + key,
            "ItemClass": {"Id": "Body Armour"},
            "ModDomain": ModDomain.ITEM,
            "Name": name,
            "TagsKeys": [{"Id": tag} for tag in tags],
        }

    # The tag alone misses the Morning Star and also covers Runefather's Grasping Mail.
    morning = equipment(
        "Weapons/OneHandWeapons/OneHandMaces/FourOneHandMaceVerisium9", "Morgenstern"
    )
    morning["ItemClass"] = {"Id": "One Hand Mace"}
    mail = equipment("Armours/BodyArmours/FourBodyStrDexInt3Verisium9", "Mailles", "runeforged")
    currency = dict(
        morning,
        Id="Metadata/Items/Currency/CurrencyVerisiumAlloy1",
        ItemClass={"Id": "StackableCurrency"},
        ModDomain=41,
    )
    unrelated = equipment("Armours/BodyArmours/Plain", "Runeforged Replica")
    retired = dict(unrelated, ItemClass={"Id": "NewItem_OLD"})
    prize = equipment("Armours/BodyArmours/PreviousPrize", "Trophy", "demigods")
    parser = object.__new__(ItemsParser)
    items = [morning, mail, currency, unrelated, retired, prize]
    assert _visible(parser, items, BuilderOptions(game=2)) == [
        _row(mail),
        _row(currency),
        _row(unrelated),
    ]
    assert [item for item in items if not _in_skip_list(parser, item)] == [
        mail,
        currency,
        unrelated,
    ]
    if native is not None:
        assert native("item.scope", items, ["items", "skip"]) == [[mail, currency, unrelated]] * 2
