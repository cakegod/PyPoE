"""Wiki item exceptions are exact IDs, not prefix matches."""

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
        ("Hideout/HideoutTotemPoleTest", "Hideout/HideoutTotemPole1Test"),
        ("Hideout/HideoutTotemPole24Test", "Hideout/HideoutTotemPole25Test"),
        ("Gems/SkillGemIcefire", "Gems/SkillGemIceFireNew"),
        ("Gems/SkillGemIceFire", "Gems/SkillGemIcefireNew"),
        ("Gem/SkillGemCallMercenary", "Gems/SkillGemCallMercenary"),
        ("Gems/SupportGemReturn", "Gems/SupportGemReturn2"),
        ("Currency/SanctumCurrencyMindoverMatter", "Currency/SanctumCurrencyMindOverMatter"),
        ("Currency/CurrencyIncubationGemLow", "Currency/CurrencyIncubationGemHigh"),
        ("AtlasUpgrades/AtlasUpgradeCraftable3_8", "AtlasUpgrades/AtlasUpgradeCraftable4_1"),
        ("AtlasUpgrades/AtlasRegionUpgrade4_8", "AtlasUpgrades/AtlasRegionUpgrade4_9"),
        (
            "MicrotransactionItemEffects/MicrotransactionCrystalHelmet",
            "MicrotransactionSkillEffects/MicrotransactionCrystalHelmet",
        ),
        (
            "MicrotransactionCurrency/ProxyFireworksClassic20",
            "MicrotransactionCurrency/ProxyFireworksClassic21",
        ),
        ("Pets/AlchemistCompanionPetTemporary", "Pets/AlchemistCompanionPetExpired"),
    ],
)
def test_poe1_exclusions_do_not_cover_neighbouring_ids(excluded, visible):
    assert "Metadata/Items/" + excluded in poe1.EXCLUSIONS.ids
    assert "Metadata/Items/" + visible not in poe1.EXCLUSIONS.ids


@pytest.mark.parametrize(
    ("effect", "tiers"),
    [
        ("MicrotransactionSkillEffects/MicrotransactionStatueSummonSkeletons", (2, 3, 4)),
        ("MicrotransactionSkillEffects/MicrotransactionAuraEffect", (1, 2, 3, 4)),
        ("MicrotransactionItemEffects/MicrotransactionSoulstealerWings", (1, 2, 3, 4)),
        ("MicrotransactionItemEffects/MicrotransactionZenithBackAttachment", (1, 2, 3)),
        ("MicrotransactionItemEffects/MicrotransactionOrionWings", (1, 2, 3)),
        (
            "MicrotransactionCharacterEffects/MicrotransactionMarakethCharacterEffectUpgrade",
            (1, 2, 3, 4, 5, 6),
        ),
    ],
)
def test_cosmetic_exclusions_match_the_exact_client_tiers(effect, tiers):
    prefix = "Metadata/Items/" + effect
    assert tuple(i for i in range(8) if prefix + str(i) in poe1.EXCLUSIONS.ids) == tiers


def test_hideout_lion_keeps_its_empty_suffix_among_decorations():
    suffixes = poe1.TITLES.suffixes["English"]
    prefix = "Metadata/Items/Hideout/Hideout"
    assert suffixes[prefix + "LightningCoil"] == " (hideout decoration)"
    assert suffixes[prefix + "VaalWhispySmoke"] == " (hideout decoration)"
    assert suffixes[prefix + "LionStatueKneeling"] == ""
    assert suffixes[prefix + "ChurchRuins"] == " (hideout decoration)"


def test_atlas_books_separate_page_titles_sparse_icons_and_exclusions():
    prefix = "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookGeneric"
    pages = poe2.TITLES.pages["English"]
    assert prefix + "1" not in poe2.TITLES.names["English"]
    icons = poe2.TITLES.icons
    assert pages[prefix + "1"] == icons[prefix + "15"] == "Crystalline Core of Knowledge"
    assert prefix + "15" not in pages and prefix + "2" not in icons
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
    suffixes = poe2.TITLES.suffixes["English"]
    visible_gems = poe2.EXCLUSIONS.allowing({"Active Skill Gem"})
    assert suffixes[prefix + "Spear"] == "" and prefix + "SpearThrow" not in suffixes
    assert prefix + "Flail" not in suffixes
    assert suffixes[prefix + "MaceMace"] == suffixes[prefix + "AxeAxe"] == " (dual wield)"
    assert poe2.TITLES.icons[prefix + "Flail"] == poe2.TITLES.icons[prefix + "Bow"] == "Item"
    assert visible_gems.matches(prefix + "AxeAxe", "Active Skill Gem")
    assert not visible_gems.matches(prefix + "MaceMace", "Active Skill Gem")
    assert prefix + "SpearOffHand" not in poe2.TITLES.icons


def test_specialisation_books_and_case_sensitive_skill_exceptions():
    icons = poe2.TITLES.icons
    titles = poe2.TITLES.suffixes["English"]
    prefix = "Metadata/Items/QuestItems/Gallows/"
    hidden, normal = prefix + "Act1/UnaSkillBook", prefix + "Act4/BlindBeastSkillBook"
    assert icons[hidden] == icons[normal] == "Book of Specialisation"
    assert titles[hidden] == " (The Lost Lute)" and normal not in titles
    assert hidden in poe2.EXCLUSIONS.ids and normal not in poe2.EXCLUSIONS.ids
    assert icons["Metadata/Items/Gem/SkillGemAscendanyMetaDeadeyeMarks"] == "Ascendancy"
    assert icons["Metadata/items/Gems/SkillGemStaffUnleash"] == "Item"
    assert "Metadata/Items/Gems/SkillGemStaffUnleash" not in icons
