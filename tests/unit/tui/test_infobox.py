"""The default preview is a player-facing card, not the editor's parameter list."""

import pytest

from pypoe.wiki.poe2.item_infobox import format_item_infobox
lazy from tests._native import Native

pytest.importorskip("textual")

from typing import TYPE_CHECKING

from pypoe.tui.infobox import render_infobox

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.fixture
def render(native: Native | None) -> Callable[..., str]:
    def card(kind: str, *fields: dict[str, object]) -> str:
        draft = "\n\n".join(format_item_infobox(record) for record in fields)
        result = str(render_infobox(kind, draft))
        if native is not None:
            assert native("terminal.infobox", kind, draft) == result
        return result

    return card


@pytest.mark.shared_native
@pytest.mark.usefixtures("render")
def test_minimum_level_and_wiki_section_order(render: Callable[..., str]) -> None:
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


@pytest.mark.shared_native
@pytest.mark.usefixtures("render")
def test_fixed_and_support_gems(render: Callable[..., str]) -> None:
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
    assert "Level: 14" in card
    assert "Requires: Level 58" in card
    assert "Category: Fire" in card
    assert "Support Requirements: +5 Int" in card
    assert "Supported Skills deal Fire Damage" in card


@pytest.mark.shared_native
@pytest.mark.usefixtures("render")
def test_unique_and_base_properties(render: Callable[..., str]) -> None:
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
    assert "Increased bonuses" in unique
    assert "First\nSecond" in unique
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
    assert "Physical Damage: 6-9" in item
    assert "Attacks per Second: 1.2" in item


@pytest.mark.shared_native
@pytest.mark.usefixtures("render")
def test_ascendancy_gem_zero_cost_and_level_floor(render: Callable[..., str]) -> None:
    card = render(
        "gem",
        {
            "name": "Acidic Concoction",
            "class_id": "Active Skill Gem",
            "gem_format": 3,
            "gem_static": "field; value\ncost_types; Mana\ncost_amounts; 0",
            "gem_levels": "level; field; value\n1; level_requirement; 0\n2; level_requirement; 3",
            "gem_level_count": 2,
            "projectile_speed": 12,
            "equipment_requirement": "[[Unarmed]]",
        },
    )
    assert "Cost: 0 Mana" in card
    assert "Projectile Speed: 12 metres per second" in card
    assert "Requires: Level (1-3)\nRequires: Unarmed" in card


@pytest.mark.shared_native
@pytest.mark.usefixtures("render")
def test_support_threshold_lineage_and_reservation(render: Callable[..., str]) -> None:
    support = {"name": "Support", "class_id": "Support Skill Gem"}
    card = render("gem", support | {"gem_tier": 3, "reservation_multiplier": 110})
    assert "Tier: 3 (Item Level 33)" in card
    assert "Reservation Multiplier: 110%" in card
    assert "Requires: Level" not in card
    lineage = render("gem", support | {"gem_tier": 0, "required_level": 65})
    assert "Requires: Level 65" in lineage
    assert "Item Level" not in lineage


@pytest.mark.shared_native
@pytest.mark.usefixtures("render")
def test_scaled_attributes_cooldown_and_cost_precision(render: Callable[..., str]) -> None:
    fields = {
        "name": "Test",
        "class_id": "Active Skill Gem",
        "gem_format": 3,
        "gem_level_count": 2,
        "gem_static": "field; value\ncost_types; ManaPerMinute\ncost_amounts; 1667\ncooldown; 6\nstored_uses; 2",
        "gem_levels": "level; field; value\n1; level_requirement; 0\n2; level_requirement; 10\n1; intelligence_requirement; 0\n2; intelligence_requirement; 21",
    }
    card = render("gem", fields)
    assert "Cost: 27.78 Mana per second" in card
    assert "Cooldown Time: 6.00 s (2 Times)" in card
    assert "Stored Uses" not in card
    assert "Requires: Level (1-10), (4-21) Int" in card
    fields["gem_static"] = "field; value\nstored_uses; 1"
    assert "Stored Uses" not in render("gem", fields)


@pytest.mark.shared_native
@pytest.mark.usefixtures("render")
def test_gem_support_item_level_prefers_exported_client_value(render: Callable[..., str]) -> None:
    fields = {
        "name": "Support",
        "class_id": "Support Skill Gem",
        "gem_tier": 3,
        "support_item_level": 44,
        "strength_percent": 50,
        "dexterity_percent": 50,
    }
    card = render("gem", fields)
    assert "Tier: 3 (Item Level 44)" in card
    assert "Support Requirements" not in card
    fields.update(
        {
            "support_item_level": 33,
            "dexterity_percent": 60,
            "strength_percent": 40,
        }
    )
    card = render("gem", fields)
    assert "Tier: 3 (Item Level 33)" in card
    assert "Support Requirements: +5 Dex" in card


@pytest.mark.shared_native
@pytest.mark.usefixtures("render")
def test_single_level_requirement_floor_and_scaling_support(render: Callable[..., str]) -> None:
    fields = {
        "name": "Detonate Minion",
        "class_id": "Active Skill Gem",
        "gem_format": 3,
        "gem_level_count": 1,
        "dexterity_percent": 100,
        "gem_levels": "level; field; value\n1; level_requirement; 0\n1; dexterity_requirement; 0",
    }
    assert "Requires: Level 1, 4 Dex" in render("gem", fields)
    fields.update(
        {
            "class_id": "Support Skill Gem",
            "gem_level_count": 20,
            "dexterity_percent": 60,
            "gem_levels": "level; field; value\n1; cost_amounts; 0\n20; cost_amounts; 2",
        }
    )
    card = render("gem", fields)
    assert "Level: (1-20)" in card
    assert "Support Requirements: +5 Dex" in card


@pytest.mark.shared_native
def test_item_template_without_name_reports_value_error(native: Native | None) -> None:
    with pytest.raises(ValueError, match="no name"):
        assert render_infobox("item", "{{Item|class_id=Bow}}")
    if native is not None:
        assert "no name" in native.reject("terminal.infobox", "item", "{{Item|class_id=Bow}}")
