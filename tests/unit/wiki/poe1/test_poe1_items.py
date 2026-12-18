"""Check complete item templates on a local PoE 1 build."""

from __future__ import annotations

from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

import pytest

from PyPoE.export.options import BuilderOptions
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.areas import AreaParser
from PyPoE.wiki.poe1.items import ItemsParser
from PyPoE.wiki.wikitext import find_template


def test_excluded_classes_never_enter_item_builders(tmp_path: Path) -> None:
    options = BuilderOptions(game=1, data_dir=str(tmp_path))
    parser = ItemsParser(tmp_path, options)
    for kind in (
        "HideoutDoodad",
        "Microtransaction",
        "NecropolisPack",
        "Incubator",
        "DelveSocketableCurrency",
    ):
        item = {"Id": "Metadata/Items/Test", "ItemClassesKey": {"Id": kind}}
        assert not list(parser._visible([item], options))
    assert parser._exclusions.classes.isdisjoint(parser._cls_map)


def test_scarabs_and_invocations_use_client_tags_and_actions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parser = ItemsParser(tmp_path, BuilderOptions(game=1, data_dir=str(tmp_path)))
    fragment = {"ItemClassesKey": {"Id": "MapFragment"}, "Id": "Metadata/Items/Scarabs/New"}
    assert parser._in_skip_list(dict(fragment, TagsKeys=[{"Id": "scarab"}]))
    assert not parser._in_skip_list(dict(fragment, TagsKeys=[]))

    class Currency(dict[str, object]):
        rowid: int = 1

    item = Currency(ItemClassesKey={"Id": "StackableCurrency"}, Id="Metadata/Items/Currency/New")
    currency: dict[str, object] = {"Action": "corrupt_relic"}

    def index_for(*_: object) -> dict[int, dict[str, object]]:
        return {1: currency}

    monkeypatch.setattr(parser, "_index_for", index_for)
    assert parser._in_skip_list(item)
    currency["Action"] = "other"
    assert not parser._in_skip_list(item)


@pytest.mark.parametrize("language", ["English", "French"])
def test_opening_an_item_export_does_not_preload_game_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, language: str
) -> None:
    monkeypatch.setattr(parser, "get_language", lambda: language)
    args = BuilderOptions(game=1, data_dir=str(tmp_path))
    source = ItemsParser(tmp_path, args)
    assert not source.rr.open_files
    assert not source.tc.open_files
    assert source.tc.language == language
    assert (source.english_reader is source.rr) == (language == "English")
    assert source.english_reader.specification is source.specification


@pytest.fixture(scope="module")
def item_parser(poe1_data: Path) -> ItemsParser:
    args = BuilderOptions(game=1, data_dir=str(poe1_data), store_images=False)
    return ItemsParser(base_path=poe1_data, parsed_args=args)


@pytest.mark.parametrize(
    "name",
    [
        "Jade Amulet",
        "Monkey Paw Talisman",
        "Avian Twins Talisman",
        "Gold Ring",
        "Rustic Sash",
        "Prismatic Jewel",
        "Assassin's Mitts",
        "Soldier Boots",
        "Oiled Coat",
        "Sallet",
        "Steel Kite Shield",
        "Sharktooth Arrow Quiver",
        "Gemini Claw",
        "Sai",
        "Tornado Wand",
        "Gladius",
        "Vaal Rapier",
        "Vaal Hatchet",
        "Auric Mace",
        "Harbinger Bow",
        "Foul Staff",
        "Reaver Sword",
        "Vaal Axe",
        "Terror Maul",
        "Void Sceptre",
        "Fishing Rod",
        "Vortex",
        "Summon Stone Golem",
        "Vaal Haste",
        "Eviscerate",
        "Lightning Trap",
        "Pyroclast Mine",
        "Chance to Poison Support",
        "Cast On Critical Strike Support",
        "Trap Support",
        "Vaal Orb",
        "The Void",
        "Colossal Life Flask",
        "Diamond Flask",
        "Silver Flask",
        "Jade Flask",
        "Mortal Grief",
        "Offering to the Goddess",
        "Golden Key",
        "Bane of the Loyal",
    ],
)
def test_local_item_templates(name: str, item_parser: ItemsParser) -> None:
    args = BuilderOptions(
        name=(name,), store_images=False, format="template", english_file_link=True
    )
    pages = item_parser.by_name(args)
    assert pages
    for page in pages:
        fields = find_template(page.text, "Item")["kwargs"]
        assert fields["name"]
        assert fields["class_id"]
        # Transfigured gems identify the shared base separately from their skill.
        if "base_item_id" in fields:
            assert fields["skill_id"]
            assert fields["base_item_id"].startswith("Metadata/Items/")
        else:
            assert fields["metadata_id"].startswith("Metadata/Items/")


def test_essence_lists_only_exceptions_before_their_category_and_item_fallbacks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Essence(dict[str, object]):
        def __missing__(self, key: str) -> object:
            return None

    labels = {
        "EssenceModLevelRestriction": {"Text": "Maximum {0}"},
        "EssenceCategoryWand": {"Text": "Wands"},
        "EssenceCategoryBoots": {"Text": "Boots"},
        "EssenceCategoryArmour": {"Text": "Armour"},
        "EssenceCategoryOther": {"Text": "Other {0}"},
    }
    source = object.__new__(ItemsParser)
    tables = {"ClientStrings.dat64": Namespace(index={"Id": labels})}
    monkeypatch.setattr(source, "rr", tables, raising=False)
    monkeypatch.setattr(source, "_get_stats", lambda mod: [mod])
    essence: dict[str, object] = Essence(
        ItemLevelRestriction=12,
        Display_Items_ModsKey="Core",
        Display_Wand_ModsKey="Power",
        Display_Bow_ModsKey="Core",
        Display_Armour_ModsKey="Defence",
        Display_Gloves_ModsKey="Defence",
        Display_Boots_ModsKey="Speed",
    )
    fields: dict[str, object] = {"description": "Intro"}
    assert source._essence_extra(fields, None, essence)
    assert fields == {
        "is_essence": True,
        "description": (
            "Intro<br>Maximum 12<br><br>Wands: Power<br>Boots: Speed"
            "<br>Other Armour: Defence<br>Other Items: Core"
        ),
    }
    fields = {}
    assert source._essence_extra(fields, None, Essence(ItemLevelRestriction=0))
    assert fields == {"is_essence": True}


def test_area_atlas_without_flavour_text_is_safe(monkeypatch: pytest.MonkeyPatch) -> None:
    class Row(dict[str, object]):
        __hash__ = object.__hash__

    source = object.__new__(AreaParser)
    area = Row(SpawnWeight_TagsKeys=[], SpawnWeight_Values=[])
    monkeypatch.setattr(source, "_index_for", lambda table, column: {area: [{"FlavourText": None}]})
    record = SimpleNamespace(fields={})
    source._annotate(area, record)
    assert record.fields == {}


def test_tattoo_incomplete_data_is_not_silently_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Row(dict[str, object]):
        __hash__ = object.__hash__

    source = object.__new__(ItemsParser)
    item = Row(Id="Metadata/Items/Tattoos/Missing")
    data = Row(Set=Row(Qualifier="", Name="Tattoo"), Override=Row(), Tribe=3)
    monkeypatch.setattr(source, "_index_for", lambda *_: {item: [data]})
    with pytest.raises(ValueError, match=r"Incomplete tattoo data.*Missing"):
        source._tattoo({}, item)


def test_tattoo_does_not_shadow_builtin_set(monkeypatch: pytest.MonkeyPatch) -> None:
    class Row(dict[str, object]):
        __hash__ = object.__hash__

    source = object.__new__(ItemsParser)
    source.lang = "English"
    monkeypatch.setattr(
        source,
        "tc",
        {
            "stat_descriptions.csd": SimpleNamespace(
                get_translation=lambda *args, **kwargs: SimpleNamespace(lines=[])
            )
        },
        raising=False,
    )
    item = Row()
    data = Row(
        Set=Row(Qualifier="", Name="Tattoo"),
        Override=Row(
            Limit=None, RequiresAdjacent=0, MaxAdjacent=0, Stats=[], StatValues=[], Effect=None
        ),
        Tribe=3,
    )
    monkeypatch.setattr(source, "_index_for", lambda *_: {item: [data]})
    fields: dict[str, object] = {}
    assert source._tattoo(fields, item)
    assert fields == {"tattoo_target": "Tattoo", "tattoo_tribe": 3, "description": ""}
