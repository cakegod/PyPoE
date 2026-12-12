import pytest

from PyPoE.wiki.poe2.gem_comparison import projection_fields
from PyPoE.wiki.poe2.gem_infobox import compact_gem, format_gem_infobox, gem_table_rows
from PyPoE.wiki.wikitext import find_template


def test_compact_fields_preserve_order_zero_missing_and_named_wikitext():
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
            "static_stat2_id": "hidden",
            "static_stat2_value": 0,
            "quality_type1_stat_text": "Quality (+0.5%)",
        }
    ) == {
        "gem_format": 2,
        "name": "Gem",
        "gem_level_text": "\nlevel; text\n1; [[Link|text]]; {{Template|a=b}}",
        "quality_type1_stat_text": "Quality (+0.5%)",
        "gem_levels": "\nlevel; level_requirement; cost_amounts\n1; 0; 11, 0\n2; ; 13, 2",
        "gem_stats": "\nlevel; slot; stat; value\n2; 1; some_stat_+%; -9\n0; 2; hidden; 0",
    }


def test_uncut_gem_does_not_invent_progression():
    assert compact_gem({"name": "Uncut Skill Gem"}) == {"gem_format": 2, "name": "Uncut Skill Gem"}


def test_compact_gem_rejects_nonconsecutive_presence_flags():
    with pytest.raises(ValueError, match="consecutive levels"):
        compact_gem({"level1": True, "level3": True})


def test_indented_export_keeps_item_arguments_and_wiki_markup():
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
    text = format_gem_infobox(data)
    assert text.startswith("{{Item\n    |gem_format = 2\n    |name = Gem\n")
    for block, first, second in (
        ("gem_levels", ["level", "cost_amounts"], ["1", "0"]),
        ("gem_stats", ["level", "slot", "stat", "value"], ["1", "1", "some_stat", "-1"]),
    ):
        start = text.index(f"    |{block} =\n")
        header, row = text[start:].splitlines()[1:3]
        assert header.startswith(" " * 8) and row.startswith(" " * 8)
        if block == "gem_levels":
            assert row == "        1 ; 0"
        else:
            assert header.index(";") == row.index(";")
        assert [cell.strip() for cell in header.split(";")] == first
        assert [cell.strip() for cell in row.split(";")] == second
    assert (
        "    |skill_section1_text =\n        [[Physical|Phys]] damage\n        A second line\n"
        in text
    )
    result = find_template(text, "Item")
    assert not result["args"] and set(result["kwargs"]) == data.keys()


def test_other_tables_preserve_order_and_leave_multiline_wikitext_named():
    fields = compact_gem(
        {
            "level1": True,
            "level2": True,
            "level1_stat_text": "[[A|B]]; {{C|value=1}}",
            "level2_stat_text": "A line\nA second line",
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
    found = find_template(format_gem_infobox(fields), "Item")["kwargs"]
    assert found["level2_stat_text"] == "A line\nA second line"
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
        ["type", "slot", "stat", "value"],
        ["1", "2", "negative_+%", "-250"],
        ["1", "1", "empty_bonus", "0"],
    ]


def test_stat_breaks_and_numeric_alignment_preserve_projection():
    data = {
        "quality_type1_stat_text": "First<br>[[Second|2]]",
        "gem_levels": "level; level_requirement; cost_amounts\n1; ; 0\n10; 36; 15",
    }
    text = format_gem_infobox(data)
    assert "        First<br>\n        [[Second|2]]" in text
    assert "         1 ;    ;  0\n        10 ; 36 ; 15" in text
    assert projection_fields(find_template(text, "Item")["kwargs"]) == projection_fields(data)
