"""Wiki item exceptions are exact IDs, not prefix matches."""

import pytest

from PyPoE.wiki.poe1 import item_constants as poe1
from PyPoE.wiki.poe2 import item_constants as poe2


def test_fragment_titles_use_the_number_of_pieces_in_each_family():
    rules = poe1.RULES
    prefix = "Metadata/Items/UniqueFragments/FragmentUnique"
    assert rules[prefix + "Belt1_1"].suffix == " (1 of 2)"
    assert rules[prefix + "Staff1_3"].suffix == " (3 of 3)"
    assert rules[prefix + "Map26_4"].suffix == " (4 of 4)"
    assert prefix + "Belt1_3" not in rules


@pytest.mark.parametrize(
    ("excluded", "visible"),
    [
        ("QuestItems/MapUpgrades/MapUpgradeTier8_2", "QuestItems/MapUpgrades/MapUpgradeTier7_2"),
        ("Scarabs/ScarabBreachNew6", "Scarabs/ScarabBreach5"),
        ("Scarabs/ScarabMisc11", "Scarabs/ScarabMisc12"),
        ("ItemisedCorpses/DeathKnightMid", "ItemisedCorpses/OakMid"),
        ("Gems/SkillGemIcefire", "Gems/SkillGemIceFireNew"),
        ("Gems/SkillGemIceFire", "Gems/SkillGemIcefireNew"),
        ("Gem/SkillGemCallMercenary", "Gems/SkillGemCallMercenary"),
        ("Gems/SupportGemReturn", "Gems/SupportGemReturn2"),
        ("Currency/SanctumCurrencyMindoverMatter", "Currency/SanctumCurrencyMindOverMatter"),
        ("Currency/CurrencyIncubationGemLow", "Currency/CurrencyIncubationGemHigh"),
        ("AtlasUpgrades/AtlasUpgradeCraftable3_8", "AtlasUpgrades/AtlasUpgradeCraftable4_1"),
        ("AtlasUpgrades/AtlasRegionUpgrade4_8", "AtlasUpgrades/AtlasRegionUpgrade4_9"),
    ],
)
def test_poe1_exclusions_do_not_cover_neighbouring_ids(excluded, visible):
    assert "Metadata/Items/" + excluded in poe1.EXCLUSIONS.ids
    assert "Metadata/Items/" + visible not in poe1.EXCLUSIONS.ids


@pytest.mark.parametrize(
    ("path", "kind", "excluded"),
    [
        ("Hideout/HideoutLightningCoil", "HideoutDoodad", True),
        ("Hideout/MTXSnakeOil", "InstanceLocalItem", False),
        ("MicrotransactionCurrency/HiddenItem3x2Ritual", "HiddenItem", True),
        ("MicrotransactionCurrency/GiftBox3x2", "GiftBox", True),
        ("MicrotransactionCurrency/MicrotransactionMysteryBoxWrapper", "Microtransaction", True),
        ("MicrotransactionCurrency/MicrotransactionTencentEventCoin4", "StackableCurrency", True),
    ],
)
def test_poe1_cosmetics_are_filtered_by_class_not_folder(path, kind, excluded):
    assert poe1.EXCLUSIONS.matches("Metadata/Items/" + path, kind) is excluded


def test_atlas_books_separate_page_titles_sparse_icons_and_exclusions():
    prefix = "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookGeneric"
    rules = poe2.RULES
    assert rules[prefix + "1"].name is None
    assert rules[prefix + "1"].page == rules[prefix + "15"].icon == "Crystalline Core of Knowledge"
    assert rules[prefix + "15"].page is None and rules[prefix + "2"].icon is None
    assert [i for i in range(1, 17) if prefix + str(i) in poe2.EXCLUSIONS.ids] == list(range(2, 16))


@pytest.mark.parametrize("items", [poe1, poe2])
def test_shared_legacy_fragments_have_a_fixed_upper_bound(items):
    prefix = "Metadata/Items/MapFragments/VaalFragment1_"
    assert items.EXCLUSIONS.matches(prefix + "4", "MapFragment")
    assert not items.EXCLUSIONS.matches(prefix + "5", "MapFragment")


@pytest.mark.parametrize("items", [poe1, poe2])
def test_heist_test_equipment_is_excluded_in_both_clients(items):
    for kind in ("Tool", "Weapon", "Utility", "Reward"):
        prefix = "Metadata/Items/Heist/HeistEquipment" + kind
        assert prefix + "Test" in items.EXCLUSIONS.ids
        assert prefix + "1" not in items.EXCLUSIONS.ids


@pytest.mark.parametrize(
    ("excluded", "visible"),
    [
        ("Gems/SkillGemCastWhileChannelling", "Gem/SkillGemCastWhileChannelling"),
        ("Currency/CurrencyItemiseCapturedMonster", "Currency/CurrencyItemizeCapturedMonster"),
        (
            "Currency/CurrencyItemisedCapturedMonster",
            "Currency/CurrencyItemisedCapturedMonsterShard",
        ),
        ("Currency/CurrencyUpgradeToRareShard", "Currency/CurrencyUpgradeToRare"),
        ("Currency/CurrencyKiwiFeather", "Currency/CurrencyKiwiFeather1"),
        ("MapFragments/UberUberElderVaultKey", "MapFragments/UberElderVaultKey"),
        ("MapFragments/340VaultKey", "MapFragments/341VaultKey"),
    ],
)
def test_poe2_exclusions_do_not_cover_neighbouring_ids(excluded, visible):
    assert "Metadata/Items/" + excluded in poe2.EXCLUSIONS.ids
    assert "Metadata/Items/" + visible not in poe2.EXCLUSIONS.ids


def test_default_attack_icons_do_not_decide_title_or_visibility():
    prefix = "Metadata/Items/Gem/SkillGemPlayerDefault"
    rules = poe2.RULES
    visible_gems = poe2.EXCLUSIONS.allowing({"Active Skill Gem"})
    assert rules[prefix + "Spear"].suffix == "" and rules[prefix + "SpearThrow"].suffix is None
    assert rules[prefix + "Flail"].suffix is None
    assert rules[prefix + "MaceMace"].suffix == rules[prefix + "AxeAxe"].suffix == " (dual wield)"
    assert rules[prefix + "Flail"].icon == rules[prefix + "Bow"].icon == "Item"
    assert visible_gems.matches(prefix + "AxeAxe", "Active Skill Gem")
    assert not visible_gems.matches(prefix + "MaceMace", "Active Skill Gem")
    assert prefix + "SpearOffHand" not in rules


def test_specialisation_books_and_case_sensitive_skill_exceptions():
    rules = poe2.RULES
    prefix = "Metadata/Items/QuestItems/Gallows/"
    hidden, normal = prefix + "Act1/UnaSkillBook", prefix + "Act4/BlindBeastSkillBook"
    assert rules[hidden].icon == rules[normal].icon == "Book of Specialisation"
    assert rules[hidden].suffix == " (The Lost Lute)" and rules[normal].suffix is None
    assert hidden in poe2.EXCLUSIONS.ids and normal not in poe2.EXCLUSIONS.ids
    assert rules["Metadata/Items/Gem/SkillGemAscendanyMetaDeadeyeMarks"].icon == "Ascendancy"
    assert rules["Metadata/items/Gems/SkillGemStaffUnleash"].icon == "Item"
    assert "Metadata/Items/Gems/SkillGemStaffUnleash" not in rules
