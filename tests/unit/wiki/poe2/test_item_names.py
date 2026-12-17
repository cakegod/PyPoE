"""Only matching names require resolving item classes and exclusion rules."""

from PyPoE.export.options import BuilderOptions
from PyPoE.wiki.poe2.item_constants import EXCLUSIONS
from PyPoE.wiki.poe2.items import ItemsParser


def test_allowing_gems_keeps_explicit_exclusions_local_to_their_class():
    gems = EXCLUSIONS.allowing({"Active Skill Gem"})
    assert EXCLUSIONS.matches("Example", "Active Skill Gem")
    assert not gems.matches("Example", "Active Skill Gem")
    assert gems.matches("Metadata/Items/Gem/SkillGemUnusable", "Active Skill Gem")
    assert gems.matches("skillgemunknown2", "Active Skill Gem")
    assert not gems.matches("skillgemunknown2", "Bow")
    assert not gems.matches("SkillGemUncut1", "UncutSkillGemStackable")
    assert gems.matches("SkillGemUncut2", "UncutSkillGemStackable")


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
    for include in (False, True, False):
        options = BuilderOptions(game=2, include_gems=include)
        expected = [gem] if include else []
        assert list(builder._visible([gem], options)) == expected
