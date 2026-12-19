"""Only matching names require resolving item classes and exclusion rules."""

import pytest

from PyPoE.export.options import BuilderOptions
from PyPoE.wiki.poe2.item_constants import EXCLUSIONS
from PyPoE.wiki.poe2.items import ItemsParser


def test_base_items_exclude_all_gem_classes_without_excluding_similarly_named_items() -> None:
    assert EXCLUSIONS.matches("Example", "Active Skill Gem")
    assert EXCLUSIONS.matches("SkillGemUncut1", "UncutSkillGemStackable")
    assert EXCLUSIONS.matches("SkillGemUncut2", "UncutSkillGemStackable")
    assert not EXCLUSIONS.matches("SkillGemUnknown2", "Bow")


class NameTable:
    def __init__(self, names: dict[str, object]) -> None:
        self.names = names
        self.index = {}
        self.builds = 0

    def ensure_index(self, column: str) -> None:
        if column not in self.index:
            self.index[column] = self.names
            self.builds += 1


def test_name_lookup_reuses_each_readers_index_and_skips_unrelated_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = object.__new__(ItemsParser)
    first = {"Id": "A", "ItemClass": {"Id": "Bow"}}
    hidden = {"Id": "Metadata/Items/Gem/SkillGemUnknown", "ItemClass": {"Id": "Active Skill Gem"}}
    second = {"Id": "B", "ItemClass": {"Id": "Boots"}}
    english = NameTable({"Alpha": [first, hidden], "Unrelated": [{}]})
    french = NameTable({"Alpha": [second]})

    monkeypatch.setattr(parser, "rr", {"BaseItemTypes.dat64": english}, raising=False)
    assert parser._items_named(parser.rr, "Alpha") == [first]
    assert parser._items_named(parser.rr, "Missing") == []
    assert english.builds == 1

    monkeypatch.setattr(parser, "rr", {"BaseItemTypes.dat64": french})
    assert parser._items_named(parser.rr, "Alpha") == [second]
    assert french.builds == 1


def test_gem_visibility_belongs_to_the_current_export() -> None:
    builder = object.__new__(ItemsParser)
    gem = {"Id": "Example", "Name": "Gem", "ItemClass": {"Id": "Active Skill Gem"}}
    item = {"Id": "Ordinary", "Name": "Bow", "ItemClass": {"Id": "Bow"}}
    hidden = dict(gem, Name="[DNT] Reserved")
    for gems in (False, True, False):
        options = BuilderOptions(game=2, item_scope="gems" if gems else "items")
        assert list(builder._visible([gem, item, hidden], options)) == [gem if gems else item]


def test_base_families_use_client_ids_and_tags_in_every_language() -> None:
    from PyPoE.game.constants.poe2 import MOD_DOMAIN

    def equipment(key: str, name: str, *tags: str) -> dict[str, object]:
        return {
            "Id": "Metadata/Items/" + key,
            "ItemClass": {"Id": "Body Armour"},
            "ModDomain": MOD_DOMAIN.ITEM,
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
    assert list(parser._visible(items, BuilderOptions(game=2))) == [mail, currency, unrelated]
    assert [item for item in items if not parser._in_skip_list(item)] == [mail, currency, unrelated]
