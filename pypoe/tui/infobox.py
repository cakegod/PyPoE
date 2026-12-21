"""Offline text projection of the main Item.lua infobox, not its editor fields."""

from __future__ import annotations

import math
import re
from functools import lru_cache
from typing import TYPE_CHECKING, cast

from mwparserfromhell import parse
from textual.content import Content

from pypoe.tui.chrome import RESOURCE_COLORS
from pypoe.tui.readout import plain_text
from pypoe.wiki.poe2.article import article_fields
from pypoe.wiki.poe2.gems.infobox import (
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
    except TypeError, ValueError:
        return default
    return value if value >= minimum else default


def text_value(value: str) -> str:
    # Let the wiki parser handle nested links, display aliases and entities.
    value = re.sub(r"<br\s*/?>\s*", "\n", value, flags=re.IGNORECASE).replace("{{!}}", "|")
    text = parse(value).strip_code()
    return plain_text("\n".join(line.strip() for line in text.splitlines()).strip())


def _span(first: str, last: str) -> str:
    return first if first == last else f"({first}-{last})"


class _GemProperties:
    """Resolved gem progression and static values for tooltip properties."""

    fields: dict[str, str]
    static: dict[str, str]
    levels: dict[str, dict[str, str]]
    support: bool
    first: str
    last: str
    level_error: str | None

    def __init__(self, fields: dict[str, str], *, level: int | None = None) -> None:
        self.fields = fields
        args = decode_gem(fields)
        static_rows = gem_table_rows("gem_static", args.get("gem_static", ""))
        self.static = dict(static_rows[1:])
        rows = gem_table_rows("gem_levels", args.get("gem_levels", ""))
        self.levels = {row[0]: dict(zip(rows[0], row, strict=True)) for row in rows[1:]}
        self.support = fields.get("class_id") == "Support Skill Gem"
        self.first, self.last, self.level_error = self._visible_range(level)

    def _visible_range(self, level: int | None) -> tuple[str, str, str | None]:
        first = self.fields.get("gem_fixed_level") or self.fields.get("gem_min_level", "1")
        if first not in self.levels:
            first = "1"
        last = next(reversed(self.levels), first)
        if level is None:
            return first, last, None
        if str(level) not in self.levels or level < int(first):
            return first, last, f"Level {level} outside visible gem progression"
        selected = str(level)
        return selected, selected, None

    def value(self, level: str, key: str) -> str:
        return self.levels.get(level, {}).get(key) or self.static.get(key, "")

    def numeric(self, key: str, default: int = 0, fmt: str = "g") -> str:
        a, b = self.value(self.first, key), self.value(self.last, key)
        if not bool(a) or not bool(b):
            return ""
        a_value, b_value = float(a), float(b)
        if math.isclose(a_value, b_value) and math.isclose(b_value, default):
            return ""
        return _span(format(a_value, fmt), format(b_value, fmt))

    def category_tier(self) -> Iterator[tuple[str, str]]:
        if bool(category := self.fields.get("support_gem_category")):
            yield "Category", text_value(category)
        if self.fields.get("gem_tier", "0") != "0":
            tier = self.fields["gem_tier"]
            if bool(self.support and (threshold := support_item_level(self.fields, tier))):
                tier += f" (Item Level {threshold})"
            yield "Tier", tier

    def level_property(self) -> Iterator[tuple[str, str]]:
        if bool(self.levels) and (not self.support or len(self.levels) >= _MAX_LEVELS):
            yield "Level", _span(self.first, self.last)

    def cost_property(self) -> Iterator[tuple[str, str]]:
        costs: list[str] = []
        for kind, a, b in zip(
            self.static.get("cost_types", "").split(","),
            self.value(self.first, "cost_amounts").split(","),
            self.value(self.last, "cost_amounts").split(","),
            strict=False,
        ):
            if not (bool(bool(kind) and bool(a) and b)):
                continue
            divisor = 60 if "PerMinute" in kind else 1
            amount = _span(
                f"{round(float(a) / divisor, 2):g}",
                f"{round(float(b) / divisor, 2):g}",
            )
            unit = kind.strip().replace("Percent", "").replace("PerMinute", " per second")
            if unit in {"ES", "ES per second"}:
                unit = unit.replace("ES", "Energy Shield")
            costs.append(f"{amount}{'%' if 'Percent' in kind else ''} {unit}")
        if bool(costs):
            yield "Cost", ", ".join(costs)

    def reservation_properties(self) -> Iterator[tuple[str, str]]:
        if bool(spirit := self.numeric("spirit_reservation_flat")):
            yield (
                "Additional Reservation" if self.support else "Reservation",
                f"{spirit} Spirit",
            )
        if bool(multiplier := self.numeric("cost_multiplier", 100)):
            yield "Cost Multiplier", multiplier + "%"
        if bool(multiplier := self.fields.get("reservation_multiplier")):
            yield "Reservation Multiplier", multiplier + "%"

    def timing_properties(self) -> Iterator[tuple[str, str]]:
        uses = self.numeric("stored_uses")
        if bool(cooldown := self.numeric("cooldown", fmt=".2f")):
            suffix = f" ({uses} Times)" if (bool(uses) and uses != "1") else ""
            yield "Cooldown Time", cooldown + " s" + suffix
        elif bool(uses) and uses != "1":
            yield "Stored Uses", uses
        tags = self.fields.get("gem_tags", "").split(", ")
        if "cast_time" in self.fields and ("Spell" in tags or "Warcry" in tags):
            seconds = float(self.fields["cast_time"])
            yield (
                "Cast Time" if "Spell" in tags else "Use Time",
                f"{seconds:.2f} s" if bool(seconds) else "Instant",
            )
        if bool(attack := self.numeric("attack_time", fmt=".2f")):
            yield "Attack Time", attack + " s"
        if bool(crit := self.numeric("critical_strike_chance", fmt=".2f")):
            yield "Critical Strike Chance", crit + "%"

    def damage_properties(self) -> Iterator[tuple[str, str]]:
        for key, label, suffix in (
            ("attack_speed_multiplier", "Attack Speed", "% of base"),
            ("damage_multiplier", "Attack Damage", "% of base"),
            ("damage_effectiveness", "Effectiveness of Added Damage", "%"),
        ):
            if bool(amount := self.numeric(key, 100)):
                yield label, amount + suffix
        if bool(speed := self.fields.get("projectile_speed")):
            yield "Projectile Speed", f"{speed} metres per second"

    def _level_requirement(self, start: str, end: str) -> str | None:
        if not (
            bool(start)
            and bool(end)
            and (
                bool(int(start))
                or bool(int(end))
                or any(self.value(self.first, attr + "_requirement") for attr, _ in _ATTRS)
            )
        ):
            return None
        required = _span(str(max(1, int(start))), str(max(1, int(end))))
        return f"Level {required}"

    def _attribute_requirements(self, start: str, requirements: list[str]) -> None:
        floor = str(ATTRIBUTE_FLOOR)
        for attr, short in _ATTRS:
            if (
                self.first == self.last == "1"
                and start in {"0", "1"}
                and self.value(self.first, attr + "_requirement") == "0"
                and self.fields.get(attr + "_percent", "0") != "0"
            ):
                requirements.append(f"{floor} {short}")
            elif bool(amount := self.numeric(attr + "_requirement")):
                # The progression hides sub-threshold stats; a level-one
                # tooltip still shows the base floor for a scaling attribute.
                if start in {"0", "1"} and self.value(self.first, attr + "_requirement") == "0":
                    amount = _span(floor, self.value(self.last, attr + "_requirement"))
                requirements.append(f"{amount} {short}")

    def _support_requirements(self) -> Iterator[tuple[str, str]]:
        weights = {attr: _tooltip_int(self.fields, attr + "_percent", 0) for attr, _ in _ATTRS}
        total = sum(weights.values())
        for attr, short in _ATTRS:
            if bool(total) and weights[attr] * 2 > total:
                yield "Support Requirements", f"+{SUPPORT_ATTRIBUTE_BONUS} {short}"

    def requirements(self) -> Iterator[tuple[str, str]]:
        requirements: list[str] = []
        if bool(self.levels) and not self.support:
            start = self.value(self.first, "level_requirement")
            end = self.value(self.last, "level_requirement")
            if bool(level := self._level_requirement(start, end)):
                requirements.append(level)
            self._attribute_requirements(start, requirements)
        if self.support and self.fields.get("required_level", "0") not in {"0", "1"}:
            requirements.append("Level " + self.fields["required_level"])
        if bool(requirements):
            yield "Requires", ", ".join(requirements)
        if bool(weapon := self.fields.get("equipment_requirement")):
            yield "Requires", text_value(weapon)
        if self.support:
            yield from self._support_requirements()


def gem_properties(
    fields: dict[str, str], *, level: int | None = None
) -> Iterator[tuple[str, str]]:
    """Use Skill.lua's display floor, not the first stored progression row.

    Yields:
        Pairs of property labels and rendered values.

    Raises:
        ValueError: Raised for invalid or unsupported input.
    """
    properties = _GemProperties(fields, level=level)
    if properties.level_error is not None:
        raise ValueError(properties.level_error)
    yield from properties.category_tier()
    yield from properties.level_property()
    yield from properties.cost_property()
    yield from properties.reservation_properties()
    yield from properties.timing_properties()
    yield from properties.damage_properties()
    yield from properties.requirements()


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
        if bool(amount := fields.get(key)):
            yield label, amount + ("%" if key in {"block", "critical_strike_chance"} else "")
    requirements: list[str] = []
    if (bool(level := fields.get("required_level"))) and level != "1":
        requirements.append(f"Level {level}")
    for attr, short in _ATTRS:
        if bool(amount := fields.get("required_" + attr)):
            requirements.append(f"{amount} {short}")
    if bool(requirements):
        yield "Requires", ", ".join(requirements)


class _CardBuilder:
    """Build one Item infobox card in display order."""

    kind: str
    fields: dict[str, str]
    color: str
    lines: Content

    def __init__(self, kind: str, fields: dict[str, str]) -> None:
        if not (bool(name := fields.get("name", ""))):
            raise ValueError("Item template has no name. See View wikitext.")
        self.kind = kind
        self.fields = fields
        self.color = RESOURCE_COLORS[kind]
        self.lines = Content.assemble((text_value(name), f"bold {self.color}"))

    def add(self, text: str, style: str = "", *, section: bool = False) -> None:
        if bool(text):
            self.lines += Content.assemble("\n\n" if section else "\n", (text, style))

    def add_header(self) -> None:
        fields = self.fields
        if self.kind == "gem":
            self.add(text_value(fields.get("gem_tags", "")), "#7f7f7f")
            properties = gem_properties(fields)
        else:
            self.add(text_value(fields.get("base_item") or fields.get("class_id", "")), self.color)
            properties = _item_properties(fields)
        for label, value in properties:
            self.lines += Content.assemble(f"\n{label}: ", (value, _VALUE))

    def add_description(self) -> None:
        if bool(description := self.fields.get("gem_description")):
            self.add(text_value(description), "#baad85", section=True)

    def add_sections(self) -> None:
        fields = self.fields
        # Item.lua separates support effects from active effects with the quality block.
        sections = [
            key.removesuffix("_text")
            for key in fields
            if bool(re.fullmatch(r"skill_section\d+_text", key))
        ]
        if not bool(sections):
            self.add(text_value(fields.get("stat_text", "")), _MOD, section=True)
        for support in (False, True):
            for key in sections:
                if (fields.get(key + "_kind") == "support") != support:
                    continue
                self._add_section(key)
            if bool(not support and (quality := fields.get("quality_type1_stat_text"))):
                self.add("Additional Effects From Quality:", _VALUE, section=True)
                self.add(text_value(quality), _MOD)

    def _add_section(self, key: str) -> None:
        fields = self.fields
        heading = text_value(fields.get(key + "_name", ""))
        if bool(heading):
            self.add(f"── {heading} ──", f"bold {self.color}", section=True)
        self.add(text_value(fields[key + "_text"]), _MOD, section=not bool(heading))

    def add_mods(self) -> None:
        for group in ("implicit", "explicit"):
            mods = [
                text_value(value)
                for key, value in self.fields.items()
                if bool(re.fullmatch(group + r"\d+_text", key))
            ]
            self.add("\n".join(mods), _MOD, section=True)

    def add_details(self) -> None:
        for key, style in (
            ("description", ""),
            ("flavour_text", RESOURCE_COLORS["unique"]),
            ("help_text", "italic"),
        ):
            self.add(text_value(self.fields.get(key, "")), style, section=True)


def _card(kind: str, fields: dict[str, str]) -> Content:
    card = _CardBuilder(kind, fields)
    card.add_header()
    card.add_description()
    card.add_sections()
    card.add_mods()
    card.add_details()
    return card.lines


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
    if not bool(cards):
        raise ValueError("No complete Item template. See View wikitext.")
    if (
        len(cards) == 1
        and bool(selected_name)
        and str(cards[0]).partition("\n")[0] == selected_name
    ):
        card = cards[0]
        body = str(card)[len(selected_name) :].lstrip("\n")
        return card[len(card) - len(body) :]
    return Content("\n\n").join(cards)
