from types import SimpleNamespace
from typing import TYPE_CHECKING, cast
from unittest.mock import MagicMock, Mock

import pytest

from pypoe.wiki.poe2.minion_commands import command_target, is_command
from pypoe.wiki.poe2.skill_properties import effect_properties

from ._access import get_attribute

if TYPE_CHECKING:
    from pypoe.game.formats.dat import DatRecord, IndexMap


def record(**fields: object) -> DatRecord:
    return cast("DatRecord", cast("object", fields))


def index(row: object) -> SimpleNamespace:
    return SimpleNamespace(only=lambda: row)


def stats(*flags: str, **values: object) -> dict[str, object]:
    return {
        "ImplicitStats": [{"Id": flag} for flag in flags],
        "ConstantStats": [{"Id": key} for key in values],
        "ConstantStatsValues": list(values.values()),
    }


@pytest.mark.ported("skills.goose")
def test_command_uses_zero_based_offset_among_commandable_actions_only() -> None:
    def command(**values: object) -> DatRecord:
        return record(
            Id="CommandWaterDjinnESRechargePlayer",
            MinionType={"Id": "DjinnWater"},
            ActiveSkill={"Id": "command_minion"},
            StatSet=stats(**values),
        )

    first = {"StatSet": stats("is_commandable_skill")}
    second = {"StatSet": stats("is_commandable_skill")}
    monster = {"GrantedEffects": [first, None, {"StatSet": stats("attack")}, second]}
    table = SimpleNamespace(
        ensure_index=Mock(),
        index={"Id": {"Metadata/Monsters/MarakethWaterDjinn/WaterDjinn": index(monster)}},
    )
    rr = MagicMock()
    get_item = cast("Mock", get_attribute(rr, "__getitem__"))
    get_item.return_value = table
    assert is_command(command())
    assert command_target(rr, command()) is first
    assert command_target(rr, command(command_minion_skill_index_offset=1)) is second
    for offset in (-1, 2):
        assert command_target(rr, command(command_minion_skill_index_offset=offset)) is None


@pytest.mark.shared_native("skills.effect_properties")
@pytest.mark.usefixtures("check_native_calls")
def test_command_cost_uses_client_units_and_omits_action_timings() -> None:
    command = record(CostTypes=[{"FormatText": "{0} Mana per second", "Divisor": 60}])
    strings = cast("IndexMap", {"ItemDisplaySkillGemManaCost": index({"Text": "Cost"})})
    times = [record(Level=3, CostAmounts=[600]), record(Level=1, CostAmounts=[300])]
    levels = [record(GemLevel=1), record(GemLevel=3)]
    assert effect_properties(command, times, levels, strings, command=True) == [
        "Cost: (5-10) Mana per second"
    ]
    assert effect_properties(command, times[:1], levels, strings, command=True) == []


@pytest.mark.shared_native("skills.effect_properties")
@pytest.mark.usefixtures("check_native_calls")
def test_triggered_attack_uses_supported_levels_and_client_hint() -> None:
    attack = record(ActiveSkill={"ActiveSkillTypes": [{"Id": "Attack"}]})
    strings = cast(
        "IndexMap",
        {
            key: index({"Text": text})
            for key, text in {
                "Level": "Level",
                "ItemDisplaySkillGemLevelWillCopyGemLevelFromParent": "Scales with socketed gem",
                "ItemDisplaySkillGemAttackDamageEffectiveness": "Attack Damage",
                "PercentageOfBase": "{0}% of base",
            }.items()
        },
    )
    levels = [
        record(GemLevel=n, BaseMultiplier=m, AttackCritChance=0, SpellCritChance=0)
        for n, m in ((1, -6000), (20, 4500))
    ]
    assert effect_properties(attack, [], levels, strings, copied=True) == [
        "Level: (1-20)",
        "Scales with socketed gem",
        "Attack Damage: (40-145)% of base",
    ]


@pytest.mark.ported("gems.goose")
def test_variable_cooldown_charges_use_both_level_endpoints() -> None:
    strings = cast(
        "IndexMap",
        {
            "ItemDisplaySkillGemCooldownTime": index({"Text": "Cooldown Time"}),
            "ItemDisplaySkillGemCooldownValueCount": index({"Text": "{0}s ({1} uses)"}),
        },
    )
    levels = [record(GemLevel=n) for n in (1, 20)]
    timing = [record(Level=n, Cooldown=150, StoredUses=uses) for n, uses in ((20, 4), (1, 3))]
    result = effect_properties(record(ActiveSkill=None, CostTypes=[]), timing, levels, strings)
    assert result == ["Cooldown Time: 0.15s ((3-4) uses)"]


@pytest.mark.ported("gems.goose")
def test_ball_lightning_secondary_crit_uses_parent_offset() -> None:
    from pypoe.wiki.poe2.skill_properties import section_critical_chance

    strings = cast(
        "IndexMap",
        {"ItemDisplaySkillGemCriticalStrikeChance": index({"Text": "Critical Hit Chance"})},
    )
    parent = record(SpellCritChance=900)
    child = record(SpellCritChance=-200)
    assert section_critical_chance([child], [parent], strings) == "Critical Hit Chance: 7%"
    assert not section_critical_chance([child], [None], strings)


@pytest.mark.ported("gems.goose")
def test_socketed_support_has_its_own_cooldown_and_cost_multiplier() -> None:
    strings = cast(
        "IndexMap",
        {
            "ItemDisplaySkillGemCostMultiplier": index({"Text": "Cost Multiplier"}),
            "ItemDisplaySkillGemCooldownTime": index({"Text": "Cooldown Time"}),
            "ItemDisplaySkillGemCooldownValue": index({"Text": "{0}s"}),
        },
    )
    timing = [record(Level=8, Cooldown=200, StoredUses=1, CostMultiplier=200)]
    result = effect_properties(
        record(ActiveSkill=None, CostTypes=[]), timing, [record(GemLevel=8)], strings
    )
    assert result == ["Cost Multiplier: 200%", "Cooldown Time: 0.2s"]


@pytest.mark.shared_native("skills.effect_properties")
@pytest.mark.usefixtures("check_native_calls")
def test_triggered_hit_uses_parent_timing_label_and_own_duration() -> None:
    strings = cast(
        "IndexMap",
        {
            "ItemDisplaySkillGemCastTime": index({"Text": "Cast Time"}),
            "ItemDisplaySkillGemUseTime": index({"Text": "Use Time"}),
            "ItemDisplaySkillGemCastTimeValue": index({"Text": "{0}s"}),
            "SkillIsInstant": index({"Text": "Instant"}),
        },
    )
    levels = [record(GemLevel=1, BaseMultiplier=0, AttackCritChance=0, SpellCritChance=0)]
    for kind, ms, expected in [
        ("Spell", 750, "Cast Time: 0.75s"),
        ("Warcry", 0, "Use Time: Instant"),
    ]:
        parent = record(ActiveSkillTypes=[{"Id": kind}])
        attack = record(ActiveSkill={"ActiveSkillTypes": [{"Id": "Attack"}]}, CastTime=ms)
        assert effect_properties(attack, [], levels, strings, parent_skill=parent) == [expected]
        assert effect_properties(attack, [], levels, strings) == []
        utility = record(ActiveSkill={"ActiveSkillTypes": []}, CastTime=ms)
        assert effect_properties(utility, [], levels, strings, parent_skill=parent) == [expected]
