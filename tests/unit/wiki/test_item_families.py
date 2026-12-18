"""Wiki item exceptions are exact IDs, not prefix matches."""

import pytest

from PyPoE.wiki.poe1 import item_constants as poe1
from PyPoE.wiki.poe2 import item_constants as poe2


def test_fragment_titles_use_client_ordinals_and_the_length_of_each_family(monkeypatch):
    from PyPoE.wiki.poe1.items import ItemsParser

    builder = object.__new__(ItemsParser)
    monkeypatch.setattr(ItemsParser, "english_reader", None)
    prefix = "Metadata/Items/UniqueFragments/FragmentUnique"
    for family, count in (("Belt1", 2), ("Staff1", 3), ("Map26", 4), ("NewItem", 5)):
        rows = [
            {
                "Id": f"{prefix}{family}_{i}",
                "ItemClassesKey": {"Id": "UniqueFragment"},
                "Name": family,
            }
            for i in range(count, 0, -1)
        ]
        monkeypatch.setattr(builder, "_items_named", lambda *_, siblings=rows: siblings)
        assert builder._item_rule(rows[-1], "English").suffix == f" (1 of {count})"
        assert builder._item_rule(rows[0], "English").suffix == f" ({count} of {count})"
        assert builder._item_rule(rows[0], "French").suffix is None
        rows.pop(1)
        with pytest.raises(ValueError, match="Incomplete"):
            builder._item_rule(rows[0], "English")


def test_pantheon_titles_use_the_linked_panel_and_ignore_table_order(monkeypatch):
    from PyPoE.wiki.poe1.items import ItemsParser

    class Panel(dict):
        __hash__ = object.__hash__

    def soul(key):
        return {"CapturedVessel": {"Id": key}}

    builder = object.__new__(ItemsParser)
    index = {
        Panel(Id="TheBrineKing", IsMajorGod=True): [
            soul(f"BrineKingUpgrade{i}") for i in (3, 1, 2)
        ],
        Panel(Id="Abberath", IsMajorGod=False): [soul("AbberathUpgrade1")],
    }
    monkeypatch.setattr(builder, "_index_for", lambda *_: index)
    assert (
        builder._soul_titles["BrineKingUpgrade2"].page
        == "Captured Soul (The Brine King upgrade 2 of 3)"
    )
    assert builder._soul_titles["AbberathUpgrade1"].page == "Captured Soul (Abberath upgrade)"


@pytest.mark.parametrize(
    ("excluded", "visible"),
    [
        ("QuestItems/MapUpgrades/MapUpgradeTier8_2", "QuestItems/MapUpgrades/MapUpgradeTier7_2"),
        ("ItemisedCorpses/DeathKnightMid", "ItemisedCorpses/OakMid"),
        ("Gems/SkillGemIcefire", "Gems/SkillGemIceFireNew"),
        ("Gems/SkillGemIceFire", "Gems/SkillGemIcefireNew"),
        ("Gem/SkillGemCallMercenary", "Gems/SkillGemCallMercenary"),
        ("Gems/SupportGemReturn", "Gems/SupportGemReturn2"),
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
    assert rules[prefix + "15"].page is None
    assert rules[prefix + "2"].icon is None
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


def test_gem_variants_are_selected_by_class_instead_of_a_second_list_of_ids():
    from PyPoE.export.options import BuilderOptions
    from PyPoE.wiki.poe2.items import ItemsParser

    builder = object.__new__(ItemsParser)
    gems = [
        {
            "Id": "Metadata/Items/Gem/SkillGemPlayerDefault" + suffix,
            "Name": "Attack",
            "ItemClass": {"Id": "Active Skill Gem"},
        }
        for suffix in ("Spear", "SpearThrow", "Flail", "MaceMace", "AxeAxe", "SwordShield")
    ]
    assert list(builder._visible(gems, BuilderOptions(item_scope="gems"))) == gems
    assert not list(builder._visible(gems, BuilderOptions()))


def test_specialisation_books_and_case_sensitive_item_exceptions():
    rules = poe2.RULES
    prefix = "Metadata/Items/QuestItems/Gallows/"
    hidden, normal = prefix + "Act1/UnaSkillBook", prefix + "Act4/BlindBeastSkillBook"
    assert rules[hidden].icon == rules[normal].icon == "Book of Specialisation"
    assert rules[hidden].suffix == " (The Lost Lute)"
    assert rules[normal].suffix is None
    assert hidden in poe2.EXCLUSIONS.ids
    assert normal not in poe2.EXCLUSIONS.ids
    assert "metadata/Items/QuestItems/Gallows/Act1/UnaSkillBook" not in rules
