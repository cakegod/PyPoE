from types import SimpleNamespace
from typing import cast
from unittest.mock import MagicMock, Mock

from PyPoE.game.formats.dat import DatRecord, IndexMap
from PyPoE.wiki.poe2.minion_commands import command_target, is_command
from PyPoE.wiki.poe2.skill_properties import effect_properties


def record(**fields):
    return cast(DatRecord, fields)


def index(row):
    return SimpleNamespace(only=lambda: row)


def stats(*flags, **values):
    return {
        "ImplicitStats": [{"Id": flag} for flag in flags],
        "ConstantStats": [{"Id": key} for key in values],
        "ConstantStatsValues": list(values.values()),
    }


def test_command_uses_zero_based_offset_among_commandable_actions_only():
    def command(**values):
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
    rr.__getitem__.return_value = table
    assert is_command(command())
    assert command_target(rr, command()) is first
    assert command_target(rr, command(command_minion_skill_index_offset=1)) is second
    for offset in (-1, 2):
        assert command_target(rr, command(command_minion_skill_index_offset=offset)) is None


def test_command_cost_uses_client_units_and_omits_action_timings():
    command = record(CostTypes=[{"FormatText": "{0} Mana per second", "Divisor": 60}])
    strings = cast(IndexMap, {"ItemDisplaySkillGemManaCost": index({"Text": "Cost"})})
    times = [record(Level=3, CostAmounts=[600]), record(Level=1, CostAmounts=[300])]
    levels = [record(GemLevel=1), record(GemLevel=3)]
    assert effect_properties(command, times, levels, strings, command=True) == [
        "Cost: (5-10) Mana per second"
    ]
    assert effect_properties(command, times[:1], levels, strings, command=True) == []


def test_triggered_attack_uses_supported_levels_and_client_hint():
    attack = record(ActiveSkill={"ActiveSkillTypes": [{"Id": "Attack"}]})
    strings = cast(
        IndexMap,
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
