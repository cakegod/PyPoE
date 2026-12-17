"""Check complete item templates on a local PoE 1 build."""

from argparse import Namespace

import pytest

from PyPoE.export.options import BuilderOptions
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.items import ItemsParser
from PyPoE.wiki.wikitext import find_template


def test_excluded_classes_never_enter_item_builders(tmp_path):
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


def test_scarabs_and_invocations_use_client_tags_and_actions(tmp_path, monkeypatch):
    parser = ItemsParser(tmp_path, BuilderOptions(game=1, data_dir=str(tmp_path)))
    fragment = {"ItemClassesKey": {"Id": "MapFragment"}, "Id": "Metadata/Items/Scarabs/New"}
    assert parser._in_skip_list(dict(fragment, TagsKeys=[{"Id": "scarab"}]))
    assert not parser._in_skip_list(dict(fragment, TagsKeys=[]))

    class Currency(dict):
        rowid = 1

    item = Currency(ItemClassesKey={"Id": "StackableCurrency"}, Id="Metadata/Items/Currency/New")
    currency = {"Action": "corrupt_relic"}
    monkeypatch.setattr(parser, "_index_for", lambda *_: {1: currency})
    assert parser._in_skip_list(item)
    currency["Action"] = "other"
    assert not parser._in_skip_list(item)


@pytest.mark.parametrize("language", ["English", "French"])
def test_opening_an_item_export_does_not_preload_game_files(tmp_path, monkeypatch, language):
    monkeypatch.setattr(parser, "get_language", lambda: language)
    args = BuilderOptions(game=1, data_dir=str(tmp_path))
    source = ItemsParser(tmp_path, args)
    assert not source.rr.open_files
    assert not source.tc.open_files
    assert source.tc.language == language
    assert (source.english_reader is source.rr) == (language == "English")
    assert source.english_reader.specification is source.specification


@pytest.fixture(scope="module")
def item_parser(poe1_data):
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
def test_local_item_templates(name, item_parser):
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


def test_essence_lists_only_exceptions_before_their_category_and_item_fallbacks(monkeypatch):
    class Essence(dict):
        def __missing__(self, key):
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
    essence = Essence(
        ItemLevelRestriction=12,
        Display_Items_ModsKey="Core",
        Display_Wand_ModsKey="Power",
        Display_Bow_ModsKey="Core",
        Display_Armour_ModsKey="Defence",
        Display_Gloves_ModsKey="Defence",
        Display_Boots_ModsKey="Speed",
    )
    fields = {"description": "Intro"}
    assert source._essence_extra(fields, None, essence)
    assert fields == {
        "is_essence": True,
        "description": (
            "Intro<br>Maximum 12<br><br>Wands: Power<br>Boots: Speed"
            "<br>Other Armour: Defence<br>Other Items: Core"
        ),
    }
