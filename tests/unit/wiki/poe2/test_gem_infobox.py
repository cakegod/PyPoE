from collections import UserDict
from typing import TYPE_CHECKING, Protocol, cast

import pytest

from pypoe.game.schemas import load_for_poe2_patch
from pypoe.game.source.builds import DEFAULT_BUILD
from pypoe.wiki.poe2.gems.comparison import projection_fields
from pypoe.wiki.poe2.gems.infobox import (
    ATTRIBUTE_FLOOR,
    SUPPORT_ATTRIBUTE_BONUS,
    compact_gem,
    decode_gem,
    gem_table_rows,
    support_item_level,
)
from pypoe.wiki.poe2.item_infobox import format_item_infobox
from pypoe.wiki.poe2.items import ItemsParser
from pypoe.wiki.wikitext import find_template
lazy from pypoe.game.formats.dat import Table

from ._access import get_attribute, set_attribute
from ._checks import expect_result

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

THREE = 3
SUPPORT_LEVEL = 33
HIGH_SUPPORT_LEVEL = 45
TABLE_ROWS = 4


class _GemTables(Protocol):
    def add(self, name: str, *rows: Mapping[str, object]) -> Table: ...
    def __getitem__(self, name: str) -> Table: ...
    def __delitem__(self, name: str) -> None: ...


def _private(obj: object, name: str) -> object:
    return get_attribute(obj, name)


@pytest.mark.ported("gem_format.goose")
def test_compact_fields_preserve_order_zero_missing_and_named_wikitext() -> None:
    assert compact_gem(
        {
            "name": "Gem",
            "level1": True,
            "level1_level_requirement": 0,
            "level1_cost_amounts": "11, 0",
            "level1_stat_text": "[[Link|text]]; {{Template|a=b}}",
            "level2": True,
            "level2_cost_amounts": "13, 2",
            "level2_stat1_id": "some_stat_+%",
            "level2_stat1_value": -9,
            "static_stat1_id": "hidden",
            "static_stat1_value": 0,
            "quality_type1_stat_text": "Quality (+0.5%)",
        }
    ) == {
        "gem_format": 1,
        "name": "Gem",
        "gem_level_text": "\nlevel; text\n1; [[Link|text]]; {{Template|a=b}}",
        "quality_type1_stat_text": "Quality (+0.5%)",
        "gem_level_count": 2,
        "gem_levels": "\nlevel; field; value\n1; level_requirement; 0\n1; cost_amounts; 11, 0\n2; cost_amounts; 13, 2",
        "gem_stats": "\nlevel; slot; value; stat_id\nstatic; 1; 0; hidden\n2; 1; -9; some_stat_+%",
    }


@pytest.mark.ported("gem_format.goose")
def test_uncut_gem_does_not_invent_progression() -> None:
    assert compact_gem({"name": "Uncut Skill Gem"}) == {"gem_format": 1, "name": "Uncut Skill Gem"}


@pytest.mark.shared_native("gem.support_item_level")
@pytest.mark.usefixtures("check_native_calls")
def test_support_tooltip_rules_share_fallbacks_and_prefer_exported_level() -> None:
    assert support_item_level({}, "1") is None
    assert support_item_level({}, "3") == "33"
    assert support_item_level({"support_item_level": "44"}, "3") == "44"
    assert support_item_level({"support_item_level": "bad"}, "5") == "55"
    assert (ATTRIBUTE_FLOOR, SUPPORT_ATTRIBUTE_BONUS) == (4, 5)


@pytest.mark.ported("gems.goose")
def test_support_unlock_level_comes_from_uncut_gem_tier_rows(
    dat_tables: Callable[..., _GemTables],
) -> None:
    tables = dat_tables(load_for_poe2_patch(DEFAULT_BUILD))
    tiers = tables.add(
        "UncutGemTiers.dat64",
        {
            "ItemClass": {"Id": "UncutSupportGemStackable"},
            "Tier": 1,
            "BaseItemTypes": {"DropLevel": 1},
        },
        {
            "ItemClass": {"Id": "UncutSupportGemStackable"},
            "Tier": 3,
            "BaseItemTypes": {"DropLevel": 33},
        },
        {
            "ItemClass": {"Id": "UncutSkillGemStackable"},
            "Tier": 3,
            "BaseItemTypes": {"DropLevel": 9},
        },
        {
            "ItemClass": {"Id": "UncutSupportGemStackable"},
            "Tier": 4,
            "BaseItemTypes": {"DropLevel": 45},
        },
    )
    assert tiers.table_rows == TABLE_ROWS
    parser = ItemsParser.__new__(ItemsParser)
    set_attribute(parser, "rr", tables)
    support_level = cast("Callable[[object], int | None]", _private(parser, "_support_item_level"))
    assert support_level(1) is None
    assert support_level(3) == SUPPORT_LEVEL
    assert support_level(4) == HIGH_SUPPORT_LEVEL
    assert support_level(2) is None
    assert support_level("bad") is None
    del tables["UncutGemTiers.dat64"]
    assert support_level(3) is None


@pytest.mark.shared_native("ItemsParser._gem_effect")
@pytest.mark.usefixtures("compare_builders")
def test_gem_effect_emits_support_item_level_from_client_data(
    dat_tables: Callable[..., _GemTables], monkeypatch: pytest.MonkeyPatch
) -> None:
    tables = dat_tables(load_for_poe2_patch(DEFAULT_BUILD))
    tiers = tables.add(
        "UncutGemTiers.dat64",
        {
            "ItemClass": {"Id": "UncutSupportGemStackable"},
            "Tier": 3,
            "BaseItemTypes": {"DropLevel": 33},
        },
    )
    support_gems = tables.add("SupportGems.dat64")
    assert tiers.table_rows == 1
    assert support_gems.table_rows == 0

    class Row(UserDict[str, object]):
        rowid: int = 0

    parser = ItemsParser.__new__(ItemsParser)
    set_attribute(parser, "rr", tables)
    set_attribute(parser, "_parsed_args", None)

    def no_skill(**_kwargs: object) -> None:
        return None

    monkeypatch.setattr(parser, "skill", no_skill)
    skill_gem = Row(
        CraftingLevel=3,
        MinLevelReq=1,
        StrengthRequirementPercent=0,
        DexterityRequirementPercent=0,
        IntelligenceRequirementPercent=100,
    )
    gem_type: dict[str, object] = {
        "Id": "SupportPrism",
        "Name": "Support Prism",
        "GemTags": [],
        "GrantedEffect": {"Id": "SupportPrismPlayer", "IsSupport": True},
        "AdditionalGrantedEffects": [],
        "SupportText": "",
    }
    infobox: dict[str, object] = {"metadata_id": "Metadata/Items/Gems/SupportPrism"}
    gem_effect = cast(
        "Callable[[dict[str, object], object, object, object], bool]",
        _private(parser, "_gem_effect"),
    )
    assert gem_effect(infobox, {"Name": "Support Prism"}, skill_gem, gem_type)
    assert infobox["support_item_level"] == SUPPORT_LEVEL
    assert infobox["gem_tier"] == THREE


@pytest.mark.shared_native("gem.compact_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_compact_gem_rejects_nonconsecutive_presence_flags() -> None:
    with pytest.raises(ValueError, match="consecutive levels"):
        expect_result(compact_gem({"level1": True, "level3": True}))


@pytest.mark.shared_native("gem.compact_gem", "gem.format_item_infobox")
@pytest.mark.usefixtures("check_native_calls")
def test_flush_left_export_keeps_item_arguments_and_wiki_markup() -> None:
    data = compact_gem(
        {
            "name": "Gem",
            "skill_section1_name": "Melee",
            "skill_section1_text": "[[Physical|Phys]] damage\nA second line",
            "level1": True,
            "level1_cost_amounts": 0,
            "level1_stat1_id": "some_stat",
            "level1_stat1_value": -1,
        }
    )
    text = format_item_infobox(data)
    assert text.startswith("{{Item\n|gem_format = 1\n|name = Gem\n")
    for block, first, second in (
        ("gem_levels", ["level", "field", "value"], ["1", "cost_amounts", "0"]),
    ):
        start = text.index(f"|{block} =\n")
        header, row = text[start:].splitlines()[1:3]
        assert header == header.lstrip()
        assert row == row.lstrip()
        assert [i for i, char in enumerate(header) if char == ";"] == [
            i for i, char in enumerate(row) if char == ";"
        ]
        assert [cell.strip() for cell in header.split(";")] == first
        assert [cell.strip() for cell in row.split(";")] == second
    assert "|skill_section1_text =\n[[Physical|Phys]] damage\nA second line\n" in text
    result = find_template(text, "Item")
    assert not result["args"]
    assert set(result["kwargs"]) == data.keys()


@pytest.mark.shared_native("gem.compact_gem", "gem.format_item_infobox", "gem.gem_table_rows")
@pytest.mark.usefixtures("check_native_calls")
def test_other_tables_preserve_order_and_leave_quality_wikitext_named() -> None:
    fields = compact_gem(
        {
            "level1": True,
            "level2": True,
            "level1_stat_text": "[[A|B]]; {{C|value=1}}",
            "static_cost_types": "Mana, Life",
            "static_cost_amounts": "0, 9",
            "static_spirit_reservation_flat": 0,
            "quality_type1_stat_text": "Quality prose; [[A|B]]",
            "quality_type1_stat2_id": "negative_+%",
            "quality_type1_stat2_value": -250,
            "quality_type1_stat1_id": "empty_bonus",
            "quality_type1_stat1_value": 0,
        }
    )
    found = find_template(format_item_infobox(fields), "Item")["kwargs"]
    assert found["gem_level_count"] == "2"
    assert "gem_levels" not in found
    assert found["quality_type1_stat_text"] == "Quality prose; [[A|B]]"
    assert gem_table_rows("gem_level_text", found["gem_level_text"]) == [
        ["level", "text"],
        ["1", "[[A|B]]; {{C|value=1}}"],
    ]
    assert gem_table_rows("gem_static", found["gem_static"]) == [
        ["field", "value"],
        ["cost_types", "Mana, Life"],
        ["cost_amounts", "0, 9"],
        ["spirit_reservation_flat", "0"],
    ]
    assert gem_table_rows("gem_quality_stats", found["gem_quality_stats"]) == [
        ["quality_type", "slot", "value", "stat_id"],
        ["1", "1", "0", "empty_bonus"],
        ["1", "2", "-250", "negative_+%"],
    ]


@pytest.mark.shared_native("gem.format_item_infobox", "gem.projection_fields")
@pytest.mark.usefixtures("check_native_calls")
def test_stat_breaks_and_numeric_alignment_preserve_projection() -> None:
    data = {
        "quality_type1_stat_text": "First<br>[[Second|2]]",
        "gem_levels": "level; level_requirement; cost_amounts\n1; ; 0\n10; 36; 15",
    }
    text = format_item_infobox(data)
    assert "\nFirst<br>\n[[Second|2]]" in text
    assert (
        "\nlevel ; level_requirement ; cost_amounts\n1     ;                   ; 0\n10    ; 36                ; 15"
        in text
    )
    assert projection_fields(find_template(text, "Item")["kwargs"]) == projection_fields(data)


@pytest.mark.ported("gems.goose")
def test_item_fields_are_contiguous_without_collapsing_authored_paragraphs() -> None:
    text = format_item_infobox(
        {"tags": "quest_item, default", "flavour_text": "First line.\n\nSecond paragraph."}
    )
    assert text == (
        "{{Item\n|tags = quest_item, default\n|flavour_text = First line.\n\nSecond paragraph.\n}}"
    )


@pytest.mark.shared_native("gem.format_item_infobox", "gem.projection_fields")
@pytest.mark.usefixtures("check_native_calls")
def test_group_order_and_explicit_fields() -> None:
    fields = {
        "quality_type1_stat_text": "Bonus",
        "skill_section10_text": "Ten",
        "skill_section2_text": "Two",
        "skill_section2_name": "Heading",
        "gem_tier": "0",
        "support_item_level": "11",
        "cast_time": "0",
        "class_id": "Active Skill Gem",
        "name": "Example",
        "gem_format": "2",
        "metadata_id": "Metadata/Example",
        "rarity_id": "normal",
        "active_skill_name": "Example",
        "gem_levels": "level\n1",
        "editor_note": "Keep",
    }
    text = format_item_infobox(fields)
    assert text == format_item_infobox(dict(reversed(fields.items())))
    assert "|active_skill_name = Example" in text
    assert "|rarity_id = normal" in text
    assert text.index("gem_tier") < text.index("support_item_level") < text.index("cast_time")
    assert (
        text.index("skill_section2_name")
        < text.index("skill_section2_text")
        < text.index("skill_section10_text")
    )
    assert "\n\n" not in text
    args = find_template(text, "Item")["kwargs"]
    assert projection_fields(args) == projection_fields(fields)
    overrides = format_item_infobox(
        fields | {"rarity_id": "unique", "active_skill_name": "Another"}
    )
    assert "|rarity_id = unique" in overrides
    assert "|active_skill_name = Another" in overrides


@pytest.mark.shared_native("gem.format_item_infobox", "gem.projection_fields")
@pytest.mark.usefixtures("check_native_calls")
def test_level_text_is_explicit_even_when_all_numbers_match_stats() -> None:
    fields = {
        "gem_format": "2",
        "gem_levels": "level\n1\n2\n3",
        "gem_stats": "level; slot; stat; value\n1; 1; cold_+%; 0\n2; 1; cold_+%; 5\n3; 1; cold_+%; 7",
        "gem_level_text": "level; text\n1; Deals 0% Cold\n2; Deals 5% Cold\n3; Deals 7% Cold",
    }
    text = format_item_infobox(fields)
    assert "|gem_level_text =" in text
    assert projection_fields(find_template(text, "Item")["kwargs"]) == projection_fields(fields)


@pytest.mark.shared_native(
    "gem.decode_gem", "gem.format_item_infobox", "gem.gem_table_rows", "gem.projection_fields"
)
@pytest.mark.usefixtures("check_native_calls")
def test_sparse_levels_reordered_stats_and_literal_text() -> None:
    data = {
        "gem_format": "3",
        "gem_level_count": "20",
        "gem_stats": "level;slot;value;stat_id\n2;2;4;cold\nstatic;1;0;flag\n2;1;-3;fire",
        "gem_level_text": "level;text\n1; A<br> sentence; literal<br>",
        "gem_levels": "level;field;value\n1;level_requirement;0",
    }
    args = find_template(format_item_infobox(data), "Item")["kwargs"]
    assert projection_fields(args) == projection_fields(data)
    assert projection_fields(args)["gem_levels[20]"] == "True"
    assert projection_fields(args)["gem_level_text[1]"] == "A<br> sentence; literal<br>"
    assert gem_table_rows("gem_stats", decode_gem(args)["gem_stats"])[1:] == [
        ["0", "1", "flag", "0"],
        ["2", "1", "fire", "-3"],
        ["2", "2", "cold", "4"],
    ]


@pytest.mark.ported("gem_format.goose")
def test_legacy_grouped_stats_remain_readable() -> None:
    assert gem_table_rows("gem_stats", "stat_id\nlevel;slot;value\nflag\nstatic;1;0")[1] == [
        "0",
        "1",
        "flag",
        "0",
    ]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("gem_format", "4"),
        ("gem_format", "2"),
        ("gem_stats", "level;slot;value;stat_id\nstatic;1;0.5;flag"),
        ("gem_static", "field;value\ncost_amounts;1,0.5"),
        ("gem_levels", "level;field;value\n1;level_requirement;1.4"),
        ("gem_level_count", "201"),
        ("level1_stat_text", "old"),
        ("gem_levels", "level;field;value\n1;duration;1\n1;duration;2"),
        ("gem_levels", "level;field;value\n1;unknown;1"),
        ("gem_levels", "level;field;value\n1;duration;1e9999"),
        ("gem_levels", "level;field;value\n1;duration;"),
        ("gem_level_text", "level;text\n2;outside"),
        ("gem_level_text", "level;text\n1;one\n1;two"),
        ("gem_stats", "level;slot;value;stat_id\n1;1;0;a\n1;3;0;b"),
        ("gem_stats", "level;slot;value;stat_id\n1;1;0;a\n1;1;0;b"),
        ("gem_stats", "level;slot;value;stat_id\n1;1;0;a\n1;2;0;a"),
        ("gem_stats", "level;slot;value;stat_id\nlevel;slot;value;stat_id"),
        ("gem_quality_stats", "quality_type;slot;value;stat_id\n2;1;0;a"),
    ],
)
@pytest.mark.parametrize("version", ["1", "3"])
@pytest.mark.ported("gem_format.goose")
def test_invalid_flat_table(key: str, value: object, version: str) -> None:
    with pytest.raises(ValueError, match=key):
        expect_result(decode_gem({"gem_format": version, "gem_level_count": "1"} | {key: value}))


@pytest.mark.shared_native("gem.compact_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_multiline_level_text_is_not_silently_normalized() -> None:
    with pytest.raises(ValueError, match="single-line"):
        expect_result(compact_gem({"level1": True, "level1_stat_text": "a\nb"}))


@pytest.mark.parametrize(
    "bad", ["1;1;2", "flag\n0;1;0", "flag\nstatic;1;", "flag\nother\n1;1;0", "flag"]
)
@pytest.mark.ported("gem_format.goose")
def test_invalid_stat_group(bad: str) -> None:
    with pytest.raises(ValueError, match="gem_stats"):
        expect_result(gem_table_rows("gem_stats", "stat_id\nlevel; slot; value\n" + bad))


@pytest.mark.shared_native("gem.compact_gem", "gem.format_item_infobox", "gem.projection_fields")
@pytest.mark.usefixtures("check_native_calls")
def test_literal_pipe_cannot_inject_an_item_argument_next_to_wiki_markup() -> None:
    text = "[[Cold|Ice]] |name=Fake {{Bonus|1}}"
    data = compact_gem({"name": "Real", "level1": True, "level1_stat_text": text})
    args = find_template(format_item_infobox(data), "Item")["kwargs"]
    assert args["name"] == "Real"
    assert projection_fields(args)["gem_level_text[1]"] == text


@pytest.mark.shared_native("gem.decode_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_missing_version_cannot_drop_sparse_level_count() -> None:
    with pytest.raises(ValueError, match="requires gem_format"):
        expect_result(decode_gem({"gem_level_count": 1}))


@pytest.mark.ported("gem_format.goose")
def test_fixed_gem_has_one_row_at_its_actual_level() -> None:
    data = compact_gem(
        {
            "gem_fixed_level": 14,
            "level14": True,
            "level14_level_requirement": 58,
            "level14_stat1_id": "flag",
            "level14_stat1_value": 1,
        }
    )
    assert data["gem_level_count"] == 1
    fields = projection_fields(find_template(format_item_infobox(data), "Item")["kwargs"])
    assert fields["gem_levels[14].level_requirement"] == "58"
    assert fields["gem_stats[14].flag"] == "1"
    assert "gem_levels[1]" not in fields
    with pytest.raises(ValueError, match="sole level"):
        expect_result(compact_gem({"gem_fixed_level": 14, "level1": True}))
    for change in (
        {"gem_level_count": 2},
        {"gem_fixed_level": 0},
        {"gem_fixed_level": 201},
        {"gem_min_level": 2},
        {"gem_fixed_level": 12},
    ):
        with pytest.raises(ValueError, match=r"gem_fixed_level|unknown level"):
            expect_result(decode_gem(data | change))
