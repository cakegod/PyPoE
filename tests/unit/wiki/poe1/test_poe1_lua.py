from argparse import Namespace
from types import SimpleNamespace

from PyPoE.wiki.poe1.lua import HarvestParser, LuaFormatter, MinimapIconsParser, MonsterPackParser


class Row(dict):
    rowid = 4


class PackRow(dict):
    __hash__ = object.__hash__


def test_minimap_modules_keep_file_and_result_order(monkeypatch):
    parser = object.__new__(MinimapIconsParser)
    monkeypatch.setattr(
        parser,
        "rr",
        {"MinimapIcons.dat64": [Row(Id="portal"), Row(Id="new-waypoint")]},
        raising=False,
    )

    rows, lookup = parser.main(Namespace())

    assert rows["out_file"] == "minimap_icons.lua"
    assert lookup == {
        "text": 'local data = {\n\tportal = 5, \n\t["new-waypoint"] = 5, \n}\nreturn data',
        "out_file": "minimap_icons_lookup.lua",
        "wiki_page": [{"page": "Module:Minimap/minimap_icons_lookup", "condition": None}],
        "wiki_message": "Minimap data exporter",
        "data_pages": None,
    }


def test_harvest_extra_page_is_nested_under_module_target(monkeypatch):
    indexable = SimpleNamespace(ensure_index=lambda name: None)
    parser = object.__new__(HarvestParser)
    monkeypatch.setattr(
        parser,
        "rr",
        {
            "BaseItemTypes.dat64": indexable,
            "Words.dat64": indexable,
            "HarvestCraftOptions.dat64": [],
        },
        raising=False,
    )

    (result,) = parser.main(Namespace())

    assert result["wiki_page"] == [
        {
            "page": "Module:Harvest/harvest_crafting_options",
            "condition": None,
            "data_pages": ["Template:Harvest/cargo/harvest_crafting_options/store_data_1"],
        }
    ]
    assert result["data_pages"] is None


def test_monster_pack_module_keeps_custom_titles_and_lua_newlines(monkeypatch):
    pack = PackRow(Id="pack", Name="Pack", Description="One\nTwo", PackLeader2="", Mod=None)
    parser = object.__new__(MonsterPackParser)
    monkeypatch.setattr(
        parser,
        "rr",
        {
            "MonsterPacks.dat64": [],
            "NecropolisPacks.dat64": [pack],
            "CorpseTypeTags.dat64": [],
            "ItemisedNecropolisPacks.dat64": [],
        },
        raising=False,
    )
    monkeypatch.setattr(parser, "_index_for", lambda *args: {pack: []})

    results = parser.main(Namespace())

    assert [r["out_file"] for r in results] == [
        "monster_packs.lua",
        "necropolis_packs.lua",
        "necropolis_pack_lookup.lua",
    ]
    assert results[1]["wiki_page"] == [{"page": "Module:Necropolis_packs/data", "condition": None}]
    assert 'description = "One\\n* Two"' in results[1]["text"]


def test_compact_lua_preserves_legacy_separators_and_escaping():
    data = {"tags": [False, 'a"\r\nb'], 2: True}
    assert LuaFormatter.format_value(data, newline=False) == (
        '{tags = {false, "a\\"<br>b"}["2"] = true}'
    )
