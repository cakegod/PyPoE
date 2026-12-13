"""The default preview is a player-facing card, not the editor's parameter list."""

import pytest

from PyPoE.wiki.poe2.item_infobox import format_item_infobox


@pytest.fixture
def render():
    pytest.importorskip("textual")
    from PyPoE.tui.infobox import render_infobox

    def card(kind, *fields):
        draft = "\n\n".join(format_item_infobox(record) for record in fields)
        return str(render_infobox(kind, draft))

    return card


def test_minimum_level_and_wiki_section_order(render):
    card = render(
        "gem",
        {
            "name": "Fireball",
            "class_id": "Active Skill Gem",
            "gem_format": 3,
            "metadata_id": "Metadata/Items/Gem/SkillGemFireball",
            "size_x": 1,
            "gem_tier": 3,
            "gem_min_level": 3,
            "gem_level_count": 4,
            "gem_tags": "Spell, Projectile, Fire",
            "cast_time": "1.2",
            "gem_static": "field; value\ncost_types; Mana\ncritical_strike_chance; 7\ndamage_multiplier; 100",
            "gem_levels": "level; field; value\n1; cost_amounts; 10\n3; cost_amounts; 14\n4; cost_amounts; 16\n3; level_requirement; 6\n4; level_requirement; 10\n3; intelligence_requirement; 14\n4; intelligence_requirement; 21",
            "gem_description": "Launch a [[Fire]] projectile. [[Effect Consumption|Consumes]] an Infusion.",
            "skill_section1_name": "Projectile",
            "skill_section1_text": "Deals [[Fire]] Damage\nFires 12 [[Projectile]]s",
            "quality_type1_stat_text": "First bonus<br>Second bonus",
            "skill_section2_kind": "support",
            "skill_section2_text": "Support bonus",
            "help_text": "Skills Panel",
        },
    )
    for value in (
        "Level: (3-4)",
        "Cost: (14-16) Mana",
        "Cast Time: 1.20 s",
        "Critical Strike Chance: 7.00%",
        "Requires: Level (6-10), (14-21) Int",
        "Consumes an Infusion",
        "Deals Fire Damage\nFires 12 Projectiles",
        "First bonus\nSecond bonus",
    ):
        assert value in card
    assert (
        card.index("── Projectile")
        < card.index("Quality")
        < card.index("Support bonus")
        < card.index("Skills Panel")
    )
    assert all(
        value not in card
        for value in ("Metadata", "size_x", "Level count", "Attack Damage", "[[", "<br>")
    )


def test_fixed_and_support_gems(render):
    card = render(
        "gem",
        {
            "name": "Fixed",
            "class_id": "Active Skill Gem",
            "gem_format": 3,
            "gem_fixed_level": 14,
            "gem_level_count": 1,
            "gem_levels": "level; field; value\n14; level_requirement; 58",
        },
        {
            "name": "Support",
            "class_id": "Support Skill Gem",
            "intelligence_percent": 100,
            "support_gem_category": "Fire",
            "stat_text": "Supported Skills deal [[Fire]] Damage",
        },
    )
    assert "Level: 14" in card and "Requires: Level 58" in card
    assert "Category: Fire" in card and "Support Requirements: +5 Int" in card
    assert "Supported Skills deal Fire Damage" in card


def test_unique_and_base_properties(render):
    unique = render(
        "unique",
        {
            "name": "Widowhail",
            "base_item": "Crude Bow",
            "explicit1_text": "Increased bonuses",
            "flavour_text": "First<br>Second",
        },
    )
    assert unique.startswith("Widowhail\nCrude Bow")
    assert "Increased bonuses" in unique and "First\nSecond" in unique
    item = render(
        "item",
        {
            "name": "Crude Bow",
            "class_id": "Bow",
            "physical_damage_min": 6,
            "physical_damage_max": 9,
            "attack_speed": 1.2,
        },
    )
    assert "Physical Damage: 6-9" in item and "Attacks per Second: 1.2" in item
