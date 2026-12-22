from collections import OrderedDict, UserDict
from types import SimpleNamespace
from typing import TYPE_CHECKING, override

import pytest

from pypoe.export.options import BuilderOptions
from pypoe.game.formats.translations import TranslationFile
from pypoe.wiki.poe2 import skill_sections, skills
from pypoe.wiki.poe2.skill_stats import (
    level_values,
    quality_fallback,
    quality_lines,
    section_values,
)
lazy from tests._native import Native

from ._checks import expect_result

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pypoe.game.formats.translations import StatNumber
    from pypoe.wiki.poe2.skill_stats import Row as SkillRow

SIX = 6


class Row(UserDict[str, object]):
    @override
    def __hash__(self) -> int:
        return object.__hash__(self)


def stat_set(
    key: str,
    label: str,
    constants: Sequence[tuple[str, object]] = (),
    implicit: Sequence[str] = (),
    ignored: Sequence[str] = (),
) -> Row:
    return Row(
        Id=key,
        Label={"Id": label, "Text": label},
        ConstantStats=[{"Id": stat} for stat, _ in constants],
        ConstantStatsValues=[value for _, value in constants],
        ImplicitStats=[{"Id": stat} for stat in implicit],
        IgnoredStats=[{"Id": stat} for stat in ignored],
    )


def translations(text: str) -> TranslationFile:
    return TranslationFile(text.encode("utf-16"))


def _empty_indexes(_table: str, _column: str) -> dict[str, object]:
    return {}


def _identity_text(text: str) -> str:
    return text


def _fixed_indexes(value: object) -> Callable[[str, str], object]:
    def lookup(_table: str, _column: str) -> object:
        return value

    return lookup


def _table_indexes(indexes: Mapping[str, object]) -> Callable[[str, str], object]:
    def lookup(table: str, _column: str) -> object:
        return indexes.get(table, {})

    return lookup


def _columns_indexes(strings: object, rows: object) -> Callable[[str, str], object]:
    def lookup(_table: str, column: str) -> object:
        return strings if column == "Id" else rows

    return lookup


def _no_additional(_self: object, *_args: object) -> list[str]:
    return []


def _no_properties(
    _effect: object, _timing: object, _rows: object, _strings: object, **_kwargs: object
) -> list[str]:
    return []


def _only(field: str, value: str) -> SimpleNamespace:
    def only() -> dict[str, str]:
        return {field: value}

    return SimpleNamespace(only=only)


@pytest.mark.shared_native("skills.SkillParser.stat_sections")
@pytest.mark.usefixtures("compare_builders")
def test_falling_thunder_renders_secondary_sections_and_inherited_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    melee = stat_set("MeleeId", "Melee", [("convert", 60), ("cone", 4)])
    projectile = stat_set(
        "ProjectileId",
        "Projectile",
        [("convert", 40), ("charge_damage", 50)],
        implicit=["pierce"],
        ignored=["cone"],
    )
    extra = stat_set("ExtraId", "Aftershock", [("extra", 2)])
    effect: dict[str, object] = {"StatSet": melee, "AdditionalStatSets": [projectile]}
    additional: dict[str, object] = {
        "ActiveSkill": None,
        "StatSet": extra,
        "AdditionalStatSets": [],
    }
    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    monkeypatch.setattr(source, "_index_for", _empty_indexes)
    monkeypatch.setattr(skills.parser, "process_keywords", _identity_text)
    tf = translations(
        'description\n 1 convert\n 1\n # "Converts {0}%"\ndescription\n 1 pierce\n 1\n # "Pierces all Targets"\ndescription\n 1 charge_damage\n 1\n # "{0}% more Damage per Charge"\ndescription\n 1 extra\n 1\n # "Triggers {0} Aftershocks"\n'
    )
    levels: list[dict[str, object]] = [
        {
            "GemLevel": 1,
            "FloatStats": [],
            "BaseResolvedValues": [],
            "AdditionalStats": [],
            "AdditionalStatsValues": [],
        }
    ]
    actual = source.stat_sections(
        effect,
        {"AdditionalGrantedEffects": [additional]},
        tf,
        levels,
        "Converts 60%<br>Cone length is 4 metres",
    )
    assert actual == [
        ("Melee", "Converts 60%<br>Cone length is 4 metres", False),
        ("Projectile", "Converts 100%<br>Pierces all Targets<br>50% more Damage per Charge", False),
        ("Aftershock", "Triggers 2 Aftershocks", False),
    ]


@pytest.mark.shared_native("skills.SkillParser.stat_sections")
@pytest.mark.usefixtures("compare_builders")
def test_command_action_without_active_skill_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    owner = stat_set("Owner", "Owner", [("radius", 1)])
    effect = Row(
        StatSet=owner,
        AdditionalStatSets=[],
        ActiveSkill=Row(StatDescription="parent.csd"),
        IsSupport=False,
    )
    command = Row(Id="Command", StatSet=owner, ActiveSkill=Row(Id="command_minion"))
    action = Row(ActiveSkill=None, StatSet=owner, AdditionalStatSets=[])
    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    monkeypatch.setattr(
        source,
        "tc",
        {"parent.csd": translations('description\n 1 radius\n 1\n # "Radius {0}"\n')},
        raising=False,
    )
    monkeypatch.setattr(source, "_index_for", _empty_indexes)
    monkeypatch.setattr(skills.parser, "process_keywords", _identity_text)
    monkeypatch.setattr(skills, "effect_properties", _no_properties)
    row = Row(
        GemLevel=1,
        FloatStats=[],
        BaseResolvedValues=[],
        AdditionalStats=[],
        AdditionalStatsValues=[],
    )
    result = source.stat_sections(
        effect,
        {"AdditionalGrantedEffects": []},
        translations('description\n 1 radius\n 1\n # "Radius {0}"\n'),
        [row],
        "Radius 1",
        commands={command: action},
    )
    assert result == [("", "Radius 1", False)]


@pytest.mark.ported("skill_stats.goose")
def test_section_values_keep_null_stat_slots_and_level_direction() -> None:
    base = stat_set("variant", "Variant")
    base.update(ConstantStats=[None, Row(Id="flat")], ConstantStatsValues=[77, 3])
    levels = [
        Row(FloatStats=[None, Row(Id="penalty")], BaseResolvedValues=[999, amount])
        for amount in (-15, -10)
    ]
    tags, values = section_values(base, levels, [{}, {}])
    assert tags == ["flat", "penalty"]
    assert values == {"flat": 3, "penalty": (-15, -10)}
    tf = translations('description\n 1 penalty\n 1\n # "{0}% reduced" negate 1\n')
    assert tf.get_translation(["penalty"], values).lines == ["(15-10)% reduced"]


@pytest.mark.ported("skill_stats.goose")
def test_section_stats_keep_companion_values_and_respect_ignored_stats() -> None:
    statset = stat_set("variant", "Variant", [("min", 7)], ignored=["min"])
    tags, values = section_values(
        statset, [None, None], [{"min": 1, "max": 15}, {"min": 2, "max": 20}]
    )
    assert tags == ["min"]
    assert values == {"min": 7, "max": (15, 20)}


@pytest.mark.ported("skill_stats.goose")
def test_section_values_keep_middle_only_progression_endpoints() -> None:
    base = stat_set("variant", "Variant")
    levels = [
        Row(FloatStats=[Row(Id="buff")], BaseResolvedValues=[amount]) for amount in (0, 5, 7, 0)
    ]
    tags, values = section_values(base, levels, [{}, {}, {}, {}])
    assert tags == ["buff"]
    assert values == {"buff": (5, 7)}


@pytest.mark.ported("skill_stats.goose")
def test_single_zero_endpoint_is_not_replaced_by_a_middle_value() -> None:
    base = stat_set("variant", "Variant", [("drain", -3), ("gain", 2)])
    tags, values = section_values(
        base, [None] * 3, [{"drain": 3, "gain": -2}, {"drain": 9, "gain": -2}, {"gain": -2}]
    )
    assert tags == ["drain"]
    assert values == {"drain": (0, -3)}


@pytest.mark.parametrize("siblings", [0, 3])
@pytest.mark.shared_native("skills.SkillParser.stat_sections")
@pytest.mark.usefixtures("compare_builders")
def test_granted_siblings_decode_parent_once_and_skip_hidden_sets(
    monkeypatch: pytest.MonkeyPatch, siblings: int
) -> None:
    primary = stat_set("Primary", "Primary")
    parent = stat_set("Parent", "Aftershock", [("power", 7)])
    hidden = stat_set("Hidden", "Hidden", [("power", "invalid value")])
    children = [stat_set(f"Child{i}", f"Child {i}", [("power", i)]) for i in range(1, siblings + 1)]
    grants = Row(StatSet=parent, AdditionalStatSets=[None, hidden, *children])
    levels = [Row(GemLevel=n) for n in (1, 2, 3)]
    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    monkeypatch.setattr(source, "_index_for", _empty_indexes)
    monkeypatch.setattr(skills.parser, "process_keywords", _identity_text)
    calls: list[object] = []

    def track(owner: SkillRow, rows: Sequence[SkillRow | None]) -> list[dict[str, StatNumber]]:
        calls.append(owner["Id"])
        return level_values(owner, rows)

    monkeypatch.setattr(skill_sections, "level_values", track)
    tf = translations('description\n 1 power\n 1\n # "Power {0}"\n')
    sections = source.stat_sections(
        Row(StatSet=primary),
        Row(AdditionalGrantedEffects=[grants]),
        tf,
        levels,
        "",
    )
    assert sections == [
        ("Aftershock", "Power 7", False),
        *((f"Child {i}", f"Power {7 + i}", False) for i in range(1, siblings + 1)),
    ]
    assert calls == (["Primary", "Parent"] if siblings else ["Primary"])


@pytest.mark.shared_native("skills.SkillParser.stat_sections")
@pytest.mark.usefixtures("compare_builders")
def test_triggered_progression_checks_before_truncation_but_not_hidden_or_static_sets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    support = stat_set("Support", "")
    trigger = stat_set("Trigger", "")
    hidden = stat_set("Unused", "Hidden")
    static = stat_set("Static", "", [("radius", 1)])
    parent = Row(StatSet=support, AdditionalStatSets=[], ActiveSkill=None, IsSupport=True)
    child = Row(
        ActiveSkill=Row(StatDescription="trigger.csd", DisplayedName="Trigger", Description=""),
        StatSet=trigger,
        AdditionalStatSets=[hidden, static],
        IsSupport=False,
    )

    def row(number: int) -> Row:
        return Row(
            GemLevel=number,
            FloatStats=[],
            BaseResolvedValues=[],
            AdditionalStats=[],
            AdditionalStatsValues=[],
        )

    index = {trigger: [row(3), row(21), row(1)], hidden: [row(2)]}
    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    monkeypatch.setattr(source, "_index_for", _fixed_indexes(index))
    monkeypatch.setattr(source, "_additional_properties", _no_additional)
    tf = translations('description\n 1 radius\n 1\n # "Radius {0}"\n')
    monkeypatch.setattr(source, "tc", {"trigger.csd": tf}, raising=False)
    evidence = skills.SectionEvidence()
    expect_result(
        source.stat_sections(
            parent,
            {"AdditionalGrantedEffects": [child]},
            tf,
            [row(1)],
            "Support",
            evidence=evidence,
        )
    )
    assert evidence.missing == {"Trigger": {2}}


@pytest.mark.ported("sections.goose")
def test_minion_action_checks_only_gaps_between_its_own_visible_endpoints(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base = stat_set("Base", "Command")
    pulse = stat_set("Pulse", "Pulse")
    command = Row(Id="Command", StatSet=base, AdditionalStatSets=[])
    active = Row(StatDescription="pulse.csd", DisplayedName="Pulse", ActiveSkillTypes=[])
    action = Row(Id="Action", ActiveSkill=active, StatSet=pulse, AdditionalStatSets=[])

    def row(n: int) -> Row:
        return Row(
            GemLevel=n,
            FloatStats=[{"Id": "power"}],
            BaseResolvedValues=[10 * n],
            AdditionalStats=[],
            AdditionalStatsValues=[],
            SpellCritChance=0,
            AttackCritChance=0,
        )

    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    index = {pulse: [row(3), row(1)]}
    monkeypatch.setattr(source, "_index_for", _fixed_indexes(index))
    tf = translations('description\n 1 power\n 1\n # "Power {0}"\n')
    monkeypatch.setattr(source, "tc", {"pulse.csd": tf}, raising=False)

    def render() -> tuple[str, dict[str, set[int]]]:
        evidence = skills.SectionEvidence()
        sections = source.stat_sections(
            command, {}, tf, [row(1)], "Command", commands={command: action}, evidence=evidence
        )
        return sections[-1][1], evidence.missing

    assert render() == ("Power (10-30)", {"Pulse": {2}})
    index[pulse] = [row(8), row(21)]
    assert render() == ("Power 80", {})


@pytest.mark.ported("quality.goose")
def test_quality_renders_restricted_and_unrestricted_text_from_zero() -> None:
    tf = translations(
        'description\n 1 charge_damage\n 2\n 1|# gem_quality "{0}% more Damage per Charge"\n 0 "No bonus"\ndescription\n 1 save_charges\n 1\n # "{0}% chance to not remove Charges"\n'
    )
    assert quality_lines(tf, {"charge_damage": 1000, "save_charges": 1000}, "English") == [
        "(0-20)% more Damage per Charge",
        "(0-20)% chance to not remove Charges",
    ]


@pytest.mark.shared_native("skills.SkillParser.skill")
@pytest.mark.usefixtures("compare_builders")
def test_legacy_projection_joins_effect_and_requirement_axes_by_source_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = stat_set("Primary", "Primary")
    effect = Row(
        Id="TestEffect",
        StatSet=owner,
        AdditionalStatSets=[],
        ActiveSkill=None,
        IsSupport=False,
        CastTime=1000,
        CostTypes=[{"Id": "Mana"}],
    )
    experience = Row()
    gem = Row(ItemExperienceType=experience, Str=0, Dex=0, Int=0)

    def set_level(key: int) -> dict[str, object]:
        return {
            "GemLevel": key,
            "FloatStats": [],
            "BaseResolvedValues": [],
            "AdditionalStats": [],
            "AdditionalStatsValues": [],
            "SpellCritChance": 0,
            "AttackCritChance": 0,
            "BaseMultiplier": 100 * key,
        }

    def effect_level(key: int, cost: int) -> dict[str, object]:
        values: dict[str, object] = dict.fromkeys(skills.SkillParser.GEPL_COPY, 0)
        values.update({"Level": key, "CostAmounts": [cost]})
        return values

    indexes: dict[str, dict[Row, list[dict[str, object]]]] = {
        "GrantedEffectsPerLevel.dat64": {effect: [effect_level(3, 18), effect_level(1, 0)]},
        "GrantedEffectStatSetsPerLevel.dat64": {owner: [set_level(k) for k in (3, 5, 1, 2)]},
        "ItemExperiencePerLevel.dat64": {
            experience: [
                {"ItemCurrentLevel": 5, "Level": 12},
                {"ItemCurrentLevel": 3, "Level": 6},
                {"ItemCurrentLevel": 1, "Level": 0},
            ]
        },
    }
    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    monkeypatch.setattr(
        source, "tc", {"gem_stat_descriptions.csd": translations("")}, raising=False
    )
    monkeypatch.setattr(source, "_index_for", _table_indexes(indexes))
    monkeypatch.setattr(skills.parser, "process_keywords", _identity_text)
    generated: dict[str, object] = OrderedDict()
    source.skill(effect, generated, BuilderOptions(store_images=False), skill_gem=gem)

    assert "max_level" not in generated
    assert all(generated[f"level{level}"] is True for level in (1, 2, 3))
    assert generated["level1_cost_amounts"] == "0"
    assert generated["level1_level_requirement"] == 0
    assert "level2_cost_amounts" not in generated
    assert "level2_level_requirement" not in generated
    assert generated["level3_cost_amounts"] == "18"
    assert generated["level3_level_requirement"] == SIX
    assert "level4" not in generated
    assert "level5" not in generated

    indexes["GrantedEffectStatSetsPerLevel.dat64"][owner] = [set_level(3)]
    with pytest.raises(ValueError, match="no primary stat-set level 1"):
        source.skill(effect, OrderedDict(), BuilderOptions(store_images=False), skill_gem=gem)


@pytest.mark.shared_native("skills.SkillParser.skill")
@pytest.mark.usefixtures("compare_builders")
def test_support_gem_does_not_write_levels_past_its_visible_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = stat_set("SupportStats", "Support")
    effect = Row(
        Id="SupportTestPlayer",
        StatSet=owner,
        AdditionalStatSets=[],
        ActiveSkill=None,
        IsSupport=True,
        CastTime=1000,
        CostTypes=[],
    )

    def set_level(number: int) -> dict[str, object]:
        return {
            "GemLevel": number,
            "FloatStats": [Row(Id="power")],
            "BaseResolvedValues": [number],
            "AdditionalStats": [],
            "AdditionalStatsValues": [],
            "SpellCritChance": 0,
            "AttackCritChance": 0,
            "BaseMultiplier": 100 * number,
        }

    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    monkeypatch.setattr(
        source,
        "tc",
        {"gem_stat_descriptions.csd": translations('description\n 1 power\n 1\n # "Power {0}"\n')},
        raising=False,
    )
    indexes: dict[str, object] = {
        "GrantedEffectStatSetsPerLevel.dat64": {owner: [set_level(2), set_level(1)]}
    }
    monkeypatch.setattr(source, "_index_for", _table_indexes(indexes))
    monkeypatch.setattr(skills.parser, "process_keywords", _identity_text)
    generated: dict[str, object] = OrderedDict()
    source.skill(
        effect,
        generated,
        BuilderOptions(store_images=False),
        gem_effect={"AdditionalGrantedEffects": []},
    )

    assert generated["level1"] is True
    assert generated["level1_stat_text"] == "Power 1"
    assert not any(key == "level2" or key.startswith("level2_") for key in generated)


@pytest.mark.shared_native("skills.SkillParser.stat_sections")
@pytest.mark.usefixtures("compare_builders")
def test_meta_tooltip_uses_the_support_effects_own_translations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    primary = stat_set("Primary", "", [("trigger", 1)])
    support = stat_set("Socketed", "", [("trigger", 1), ("damage", 20)])
    parent: dict[str, object] = {
        "StatSet": primary,
        "AdditionalStatSets": [],
        "ActiveSkill": {"DisplayedName": "Example Meta"},
    }
    additional: dict[str, object] = {
        "StatSet": support,
        "AdditionalStatSets": [],
        "ActiveSkill": None,
        "IsSupport": True,
    }
    tf = translations('description\n 1 trigger\n 1\n # "Trigger Socketed Skills"\n')
    meta = translations('description\n 1 damage\n 1\n # "Socketed Skills deal {0}% less Damage"\n')
    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    monkeypatch.setattr(source, "tc", {"meta_gem_stat_descriptions.csd": meta}, raising=False)
    monkeypatch.setattr(source, "_index_for", _empty_indexes)
    monkeypatch.setattr(skills.parser, "process_keywords", _identity_text)
    row: dict[str, object] = {
        "GemLevel": 14,
        "FloatStats": [],
        "BaseResolvedValues": [],
        "AdditionalStats": [],
        "AdditionalStatsValues": [],
    }
    result = source.stat_sections(
        parent,
        {"AdditionalGrantedEffects": [additional]},
        tf,
        [row],
        "Trigger Socketed Skills",
        meta_tooltip=True,
    )
    assert result == [
        ("Example Meta", "Trigger Socketed Skills", False),
        ("Support", "Socketed Skills deal 20% less Damage", True),
    ]


@pytest.mark.shared_native("skills.SkillParser.write_stats")
@pytest.mark.usefixtures("compare_builders")
def test_companion_stat_is_stored_once_per_level_and_conflicting_values_fail() -> None:
    source = object.__new__(skills.SkillParser)
    fields: dict[str, object] = {}
    source.write_stats(fields, [("shared", -5), ("shared", -5), ("other", 0)], "level2_")
    assert fields == {
        "level2_stat1_id": "shared",
        "level2_stat1_value": -5,
        "level2_stat2_id": "other",
        "level2_stat2_value": 0,
    }
    with pytest.raises(ValueError, match="Conflicting values"):
        source.write_stats({}, [("shared", -5), ("shared", 5)], "static_")


@pytest.mark.ported("sections.goose")
def test_support_context_labels_use_localized_tags_and_keep_unknown_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = object.__new__(skills.SkillParser)
    tags = {"spell": _only("Name", "[Spell|Sort]")}
    monkeypatch.setattr(source, "_index_for", _fixed_indexes(tags))
    assert source.section_label("Bolt (<<support_context_spell>>)") == "Bolt (Sort)"
    assert source.section_label("Bolt(<<support_context_spell>>)") == "Bolt (Sort)"
    assert source.section_label("Growth ([Matching|S])") == "Growth (Sort)"
    assert source.section_label("<<support_context_attack>>") == "<<support_context_attack>>"
    assert source.section_label("<<new_context>>") == "<<new_context>>"


@pytest.mark.shared_native("skills.SkillParser.stat_sections")
@pytest.mark.usefixtures("compare_builders")
def test_hidden_set_keeps_its_number_and_next_set_uses_own_translation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    primary = stat_set("Nova", "", [("radius", 3)])
    hidden = stat_set("Frostbolt", "Hidden", [("radius", 1)])
    label = hidden["Label"]
    assert isinstance(label, dict)
    hidden["Label"] = {**label, "Text": "Masqué"}
    infused = stat_set("Cold", "Cold-Infused", [("radius", 2)])
    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    nova = translations('description\n 1 radius\n 1\n # "Nova radius {0}"\n')
    cold = translations('description\n 1 radius\n 1\n # "Ground radius {0}"\n')
    monkeypatch.setattr(source, "tc", {"nova/statset_2.csd": cold}, raising=False)
    monkeypatch.setattr(source, "_index_for", _empty_indexes)
    monkeypatch.setattr(skills.parser, "process_keywords", _identity_text)
    row: dict[str, object] = {
        "GemLevel": 1,
        "FloatStats": [],
        "BaseResolvedValues": [],
        "AdditionalStats": [],
        "AdditionalStatsValues": [],
    }
    result = source.stat_sections(
        {"StatSet": primary, "AdditionalStatSets": [hidden, infused]},
        None,
        nova,
        [row],
        "Nova radius 3",
        translation_path="nova/statset_0.csd",
    )
    assert result == [("", "Nova radius 3", False), ("Cold-Infused", "Ground radius 5", False)]


@pytest.mark.shared_native
def test_blade_orbit_interval(native: Native | None) -> None:
    tf = translations(
        'description\n 1 speed\n 1\n # "Every {0} seconds" degrees_per_second_to_degrees_2dp_if_required 1\n'
    )
    assert tf.get_translation(["speed"], [540]).lines == ["Every 0.67 seconds"]
    if native is not None:
        assert native(
            "csd.lines",
            'description\n 1 speed\n 1\n # "Every {0} seconds" degrees_per_second_to_degrees_2dp_if_required 1\n',
            ["speed"],
            [540],
        ) == ["Every 0.67 seconds"]


@pytest.mark.parametrize(
    ("effect", "stat", "amount", "expected"),
    [
        (
            "RaiseHuskPlayer",
            "base_number_of_husks_allowed",
            100,
            "+(0-2) to maximum number of Husks",
        ),
        (
            "ChayulaCloneBodySwapPlayer",
            "active_skill_base_area_of_effect_radius",
            200,
            "+(0-0.4) metres to Explosion radius",
        ),
        (
            "TriggeredSandDiskBloodGroundPlayer",
            "base_skill_effect_duration",
            100000,
            "+(0-2) seconds to Blood Ground duration",
        ),
    ],
)
@pytest.mark.ported("quality.goose")
def test_untranslated_quality_scales_raw_units_without_touching_numeric_stats(
    effect: str, stat: str, amount: int, expected: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    skill = Row(Id=effect, AdditionalStatSets=[])
    quality = Row(
        Stats=[Row(Id=stat)], StatsValuesPermille=[amount], AltStats=[], AltStatValuesPermille=[]
    )
    monkeypatch.setattr(source, "_index_for", _fixed_indexes({skill: [quality]}))
    fields: dict[str, object] = {}
    source.write_quality(fields, skill, translations(""), None)
    assert fields["quality_type1_stat_text"] == expected
    assert fields["quality_type1_stat1_value"] == amount
    assert fields["quality_type1_stat1_id"] == stat
    assert quality_fallback("Other", {stat: amount}, "English") == []
    assert quality_fallback(effect, {stat: amount}, "French") == []
    assert quality_fallback(effect, {stat: amount, "other": 1}, "English") == []
    own = translations(f'description\n 1 {stat}\n 1\n # gem_quality "Official bonus"\n')
    source.write_quality(fields, skill, own, None)
    assert fields["quality_type1_stat_text"] == "Official bonus"


@pytest.mark.shared_native("skills.SkillParser.stat_sections")
@pytest.mark.usefixtures("compare_builders")
def test_secondary_attack_inherits_weapon_stats_but_not_ignored_stats(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    weapon = "main_hand_weapon_minimum_physical_damage"
    primary = stat_set(
        "AcidicConcoctionPlayer", "Flask", [(weapon, 9), ("base_number_of_projectiles", 1)]
    )
    cloud = stat_set("Cloud", "Gas Cloud")
    explosion = stat_set("Explosion", "Explosion", ignored=[weapon])
    cloud["UseSetAttackMulti"] = explosion["UseSetAttackMulti"] = True

    def level(n: int, multiplier: int) -> dict[str, object]:
        return {
            "GemLevel": n,
            "BaseMultiplier": multiplier,
            "FloatStats": [],
            "BaseResolvedValues": [],
            "AdditionalStats": [],
            "AdditionalStatsValues": [],
        }

    rows = {
        cloud: [level(20, 55300), level(1, 6000)],
        explosion: [level(1, 8000), level(20, 63500)],
    }
    strings = {"ItemDisplaySkillGemAttackDamageEffectiveness": _only("Text", "Attack Damage")}
    parser = object.__new__(skills.SkillParser)
    parser.lang = "English"
    monkeypatch.setattr(parser, "_index_for", _columns_indexes(strings, rows))
    monkeypatch.setattr(skills.parser, "process_keywords", _identity_text)
    tf = translations(f'description\n 1 {weapon}\n 1\n # "{{0}} base damage"\n')
    result = parser.stat_sections(
        {"StatSet": primary, "AdditionalStatSets": [cloud, explosion]},
        None,
        tf,
        [level(1, -1000), level(20, 18100)],
        "Primary",
    )
    assert result[1][1] == "Attack Damage: (160-653)%<br>9 base damage<br>Fires 1 [Projectile]"
    assert result[2][1] == "Attack Damage: (180-735)%<br>Fires 1 [Projectile]"


@pytest.mark.shared_native("skills.SkillParser.stat_sections")
@pytest.mark.usefixtures("compare_builders")
def test_spell_explosion_inherits_damage_unless_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    damage = "spell_minimum_base_fire_damage"
    primary = stat_set("Fireball", "Projectile", [(damage, 16)])
    explosion = stat_set("Explosion", "Explosion", [("radius", 17)])
    separate = stat_set("Separate", "Separate", [("radius", 20)], ignored=[damage])
    parser = object.__new__(skills.SkillParser)
    parser.lang = "English"
    monkeypatch.setattr(parser, "_index_for", _empty_indexes)
    tf = translations(
        "".join(
            (
                f'description\n 1 {damage}\n 1\n # "Deals {{0}} damage"\n',
                'description\n 1 radius\n 1\n # "Radius {0}"\n',
            )
        )
    )
    level: dict[str, object] = {
        "GemLevel": 3,
        "FloatStats": [],
        "BaseResolvedValues": [],
        "AdditionalStats": [],
        "AdditionalStatsValues": [],
    }
    result = parser.stat_sections(
        {"StatSet": primary, "AdditionalStatSets": [explosion, separate]},
        None,
        tf,
        [level],
        "Primary",
    )
    assert "Deals 16 damage" in result[1][1]
    assert result[2][1] == "Radius 20"


@pytest.mark.shared_native("skills.SkillParser.write_quality")
@pytest.mark.usefixtures("compare_builders")
def test_alt_quality_uses_shared_gem_dictionary_without_adding_primary_slots(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    skill = Row(Id="ShieldWallPlayer", AdditionalStatSets=[])
    quality = Row(
        Stats=[],
        StatsValuesPermille=[],
        AltStats=[Row(Id="gain_fire")],
        AltStatValuesPermille=[1000],
    )
    monkeypatch.setattr(source, "_index_for", _fixed_indexes({skill: [quality]}))
    monkeypatch.setattr(
        source,
        "tc",
        {
            "gem_stat_descriptions.csd": translations(
                'description\n 1 gain_fire\n 1\n # gem_quality "Gains {0}% as Fire"\n'
            )
        },
        raising=False,
    )
    fields: dict[str, object] = {}
    source.write_quality(fields, skill, translations(""), Row(Id="shield_wall"))
    assert fields == {"quality_type1_stat_text": "Gains (0-20)% as Fire"}


@pytest.mark.ported("quality.goose")
def test_quality_uses_base_duration_without_scaling_or_displaying_it_separately() -> None:
    tf = translations(
        'description\n 2 recovery duration\n 1\n # # "Recovers {0}% over {1} seconds"\n'
    )
    assert quality_lines(
        tf, {"recovery": 1500}, "English", companions={"duration": 4, "recovery": 300}
    ) == ["Recovers (0-30)% over 4 seconds"]


@pytest.mark.ported("sections.goose")
def test_client_display_order_moves_whole_effects_and_skips_duplicate_summon() -> None:
    groups = [["Ammunition"], ["Projectile", "Explosion"], [], ["Charge"]]
    assert skills.display_sections(groups, [1, 2, 3, 0]) == [
        "Projectile",
        "Explosion",
        "Charge",
        "Ammunition",
    ]
    lightning = [["Support"], ["Summon"], ["Attack"], ["Summon"], ["Spell"]]
    assert skills.display_sections(lightning, [0, 1, 2, 4]) == [
        "Support",
        "Summon",
        "Attack",
        "Spell",
    ]
    assert skills.display_sections(groups, [1]) == [
        "Projectile",
        "Explosion",
        "Ammunition",
        "Charge",
    ]
    for order in ([], [-1], [1, 1], [4]):
        assert skills.display_sections(groups, order) == [
            "Ammunition",
            "Projectile",
            "Explosion",
            "Charge",
        ]


@pytest.mark.parametrize(
    ("stats", "amounts"),
    [
        ([Row(Id="bonus")], [1, 2]),
        ([Row(Id="bonus"), Row(Id="lost")], [-1]),
        ([None], [100]),
        ([Row(Id="bonus")], [None]),
        ([Row(Id="bonus"), Row(Id="bonus")], [100, 200]),
    ],
)
@pytest.mark.parametrize("alternate", [False, True])
@pytest.mark.ported("quality.goose")
def test_bad_quality_vector_cannot_produce_a_partial_infobox(
    monkeypatch: pytest.MonkeyPatch,
    stats: Sequence[object],
    amounts: Sequence[object],
    *,
    alternate: bool,
) -> None:
    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    skill = Row(Id="ShieldWallPlayer", AdditionalStatSets=[])
    quality = Row(Stats=[], StatsValuesPermille=[], AltStats=[], AltStatValuesPermille=[])
    if alternate:
        quality.update(AltStats=stats, AltStatValuesPermille=amounts)
    else:
        quality.update(Stats=stats, StatsValuesPermille=amounts)
    monkeypatch.setattr(source, "_index_for", _fixed_indexes({skill: [quality]}))
    fields: dict[str, object] = {}
    with pytest.raises(ValueError, match=r"ShieldWallPlayer.*Stats"):
        source.write_quality(fields, skill, translations(""), None)
    assert not fields


@pytest.mark.ported("quality.goose")
def test_standard_quality_cannot_be_overwritten_by_a_second_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    skill = Row(Id="ShieldWallPlayer", AdditionalStatSets=[])
    rows = [
        Row(
            Stats=[Row(Id="bonus")],
            StatsValuesPermille=[value],
            AltStats=[],
            AltStatValuesPermille=[],
        )
        for value in (100, -200)
    ]
    monkeypatch.setattr(source, "_index_for", _fixed_indexes({skill: rows}))
    fields: dict[str, object] = {}
    with pytest.raises(ValueError, match="ambiguous quality Stats"):
        source.write_quality(fields, skill, translations(""), None)
    assert not fields


@pytest.mark.parametrize("case", ["inherited", "ignored", "local", "hidden", "no_value"])
@pytest.mark.shared_native("skills.SkillParser.stat_sections")
@pytest.mark.usefixtures("compare_builders")
def test_child_duration_must_render_the_inherited_value(
    monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    duration = "base_skill_effect_duration"
    parent = stat_set("Parent", "Impact", [(duration, 12)])
    child = stat_set(
        "Child",
        "Hidden" if case == "hidden" else "Plant",
        [(duration, 2)] if case == "local" else [],
        ignored=[duration] if case == "ignored" else [],
    )
    source = object.__new__(skills.SkillParser)
    source.lang = "English"
    monkeypatch.setattr(source, "_index_for", _empty_indexes)
    monkeypatch.setattr(skills.parser, "process_keywords", _identity_text)
    text = "Plant" if case == "no_value" else "Plant lasts {0} seconds"
    local = translations(f'description\n 1 {duration}\n 1\n # "{text}"\n')
    monkeypatch.setattr(source, "tc", {"plant/statset_1.csd": local}, raising=False)
    evidence = skills.SectionEvidence(untranslated={duration, "other"})
    sections = source.stat_sections(
        Row(StatSet=parent, AdditionalStatSets=[child]),
        None,
        translations(""),
        [
            Row(
                GemLevel=1,
                FloatStats=[],
                BaseResolvedValues=[],
                AdditionalStats=[],
                AdditionalStatsValues=[],
            )
        ],
        "Impact",
        translation_path="plant/statset_0.csd",
        evidence=evidence,
    )
    if case == "inherited":
        assert sections[-1] == ("Plant", "Plant lasts 12 seconds", False)
        assert evidence.untranslated == {"other"}
    else:
        assert evidence.untranslated == {duration, "other"}
        assert not any("12 seconds" in text for _, text, _ in sections)
