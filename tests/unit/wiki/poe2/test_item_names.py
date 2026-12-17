"""Only matching names require resolving item classes and exclusion rules."""

from PyPoE.export.options import BuilderOptions
from PyPoE.wiki.poe2.item_constants import EXCLUSIONS
from PyPoE.wiki.poe2.items import ItemsParser


def test_base_items_exclude_all_gem_classes_without_excluding_similarly_named_items():
    assert EXCLUSIONS.matches("Example", "Active Skill Gem")
    assert EXCLUSIONS.matches("SkillGemUncut1", "UncutSkillGemStackable")
    assert EXCLUSIONS.matches("SkillGemUncut2", "UncutSkillGemStackable")
    assert not EXCLUSIONS.matches("SkillGemUnknown2", "Bow")


class NameTable:
    def __init__(self, names):
        self.names = names
        self.index = {}
        self.builds = 0

    def ensure_index(self, column):
        if column not in self.index:
            self.index[column] = self.names
            self.builds += 1


def test_name_lookup_reuses_each_readers_index_and_skips_unrelated_rows(monkeypatch):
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


def test_gem_visibility_belongs_to_the_current_export():
    builder = object.__new__(ItemsParser)
    gem = {"Id": "Example", "Name": "Gem", "ItemClass": {"Id": "Active Skill Gem"}}
    item = {"Id": "Ordinary", "Name": "Bow", "ItemClass": {"Id": "Bow"}}
    hidden = dict(gem, Name="[DNT] Reserved")
    for gems in (False, True, False):
        options = BuilderOptions(game=2, gem_inventory=gems)
        assert list(builder._visible([gem, item, hidden], options)) == [gem if gems else item]
