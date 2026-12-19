"""Offline text projection of the main Item.lua infobox, not its editor fields."""

from __future__ import annotations

import math
import re
from functools import lru_cache
from typing import TYPE_CHECKING, cast

from mwparserfromhell import parse
from textual.content import Content

from PyPoE.tui.chrome import RESOURCE_COLORS
from PyPoE.tui.readout import plain_text
from PyPoE.wiki.poe2.article import article_fields
from PyPoE.wiki.poe2.gems.infobox import (
    ATTRIBUTE_FLOOR,
    SUPPORT_ATTRIBUTE_BONUS,
    decode_gem,
    gem_table_rows,
    support_item_level,
)

if TYPE_CHECKING:
    from collections.abc import Iterator
    from typing import Protocol

    from mwparserfromhell.nodes import Template

    class _TemplateFilter(Protocol):
        def filter_templates(self, *, recursive: bool = ...) -> list[Template]: ...


_MOD = RESOURCE_COLORS["table"]
_VALUE = "#ffffff"
_ATTRS = (("strength", "Str"), ("dexterity", "Dex"), ("intelligence", "Int"))


_MAX_LEVELS = 20


def _tooltip_int(fields: dict[str, str], key: str, default: int, *, minimum: int = 0) -> int:
    """Read an integer field, returning the default for invalid or out-of-range values.

    Returns:
        The computed value.
    """
    try:
        value = int(fields.get(key, default))
    except (TypeError, ValueError):
        return default
    return value if value >= minimum else default


def text_value(value: str) -> str:
    # Let the wiki parser handle nested links, display aliases and entities.
    value = re.sub(r"<br\s*/?>\s*", "\n", value, flags=re.IGNORECASE).replace("{{!}}", "|")
    text = parse(value).strip_code()
    return plain_text("\n".join(line.strip() for line in text.splitlines()).strip())


def _span(first: str, last: str) -> str:
    return first if first == last else f"({first}-{last})"


def gem_properties(
    fields: dict[str, str], *, level: int | None = None
) -> Iterator[tuple[str, str]]:
    """Use Skill.lua's display floor, not the first stored progression row.

    Yields:
        Pairs of property labels and rendered values.

    Raises:
        ValueError: Raised for invalid or unsupported input.
    """
    args = decode_gem(fields)
    static = dict(gem_table_rows("gem_static", args.get("gem_static", ""))[1:])
    rows = gem_table_rows("gem_levels", args.get("gem_levels", ""))
    levels = {row[0]: dict(zip(rows[0], row, strict=True)) for row in rows[1:]}
    support = fields.get("class_id") == "Support Skill Gem"
    if category := fields.get("support_gem_category"):
        yield "Category", text_value(category)
    if fields.get("gem_tier", "0") != "0":
        tier = fields["gem_tier"]
        if support and (threshold := support_item_level(fields, tier)):
            tier += f" (Item Level {threshold})"
        yield "Tier", tier
    first = fields.get("gem_fixed_level") or fields.get("gem_min_level", "1")
    if first not in levels:
        first = "1"
    last = next(reversed(levels), first)
    if level is not None:
        if str(level) not in levels or level < int(first):
            msg = f"Level {level} outside visible gem progression"
            raise ValueError(msg)
        first = last = str(level)
    if levels and (not support or len(levels) >= _MAX_LEVELS):
        yield "Level", _span(first, last)

    def value(level: str, key: str) -> str:
        return levels.get(level, {}).get(key) or static.get(key, "")

    def numeric(key: str, default: int = 0, fmt: str = "g") -> str:
        a, b = value(first, key), value(last, key)
        if not a or not b:
            return ""
        a_value, b_value = float(a), float(b)
        if math.isclose(a_value, b_value) and math.isclose(b_value, default):
            return ""
        return _span(format(a_value, fmt), format(b_value, fmt))

    costs: list[str] = []
    for kind, a, b in zip(
        static.get("cost_types", "").split(","),
        value(first, "cost_amounts").split(","),
        value(last, "cost_amounts").split(","),
        strict=False,
    ):
        if kind and a and b:
            divisor = 60 if "PerMinute" in kind else 1
            amount = _span(f"{round(float(a) / divisor, 2):g}", f"{round(float(b) / divisor, 2):g}")
            unit = kind.strip().replace("Percent", "").replace("PerMinute", " per second")
            if unit in {"ES", "ES per second"}:
                unit = unit.replace("ES", "Energy Shield")
            costs.append(f"{amount}{'%' if 'Percent' in kind else ''} {unit}")
    if costs:
        yield "Cost", ", ".join(costs)
    if spirit := numeric("spirit_reservation_flat"):
        yield "Additional Reservation" if support else "Reservation", f"{spirit} Spirit"
    if multiplier := numeric("cost_multiplier", 100):
        yield "Cost Multiplier", multiplier + "%"
    if multiplier := fields.get("reservation_multiplier"):
        yield "Reservation Multiplier", multiplier + "%"
    uses = numeric("stored_uses")
    if cooldown := numeric("cooldown", fmt=".2f"):
        suffix = f" ({uses} Times)" if uses and uses != "1" else ""
        yield "Cooldown Time", cooldown + " s" + suffix
    elif uses and uses != "1":
        yield "Stored Uses", uses
    tags = fields.get("gem_tags", "").split(", ")
    if "cast_time" in fields and ("Spell" in tags or "Warcry" in tags):
        seconds = float(fields["cast_time"])
        yield (
            "Cast Time" if "Spell" in tags else "Use Time",
            f"{seconds:.2f} s" if seconds else "Instant",
        )
    if attack := numeric("attack_time", fmt=".2f"):
        yield "Attack Time", attack + " s"
    if crit := numeric("critical_strike_chance", fmt=".2f"):
        yield "Critical Strike Chance", crit + "%"
    for key, label, suffix in (
        ("attack_speed_multiplier", "Attack Speed", "% of base"),
        ("damage_multiplier", "Attack Damage", "% of base"),
        ("damage_effectiveness", "Effectiveness of Added Damage", "%"),
    ):
        if amount := numeric(key, 100):
            yield label, amount + suffix

    if speed := fields.get("projectile_speed"):
        yield "Projectile Speed", f"{speed} metres per second"
    requirements: list[str] = []
    if levels and not support:
        start, end = value(first, "level_requirement"), value(last, "level_requirement")
        if (
            start
            and end
            and (
                int(start)
                or int(end)
                or any(value(first, attr + "_requirement") for attr, _ in _ATTRS)
            )
        ):
            required = _span(str(max(1, int(start))), str(max(1, int(end))))
            requirements.append(f"Level {required}")
        floor = str(ATTRIBUTE_FLOOR)
        for attr, short in _ATTRS:
            if (
                first == last == "1"
                and start in {"0", "1"}
                and value(first, attr + "_requirement") == "0"
                and fields.get(attr + "_percent", "0") != "0"
            ):
                requirements.append(f"{floor} {short}")
            elif amount := numeric(attr + "_requirement"):
                # The progression hides sub-threshold stats; a level-one
                # tooltip still shows the base floor for a scaling attribute.
                if start in {"0", "1"} and value(first, attr + "_requirement") == "0":
                    amount = _span(floor, value(last, attr + "_requirement"))
                requirements.append(f"{amount} {short}")
    if support and fields.get("required_level", "0") not in {"0", "1"}:
        requirements.append("Level " + fields["required_level"])
    if requirements:
        yield "Requires", ", ".join(requirements)
    if weapon := fields.get("equipment_requirement"):
        yield "Requires", text_value(weapon)
    if support:
        weights = {attr: _tooltip_int(fields, attr + "_percent", 0) for attr, _ in _ATTRS}
        total = sum(weights.values())
        for attr, short in _ATTRS:
            if total and weights[attr] * 2 > total:
                yield "Support Requirements", f"+{SUPPORT_ATTRIBUTE_BONUS} {short}"


def _item_properties(fields: dict[str, str]) -> Iterator[tuple[str, str]]:
    for key, label in (
        ("physical_damage", "Physical Damage"),
        ("fire_damage", "Fire Damage"),
        ("cold_damage", "Cold Damage"),
        ("lightning_damage", "Lightning Damage"),
        ("chaos_damage", "Chaos Damage"),
    ):
        if key + "_min" in fields and key + "_max" in fields:
            yield label, fields[key + "_min"] + "-" + fields[key + "_max"]
    for key, label in (
        ("critical_strike_chance", "Critical Strike Chance"),
        ("attack_speed", "Attacks per Second"),
        ("weapon_range", "Weapon Range"),
        ("armour", "Armour"),
        ("evasion", "Evasion Rating"),
        ("energy_shield", "Energy Shield"),
        ("block", "Chance to Block"),
    ):
        if amount := fields.get(key):
            yield label, amount + ("%" if key in {"block", "critical_strike_chance"} else "")
    requirements: list[str] = []
    if (level := fields.get("required_level")) and level != "1":
        requirements.append(f"Level {level}")
    for attr, short in _ATTRS:
        if amount := fields.get("required_" + attr):
            requirements.append(f"{amount} {short}")
    if requirements:
        yield "Requires", ", ".join(requirements)


def _card(kind: str, fields: dict[str, str]) -> Content:
    if not (name := fields.get("name", "")):
        msg = "Item template has no name. See View wikitext."
        raise ValueError(msg)
    color = RESOURCE_COLORS[kind]
    lines = Content.assemble((text_value(name), f"bold {color}"))

    def add(text: str, style: str = "", *, section: bool = False) -> None:
        nonlocal lines
        if text:
            lines += Content.assemble("\n\n" if section else "\n", (text, style))

    if kind == "gem":
        add(text_value(fields.get("gem_tags", "")), "#7f7f7f")
        properties = gem_properties(fields)
    else:
        add(text_value(fields.get("base_item") or fields.get("class_id", "")), color)
        properties = _item_properties(fields)
    for label, value in properties:
        lines += Content.assemble(f"\n{label}: ", (value, _VALUE))
    add(text_value(fields.get("gem_description", "")), "#baad85", section=True)
    # Item.lua separates support effects from active effects with the quality block.
    sections = [
        key.removesuffix("_text") for key in fields if re.fullmatch(r"skill_section\d+_text", key)
    ]
    if not sections:
        add(text_value(fields.get("stat_text", "")), _MOD, section=True)
    for support in (False, True):
        for key in sections:
            if (fields.get(key + "_kind") == "support") != support:
                continue
            heading = text_value(fields.get(key + "_name", ""))
            if heading:
                add(f"── {heading} ──", f"bold {color}", section=True)
            add(text_value(fields[key + "_text"]), _MOD, section=not heading)
        if not support and (quality := fields.get("quality_type1_stat_text")):
            add("Additional Effects From Quality:", _VALUE, section=True)
            add(text_value(quality), _MOD)
    for group in ("implicit", "explicit"):
        mods = [text_value(v) for k, v in fields.items() if re.fullmatch(group + r"\d+_text", k)]
        add("\n".join(mods), _MOD, section=True)
    for key, style in (
        ("description", ""),
        ("flavour_text", RESOURCE_COLORS["unique"]),
        ("help_text", "italic"),
    ):
        add(text_value(fields.get(key, "")), style, section=True)
    return lines


@lru_cache(maxsize=32)
def render_infobox(kind: str, draft: str, *, selected_name: str = "") -> Content:
    """Render complete top-level cards only. One gem may export multiple variants.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input.
    """
    templates = cast("_TemplateFilter", parse(draft)).filter_templates(recursive=False)
    cards = [
        _card(kind, article_fields(str(t)))
        for t in templates
        if t.name.matches(("Item", "Template:Item"))
    ]
    if not cards:
        msg = "No complete Item template. See View wikitext."
        raise ValueError(msg)
    if len(cards) == 1 and selected_name and str(cards[0]).partition("\n")[0] == selected_name:
        card = cards[0]
        body = str(card)[len(selected_name) :].lstrip("\n")
        return card[len(card) - len(body) :]
    return Content("\n\n").join(cards)
