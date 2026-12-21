"""Client-formatted properties for skills shown inside another gem's tooltip."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, TypedDict, cast

from pypoe.support.options import validate_options
from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2.skill_stats import (
    Row,
    as_records,
    number_field,
    record_list_field,
    record_slots_field,
    value_list,
)
from pypoe.wiki.skill_progression import level_axis
lazy from pypoe.game.formats.dat import IndexMap

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

_PERCENT = 100


def _span(first: float, last: float) -> str:
    return f"{first:g}" if first == last else f"({first:g}-{last:g})"


def _record(row: Row, key: str) -> Row | None:
    value = row.get(key)
    if value is None:
        return None
    try:
        records = as_records(value)
    except TypeError:
        return None
    return records[0] if len(records) == 1 else None


def _cost_amounts(row: Row) -> list[float | None]:
    return [
        float(item) if isinstance(item, (int, float)) and not isinstance(item, bool) else None
        for item in value_list(row, "CostAmounts")
    ]


def _text_cell(value: object) -> str:
    if isinstance(value, str):
        return value
    raise TypeError(f"Expected text cell, got {type(value).__name__}")


def _text(strings: IndexMap, key: str, *args: str) -> str:
    entry = strings.get(key)
    if not bool(entry):
        return ""
    text = _text_cell(entry.only()["Text"])
    for i, value in enumerate(args):
        text = text.replace(f"{{{i}}}", value)
    return text


def section_attack_damage(first: Row, last: Row, strings: IndexMap) -> str:
    """Compute independent stat-set damage effectiveness.

    Returns:
        The formatted attack damage line, or an empty string without a label.
    """
    label = _text(strings, "ItemDisplaySkillGemAttackDamageEffectiveness")
    amount = _span(
        _PERCENT + number_field(first, "BaseMultiplier") / _PERCENT,
        _PERCENT + number_field(last, "BaseMultiplier") / _PERCENT,
    )
    return f"{label}: {amount}%" if bool(label) else ""


def section_critical_chance(
    rows: Sequence[Row | None], parents: Sequence[Row | None], strings: IndexMap
) -> str:
    """Compute child critical chance offsets from parent levels.

    Returns:
        The formatted critical chance line, or an empty string when unavailable.
    """
    if not bool(rows) or rows[0] is None or rows[-1] is None:
        return ""
    for key in ("SpellCritChance", "AttackCritChance"):
        if not (bool(bool(number_field(rows[0], key)) or number_field(rows[-1], key))):
            continue
        label = _text(strings, "ItemDisplaySkillGemCriticalStrikeChance")
        if not bool(label) or not bool(parents[0]) or not bool(parents[-1]):
            return ""
        first = number_field(parents[0], key) + number_field(rows[0], key)
        last = number_field(parents[-1], key) + number_field(rows[-1], key)
        if min(first, last) >= 0:
            return f"{label}: {_span(first / _PERCENT, last / _PERCENT)}%"
    return ""


def _cost_properties(
    effect: Row,
    low: Row | None,
    high: Row | None,
    strings: IndexMap,
    *,
    command: bool,
) -> list[str]:
    lines: list[str] = []

    def add(key: str, value: str) -> None:
        label = _text(strings, "ItemDisplaySkillGem" + key)
        if bool(bool(label) and value):
            lines.append(f"{label}: {value}")

    if not (bool(bool(low) and high)):
        return lines
    costs = record_slots_field(effect, "CostTypes")
    for cost, start, end in zip(costs, _cost_amounts(low), _cost_amounts(high), strict=False):
        if cost is None or start is None or end is None:
            continue
        if bool(divisor := number_field(cost, "Divisor")):
            amount = _span(round(start / divisor, 2), round(end / divisor, 2))
            add("ManaCost", _text_cell(cost.get("FormatText")).replace("{0}", amount))
    if command:
        return lines
    start = number_field(low, "CostMultiplier", _PERCENT)
    end = number_field(high, "CostMultiplier", _PERCENT)
    if start != _PERCENT or end != _PERCENT:
        add("CostMultiplier", _span(start, end) + "%")
    if bool(bool(number_field(low, "Cooldown")) or number_field(high, "Cooldown")):
        seconds = _span(number_field(low, "Cooldown") / 1000, number_field(high, "Cooldown") / 1000)
        uses = _span(number_field(low, "StoredUses"), number_field(high, "StoredUses"))
        value = (
            _text(strings, "ItemDisplaySkillGemCooldownValueCount", seconds, uses)
            if max(number_field(low, "StoredUses"), number_field(high, "StoredUses")) > 1
            else _text(strings, "ItemDisplaySkillGemCooldownValue", seconds)
        )
        add("CooldownTime", value)
    return lines


@dataclass(frozen=True, slots=True)
class _AttackContext:
    effect: Row
    active: Row
    rows: Sequence[Row]
    low: Row | None
    high: Row | None
    parent_skill: Row | None


def _add_line(lines: list[str], strings: IndexMap, key: str, value: str) -> None:
    label = _text(strings, "ItemDisplaySkillGem" + key)
    if bool(bool(label) and value):
        lines.append(f"{label}: {value}")


def _attack_hit_lines(context: _AttackContext, strings: IndexMap) -> list[str]:
    lines: list[str] = []
    first, last = context.rows[0], context.rows[-1]
    low, high = context.low, context.high
    if bool(
        bool(low)
        and bool(high)
        and (bool(number_field(low, "AttackTime")) or number_field(high, "AttackTime"))
    ):
        seconds = _span(
            number_field(low, "AttackTime") / 1000, number_field(high, "AttackTime") / 1000
        )
        _add_line(
            lines,
            strings,
            "AttackTimeOverride",
            _text(strings, "ItemDisplaySkillGemCastTimeValue", seconds),
        )
    if bool(
        bool(low)
        and bool(high)
        and (
            bool(number_field(low, "AttackSpeedMultiplier"))
            or number_field(high, "AttackSpeedMultiplier")
        )
    ):
        speed = _span(
            _PERCENT + number_field(low, "AttackSpeedMultiplier"),
            _PERCENT + number_field(high, "AttackSpeedMultiplier"),
        )
        _add_line(
            lines, strings, "AttackSpeedMultiplier", _text(strings, "PercentageOfBase", speed)
        )
    if bool(bool(number_field(first, "BaseMultiplier")) or number_field(last, "BaseMultiplier")):
        damage = _span(
            _PERCENT + number_field(first, "BaseMultiplier") / _PERCENT,
            _PERCENT + number_field(last, "BaseMultiplier") / _PERCENT,
        )
        _add_line(
            lines, strings, "AttackDamageEffectiveness", _text(strings, "PercentageOfBase", damage)
        )
    return lines


def _crit_lines(first: Row, last: Row, strings: IndexMap) -> list[str]:
    lines: list[str] = []
    for key in ("SpellCritChance", "AttackCritChance"):
        if bool(bool(number_field(first, key)) or number_field(last, key)):
            _add_line(
                lines,
                strings,
                "CriticalStrikeChance",
                _span(number_field(first, key) / _PERCENT, number_field(last, key) / _PERCENT)
                + "%",
            )
            break
    return lines


def _attack_properties(context: _AttackContext, strings: IndexMap) -> list[str]:
    lines: list[str] = []
    kinds = {game_id(k) for k in record_list_field(context.active, "ActiveSkillTypes")}
    if "Attack" in kinds:
        lines.extend(_attack_hit_lines(context, strings))
    timing_kinds = kinds
    if bool(context.parent_skill) and not bool(kinds.intersection({"Spell", "Warcry"})):
        timing_kinds = {
            game_id(k) for k in record_list_field(context.parent_skill, "ActiveSkillTypes")
        }
    if (
        bool(timing_kinds.intersection({"Spell", "Warcry"}))
        and number_field(context.effect, "CastTime") >= 0
    ):
        cast_time = number_field(context.effect, "CastTime")
        value = (
            _text(strings, "SkillIsInstant")
            if cast_time == 0
            else _text(strings, "ItemDisplaySkillGemCastTimeValue", f"{cast_time / 1000:g}")
        )
        _add_line(
            lines,
            strings,
            "CastTime" if "Spell" in timing_kinds else "UseTime",
            value,
        )
    lines.extend(_crit_lines(context.rows[0], context.rows[-1], strings))
    return lines


@dataclass(frozen=True, slots=True)
class _EffectOptions:
    command: bool
    copied: bool
    parent_skill: Row | None


class _EffectOptionKeys(TypedDict, total=False):
    command: bool
    copied: bool
    parent_skill: Row | None


def _effect_options(options: Mapping[str, object]) -> _EffectOptions:
    validate_options("effect_properties", options, _EffectOptionKeys)
    return _EffectOptions(
        command=bool(options.get("command", False)),
        copied=bool(options.get("copied", False)),
        parent_skill=cast("Row | None", options.get("parent_skill")),
    )


def effect_properties(
    effect: Row,
    timing: Sequence[Row],
    rows: Sequence[Row],
    strings: IndexMap,
    **options: object,
) -> list[str]:
    """Render client-formatted properties for one skill effect.

    Returns:
        The ordered tooltip lines produced for the effect.
    """
    opts = _effect_options(options)
    if not bool(rows):
        return []
    first, last = rows[0], rows[-1]
    times = level_axis(timing, "Level")
    low = times.get(int(number_field(first, "GemLevel")))
    high = times.get(int(number_field(last, "GemLevel")))
    lines = _cost_properties(effect, low, high, strings, command=opts.command)
    if opts.copied:
        lines = _copied_lines(first, last, strings) + lines
    if opts.command:
        return lines
    active = _record(effect, "ActiveSkill")
    if active is not None:
        context = _AttackContext(effect, active, rows, low, high, opts.parent_skill)
        lines.extend(_attack_properties(context, strings))
    return lines


def _copied_lines(first: Row, last: Row, strings: IndexMap) -> list[str]:
    lines: list[str] = []
    label = _text(strings, "Level")
    if bool(label):
        lines.append(
            f"{label}: {_span(number_field(first, 'GemLevel'), number_field(last, 'GemLevel'))}"
        )
    if bool(hint := _text(strings, "ItemDisplaySkillGemLevelWillCopyGemLevelFromParent")):
        lines.append(hint)
    return lines
