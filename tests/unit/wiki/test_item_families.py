"""Wiki item exceptions are exact IDs, not prefix matches."""

from collections.abc import Iterator, Mapping
from typing import TYPE_CHECKING, Protocol, cast, override

import pytest

from pypoe.export.options import BuilderOptions
from pypoe.wiki.poe1 import item_constants as poe1
from pypoe.wiki.poe1.items import ItemsParser as Poe1Items
from pypoe.wiki.poe2 import item_constants as poe2
from pypoe.wiki.poe2.items import ItemsParser as Poe2Items
lazy from tests._native import Native

if TYPE_CHECKING:
    from pypoe.wiki.item_rules import ItemRule
    from pypoe.wiki.selection import ItemExclusions, Row


def _attr(obj: object, name: str) -> object:
    return cast("object", getattr(obj, name))


def _row(value: object) -> Row:
    return cast("Row", value)


def _rows(value: object) -> list[Row]:
    return cast("list[Row]", value)


class _ItemConstants(Protocol):
    EXCLUSIONS: ItemExclusions
    RULES: Mapping[str, ItemRule]


@pytest.mark.shared_native
def test_fragment_titles_use_client_ordinals_and_the_length_of_each_family(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    builder = object.__new__(Poe1Items)
    monkeypatch.setattr(Poe1Items, "english_reader", None)
    prefix = "Metadata/Items/UniqueFragments/FragmentUnique"
    for family, count in (("Belt1", 2), ("Staff1", 3), ("Map26", 4), ("NewItem", 5)):
        rows: list[dict[str, object]] = [
            {
                "Id": f"{prefix}{family}_{i}",
                "ItemClassesKey": {"Id": "UniqueFragment"},
                "Name": family,
            }
            for i in range(count, 0, -1)
        ]

        def items_named(
            *args: object, siblings: list[dict[str, object]] = rows
        ) -> list[dict[str, object]]:
            del args
            return siblings

        monkeypatch.setattr(builder, "_items_named", items_named)
        assert builder.item_rule(_row(rows[-1]), "English").suffix == f" (1 of {count})"
        assert builder.item_rule(_row(rows[0]), "English").suffix == f" ({count} of {count})"
        assert builder.item_rule(_row(rows[0]), "French").suffix is None
        if native is not None:
            assert native("item.fragments", rows, "English") == [
                f" ({i} of {count})" for i in range(count, 0, -1)
            ]
            assert native("item.fragments", rows, "French") == [None] * count
        assert rows.pop(1) is not None
        if native is not None:
            assert "Incomplete" in native.reject("item.fragments", rows, "English")
        with pytest.raises(ValueError, match="Incomplete"):
            pytest.fail(str(builder.item_rule(_row(rows[0]), "English")))


@pytest.mark.shared_native
def test_pantheon_titles_use_the_linked_panel_and_ignore_table_order(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Panel(Mapping[str, object]):
        _values: dict[str, object]

        def __init__(self, **values: object) -> None:
            self._values = values

        @override
        def __hash__(self) -> int:
            return object.__hash__(self)

        @override
        def __getitem__(self, key: str) -> object:
            return self._values[key]

        @override
        def __iter__(self) -> Iterator[str]:
            return iter(self._values)

        @override
        def __len__(self) -> int:
            return len(self._values)

    def soul(key: str) -> dict[str, object]:
        return {"CapturedVessel": {"Id": key}}

    builder = object.__new__(Poe1Items)
    index: dict[object, list[dict[str, object]]] = {
        Panel(Id="TheBrineKing", IsMajorGod=True): [
            soul(f"BrineKingUpgrade{i}") for i in (3, 1, 2)
        ],
        Panel(Id="Abberath", IsMajorGod=False): [soul("AbberathUpgrade1")],
    }

    def index_for(*args: object) -> dict[object, list[dict[str, object]]]:
        del args
        return index

    monkeypatch.setattr(builder, "_index_for", index_for)
    titles = cast("dict[str, ItemRule]", _attr(builder, "_soul_titles"))
    assert titles["BrineKingUpgrade2"].page == "Captured Soul (The Brine King upgrade 2 of 3)"
    assert titles["AbberathUpgrade1"].page == "Captured Soul (Abberath upgrade)"
    if native is not None:
        assert native("item.souls", [[dict(panel), souls] for panel, souls in index.items()]) == {
            key: rule.page for key, rule in titles.items()
        }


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
@pytest.mark.shared_native
def test_poe1_exclusions_do_not_cover_neighbouring_ids(
    native: Native | None, excluded: str, visible: str
) -> None:
    assert "Metadata/Items/" + excluded in poe1.EXCLUSIONS.ids
    assert "Metadata/Items/" + visible not in poe1.EXCLUSIONS.ids
    if native is not None:
        assert native("item.excluded", 1, "Metadata/Items/" + excluded) is True
        assert native("item.excluded", 1, "Metadata/Items/" + visible) is False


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
@pytest.mark.shared_native
def test_poe1_cosmetics_are_filtered_by_class_not_folder(
    native: Native | None, path: str, kind: str, *, excluded: bool
) -> None:
    assert poe1.EXCLUSIONS.matches("Metadata/Items/" + path, kind) is excluded
    if native is not None:
        assert native("item.excluded", 1, "Metadata/Items/" + path, kind) == excluded


@pytest.mark.shared_native
def test_atlas_books_separate_page_titles_sparse_icons_and_exclusions(
    native: Native | None,
) -> None:
    prefix = "Metadata/Items/QuestItems/SkillBooks/AtlasSkillBookGeneric"
    rules = poe2.RULES
    assert rules[prefix + "1"].name is None
    assert rules[prefix + "1"].page == rules[prefix + "15"].icon == "Crystalline Core of Knowledge"
    assert rules[prefix + "15"].page is None
    assert rules[prefix + "2"].icon is None
    assert [i for i in range(1, 17) if prefix + str(i) in poe2.EXCLUSIONS.ids] == list(range(2, 16))
    if native is not None:
        for i in range(1, 17):
            name = prefix + str(i)
            assert native("item.excluded", 2, name) is (2 <= i <= 15)
            if name in rules:
                rule = rules[name]
                assert native("item.rule", name) == [rule.name, rule.page, rule.icon, rule.suffix]


@pytest.mark.parametrize("items", [poe1, poe2])
@pytest.mark.shared_native
def test_shared_legacy_fragments_have_a_fixed_upper_bound(
    native: Native | None, items: _ItemConstants
) -> None:
    prefix = "Metadata/Items/MapFragments/VaalFragment1_"
    assert items.EXCLUSIONS.matches(prefix + "4", "MapFragment")
    assert not items.EXCLUSIONS.matches(prefix + "5", "MapFragment")
    if native is not None:
        game = 1 if items is poe1 else 2
        assert native("item.excluded", game, prefix + "4", "MapFragment") is True
        assert native("item.excluded", game, prefix + "5", "MapFragment") is False


@pytest.mark.parametrize("items", [poe1, poe2])
@pytest.mark.shared_native
def test_heist_test_equipment_is_excluded_in_both_clients(
    native: Native | None, items: _ItemConstants
) -> None:
    for kind in ("Tool", "Weapon", "Utility", "Reward"):
        prefix = "Metadata/Items/Heist/HeistEquipment" + kind
        assert prefix + "Test" in items.EXCLUSIONS.ids
        assert prefix + "1" not in items.EXCLUSIONS.ids
    if native is not None:
        game = 1 if items is poe1 else 2
        for kind in ("Tool", "Weapon", "Utility", "Reward"):
            prefix = "Metadata/Items/Heist/HeistEquipment" + kind
            assert native("item.excluded", game, prefix + "Test") is True
            assert native("item.excluded", game, prefix + "1") is False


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
@pytest.mark.shared_native
def test_poe2_exclusions_do_not_cover_neighbouring_ids(
    native: Native | None, excluded: str, visible: str
) -> None:
    assert "Metadata/Items/" + excluded in poe2.EXCLUSIONS.ids
    assert "Metadata/Items/" + visible not in poe2.EXCLUSIONS.ids
    if native is not None:
        assert native("item.excluded", 2, "Metadata/Items/" + excluded) is True
        assert native("item.excluded", 2, "Metadata/Items/" + visible) is False


@pytest.mark.shared_native
def test_gem_variants_are_selected_by_class_instead_of_a_second_list_of_ids(
    native: Native | None,
) -> None:
    builder = object.__new__(Poe2Items)
    gems: list[dict[str, object]] = [
        {
            "Id": "Metadata/Items/Gem/SkillGemPlayerDefault" + suffix,
            "Name": "Attack",
            "ItemClass": {"Id": "Active Skill Gem"},
        }
        for suffix in ("Spear", "SpearThrow", "Flail", "MaceMace", "AxeAxe", "SwordShield")
    ]
    assert list(builder.visible(_rows(gems), BuilderOptions(item_scope="gems"))) == gems
    assert not list(builder.visible(_rows(gems), BuilderOptions()))
    if native is not None:
        assert native("item.visible", 2, gems, "gems") == list(range(len(gems)))
        assert native("item.visible", 2, gems, "") == []


@pytest.mark.shared_native
def test_specialisation_books_and_case_sensitive_item_exceptions(native: Native | None) -> None:
    rules = poe2.RULES
    prefix = "Metadata/Items/QuestItems/Gallows/"
    hidden, normal = prefix + "Act1/UnaSkillBook", prefix + "Act4/BlindBeastSkillBook"
    assert rules[hidden].icon == rules[normal].icon == "Book of Specialisation"
    assert rules[hidden].suffix == " (The Lost Lute)"
    assert rules[normal].suffix is None
    assert hidden in poe2.EXCLUSIONS.ids
    assert normal not in poe2.EXCLUSIONS.ids
    assert "metadata/Items/QuestItems/Gallows/Act1/UnaSkillBook" not in rules
    if native is not None:
        for name in (hidden, normal):
            rule = rules[name]
            assert native("item.rule", name) == [rule.name, rule.page, rule.icon, rule.suffix]
            assert native("item.excluded", 2, name) is (name == hidden)
        assert native("item.rule", "metadata/Items/QuestItems/Gallows/Act1/UnaSkillBook") is None
