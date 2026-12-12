"""Check complete item templates on a local PoE 1 build."""

from argparse import Namespace

import pytest

from PyPoE.game.constants import VERSION
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.items import ItemsParser
from PyPoE.wiki.wikitext import find_template


@pytest.mark.parametrize("language", ["English", "French"])
def test_opening_an_item_export_does_not_preload_game_files(tmp_path, monkeypatch, language):
    monkeypatch.setattr(parser, "get_language", lambda: language)
    args = Namespace(data_root=tmp_path, dat_version=VERSION.GENERATED)
    source = ItemsParser(tmp_path, args)
    assert not source.rr.open_files
    assert not source.tc.open_files
    assert source.tc.language == language
    assert (source.english_reader is source.rr) == (language == "English")
    assert source.english_reader.specification is source.specification


@pytest.fixture(scope="module")
def item_parser(poe1_data, poe_version):
    args = Namespace(data_root=poe1_data, dat_version=poe_version, store_images=False)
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
    args = Namespace(name=[name], store_images=False, format="template", english_file_link=True)
    pages = item_parser.by_name(args)
    assert pages
    for page in pages:
        fields = find_template(page["text"](), "Item")["kwargs"]
        assert fields["name"]
        assert fields["class_id"]
        # Transfigured gems identify the shared base separately from their skill.
        if "base_item_id" in fields:
            assert fields["skill_id"]
            assert fields["base_item_id"].startswith("Metadata/Items/")
        else:
            assert fields["metadata_id"].startswith("Metadata/Items/")
