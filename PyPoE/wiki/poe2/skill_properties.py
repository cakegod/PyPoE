"""Client-formatted properties for skills shown inside another gem's tooltip."""

from collections.abc import Sequence

from PyPoE.game.formats.dat import DatRecord, IndexMap
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2.skill_stats import level_axis


def _span(first: int | float, last: int | float) -> str:
    return f"{first:g}" if first == last else f"({first:g}-{last:g})"


def _text(strings: IndexMap, key: str, *args: str) -> str:
    entry = strings.get(key)
    if not entry:
        return ""
    text = entry.only()["Text"]
    for i, value in enumerate(args):
        text = text.replace(f"{{{i}}}", value)
    return text


def section_attack_damage(first: DatRecord, last: DatRecord, strings: IndexMap) -> str:
    """Independent stat sets use their own level endpoints, not the primary skill's."""
    label = _text(strings, "ItemDisplaySkillGemAttackDamageEffectiveness")
    amount = _span(100 + first["BaseMultiplier"] / 100, 100 + last["BaseMultiplier"] / 100)
    return f"{label}: {amount}%" if label else ""


def section_critical_chance(
    rows: Sequence[DatRecord], parents: Sequence[DatRecord | None], strings: IndexMap
) -> str:
    """Child crit fields are offsets from the corresponding parent level."""
    for key in ("SpellCritChance", "AttackCritChance"):
        if key not in rows[0].keys() or not (rows[0][key] or rows[-1][key]):  # noqa: SIM118 - DatRecord iterates values
            continue
        label = _text(strings, "ItemDisplaySkillGemCriticalStrikeChance")
        if not label or not parents[0] or not parents[-1]:
            return ""
        first = parents[0][key] + rows[0][key]
        last = parents[-1][key] + rows[-1][key]
        if min(first, last) >= 0:
            return f"{label}: {_span(first / 100, last / 100)}%"
    return ""


def effect_properties(
    effect: DatRecord,
    timing: Sequence[DatRecord],
    rows: Sequence[DatRecord],
    strings: IndexMap,
    *,
    command: bool = False,
    copied: bool = False,
    parent_skill: DatRecord | None = None,
) -> list[str]:
    """The player pays the command cost. Its target owns the action timings."""
    lines = []

    def add(key: str, value: str) -> None:
        label = _text(strings, "ItemDisplaySkillGem" + key)
        if label and value:
            lines.append(f"{label}: {value}")

    if not rows:
        return []
    first, last = rows[0], rows[-1]
    if copied:
        label = _text(strings, "Level")
        if label:
            lines.append(f"{label}: {_span(first['GemLevel'], last['GemLevel'])}")
        if hint := _text(strings, "ItemDisplaySkillGemLevelWillCopyGemLevelFromParent"):
            lines.append(hint)
    times = level_axis(timing, "Level")
    low, high = times.get(first["GemLevel"]), times.get(last["GemLevel"])
    if low and high:
        for i, cost in enumerate(effect["CostTypes"]):
            if i >= len(low["CostAmounts"]) or i >= len(high["CostAmounts"]):
                continue
            start, end = low["CostAmounts"][i], high["CostAmounts"][i]
            if start is not None and end is not None and cost["Divisor"]:
                amount = _span(round(start / cost["Divisor"], 2), round(end / cost["Divisor"], 2))
                add("ManaCost", cost["FormatText"].replace("{0}", amount))
        if command:
            return lines
        if "CostMultiplier" in low.keys():  # noqa: SIM118 - DatRecord iterates values
            start, end = low["CostMultiplier"], high["CostMultiplier"]
            if start != 100 or end != 100:
                add("CostMultiplier", _span(start, end) + "%")
        if low["Cooldown"] or high["Cooldown"]:
            seconds = _span(low["Cooldown"] / 1000, high["Cooldown"] / 1000)
            uses = _span(low["StoredUses"], high["StoredUses"])
            value = (
                _text(strings, "ItemDisplaySkillGemCooldownValueCount", seconds, uses)
                if max(low["StoredUses"], high["StoredUses"]) > 1
                else _text(strings, "ItemDisplaySkillGemCooldownValue", seconds)
            )
            add("CooldownTime", value)
    if command:
        return lines
    active = effect["ActiveSkill"]
    if active is not None:
        kinds = {game_id(k) for k in active["ActiveSkillTypes"] if k is not None}
        if "Attack" in kinds:
            if (
                low
                and high
                and "AttackTime" in low.keys()  # noqa: SIM118
                and (low["AttackTime"] or high["AttackTime"])
            ):
                seconds = _span(low["AttackTime"] / 1000, high["AttackTime"] / 1000)
                add(
                    "AttackTimeOverride",
                    _text(strings, "ItemDisplaySkillGemCastTimeValue", seconds),
                )
            if low and high and (low["AttackSpeedMultiplier"] or high["AttackSpeedMultiplier"]):
                speed = _span(
                    100 + low["AttackSpeedMultiplier"], 100 + high["AttackSpeedMultiplier"]
                )
                add("AttackSpeedMultiplier", _text(strings, "PercentageOfBase", speed))
            if first["BaseMultiplier"] or last["BaseMultiplier"]:
                damage = _span(
                    100 + first["BaseMultiplier"] / 100, 100 + last["BaseMultiplier"] / 100
                )
                add("AttackDamageEffectiveness", _text(strings, "PercentageOfBase", damage))
        # The parent selects the tooltip timing label, but the triggered
        # hit owns its duration. Ordinary weapon attacks have neither label.
        timing_kinds = kinds
        if parent_skill and not kinds.intersection({"Spell", "Warcry"}):
            timing_kinds = {game_id(k) for k in parent_skill["ActiveSkillTypes"] if k}
        if timing_kinds.intersection({"Spell", "Warcry"}) and effect["CastTime"] >= 0:
            value = (
                _text(strings, "SkillIsInstant")
                if effect["CastTime"] == 0
                else _text(
                    strings, "ItemDisplaySkillGemCastTimeValue", f"{effect['CastTime'] / 1000:g}"
                )
            )
            add("CastTime" if "Spell" in timing_kinds else "UseTime", value)
        for key in ("SpellCritChance", "AttackCritChance"):
            if first[key] or last[key]:
                add("CriticalStrikeChance", _span(first[key] / 100, last[key] / 100) + "%")
                break
    return lines
