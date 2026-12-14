"""Numbered wiki exceptions are exact IDs, not prefix matches."""

import pytest

from PyPoE.wiki.poe1 import item_constants as poe1
from PyPoE.wiki.poe2 import item_constants as poe2


def test_fragment_titles_use_the_number_of_pieces_in_each_family():
    suffixes = poe1.TITLES.suffixes["English"]
    prefix = "Metadata/Items/UniqueFragments/FragmentUnique"
    assert suffixes[prefix + "Belt1_1"] == " (1 of 2)"
    assert suffixes[prefix + "Staff1_3"] == " (3 of 3)"
    assert suffixes[prefix + "Map26_4"] == " (4 of 4)"
    assert prefix + "Belt1_3" not in suffixes


@pytest.mark.parametrize(
    ("excluded", "visible"),
    [
        ("MicrotransactionCurrency/MysteryBox3x3", "MicrotransactionCurrency/GiftBox3x3"),
        (
            "MicrotransactionCurrency/HiddenItem3x2Ritual",
            "MicrotransactionCurrency/HiddenItem3x3Ritual",
        ),
        ("QuestItems/MapUpgrades/MapUpgradeTier8_2", "QuestItems/MapUpgrades/MapUpgradeTier7_2"),
        ("Scarabs/ScarabBreachNew6", "Scarabs/ScarabBreach5"),
        ("Scarabs/ScarabMisc11", "Scarabs/ScarabMisc12"),
        ("ItemisedCorpses/DeathKnightMid", "ItemisedCorpses/OakMid"),
    ],
)
def test_poe1_exclusions_do_not_cover_neighbouring_ids(excluded, visible):
    assert "Metadata/Items/" + excluded in poe1.EXCLUSIONS.ids
    assert "Metadata/Items/" + visible not in poe1.EXCLUSIONS.ids


def test_atlas_books_separate_display_names_sparse_icons_and_exclusions():
    prefix = "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookGeneric"
    names = poe2.TITLES.names["English"]
    icons = poe2.TITLES.icons
    assert names[prefix + "1"] == icons[prefix + "15"] == "Crystalline Core of Knowledge"
    assert prefix + "15" not in names and prefix + "2" not in icons
    assert [i for i in range(1, 17) if prefix + str(i) in poe2.EXCLUSIONS.ids] == list(range(2, 16))


@pytest.mark.parametrize("items", [poe1, poe2])
def test_shared_legacy_fragments_have_a_fixed_upper_bound(items):
    prefix = "Metadata/Items/MapFragments/VaalFragment1_"
    assert items.EXCLUSIONS.matches(prefix + "4", "MapFragment")
    assert not items.EXCLUSIONS.matches(prefix + "5", "MapFragment")
