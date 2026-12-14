from argparse import Namespace
from types import SimpleNamespace

import pytest

from PyPoE.wiki.poe1.lua import (
    HarvestParser,
    HeistParser,
    LuaFormatter,
    MercenariesParser,
    MinimapIconsParser,
    MonsterPackParser,
)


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
    assert "leader =" not in results[1]["text"]
    pack["PackLeader2"] = "One\n<white>{Heading}\nPack Leader\n\nDetail\n<red>{Last}"
    assert (
        'leader = "One\\n* {{c|white|Heading}}\\nPack Leader\\n\\n** Detail\\n** {{c|red|Last}}"'
        in parser.main(Namespace())[1]["text"]
    )


def test_heist_preserves_raw_stat_values_but_translates_every_integer(monkeypatch):
    def translate(stats, values, *, full_result):
        assert stats == ["a", "b"] and values == [2, -3, 5] and full_result
        return SimpleNamespace(lines=["example"])

    class Values(list):
        def __getitem__(self, i):
            # A later lookup must observe the replacement, not a cached value list.
            npc["StatValues"] = [2.5, -3.25, 5]
            return super().__getitem__(i)

    npc = Row(
        MonsterVarietiesKey=Row(Id="Npc"),
        SkillLevel_HeistJobsKeys=[],
        HeistNPCStatsKeys=[Row(StatsKey=Row(Id="a")), Row(StatsKey=Row(Id="b"))],
        StatValues=Values([2.5]),
    )
    parser = object.__new__(HeistParser)
    tables = {"HeistAreas.dat64": [], "HeistJobs.dat64": [], "HeistNPCs.dat64": [npc]}
    cache = {"stat_descriptions.csd": SimpleNamespace(get_translation=translate)}
    monkeypatch.setattr(parser, "tc", cache, raising=False)
    monkeypatch.setattr(parser, "rr", tables, raising=False)
    modules = {page["out_file"]: page["text"] for page in parser.main(Namespace())}
    assert 'stat_text = "example"' in modules["heist_npcs.lua"]
    stats = " ".join(modules["heist_npc_stats.lua"].split())
    assert stats.count('npc_id = "Npc"') == 2
    assert 'stat_id = "a", value = 2.5' in stats and 'stat_id = "b", value = -3.25' in stats

    npc["StatValues"] = [1]
    with pytest.raises(IndexError):
        parser.main(Namespace())


@pytest.mark.parametrize(
    ("table", "column", "role"),
    [("Skills", "HouseIcon", "skill"), ("Supports", "GemIcon", "support")],
)
@pytest.mark.parametrize("failure", ["lookup", "conversion", None])
def test_mercenary_icon_read_conversion_and_write_order(monkeypatch, table, column, role, failure):
    class Icon(str):
        # Keep the subtype through extension removal and basename extraction.
        def replace(self, *args):
            return Icon(super().replace(*args))

        def __getitem__(self, key):
            return Icon(super().__getitem__(key))

        def __str__(self):
            if failure == "conversion":
                raise OSError("conversion")
            return self

        def __format__(self, spec):
            return "wrong filename"

    class LazyIcon(Row):
        reads = 0

        def __getitem__(self, key):
            if key != column:
                return super().__getitem__(key)
            self.reads += 1
            if self.reads == 3 and failure == "lookup":
                raise OSError("lookup")
            return Icon("Art/Icon.dds") if self.reads == 1 else "Art/Fresh.dds"

    parser = object.__new__(MercenariesParser)
    tables = {
        f"Mercenary{name}.dat64": []
        for name in ("Classes", "Builds", "BuildExtraStats", "Skills", "Supports")
    }
    tables[f"Mercenary{table}.dat64"].append(LazyIcon(Id="support", Stats=[]))
    events = []
    source = SimpleNamespace(get_file=lambda path: events.append(path) or b"icon")
    monkeypatch.setattr(parser, "rr", tables, raising=False)
    monkeypatch.setattr(parser, "_image_init", lambda _: None)
    monkeypatch.setattr(parser, "_img_path", "", raising=False)
    monkeypatch.setattr(parser, "file_system", source, raising=False)
    monkeypatch.setattr(parser, "_write_dds", lambda **kw: events.append(kw["out_path"]))

    args = Namespace(store_images=True)
    if failure:
        with pytest.raises(OSError, match=failure):
            parser.main(args)
        assert events == ([] if failure == "lookup" else ["Art/Fresh.dds"])
    else:
        parser.main(args)
        assert events == ["Art/Fresh.dds", f"Icon mercenary {role} icon.dds"]


def test_compact_lua_preserves_legacy_separators_and_escaping():
    data = {"tags": [False, 'a"\r\nb'], 2: True}
    assert LuaFormatter.format_value(data, newline=False) == (
        '{tags = {false, "a\\"<br>b"}["2"] = true}'
    )
