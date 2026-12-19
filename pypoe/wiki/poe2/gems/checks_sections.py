"""Check gem descriptions, internal reasons and visible section layout."""

from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from typing import cast

from pypoe.game.formats.dat import DatRecord, IndexKey, IndexResult
from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2.gems.checks_rows import (
    is_mapping,
    row_get,
    row_raw_list,
    row_record_like,
    row_text,
)
from pypoe.wiki.poe2.gems.comparison import SECTION_TEXT
from pypoe.wiki.poe2.parser import process_keywords
from pypoe.wiki.poe2.skill_stats import Row

_FULL_TRIGGER_CHANCE = 100


def internal_reason(variant: Row) -> str | None:
    """
    Keep placeholders inspectable without proposing them as public wiki pages.

    Returns:
        The computed value.
    """
    granted = row_record_like(variant, "GrantedEffect")
    if granted is None:
        return None
    effect = game_id(granted)
    if effect == "DoLiterallyNothingPlayer":
        return "Placeholder effect"
    if effect == "UnusablePlayer":
        return "Removed skill"
    if effect in {"PlaytestAttack", "PlaytestSlam", "PlaytestSpell"}:
        return "Playtest skill"
    active = row_record_like(granted, "ActiveSkill")
    description = (
        row_text(active, "Description") if active is not None else row_text(variant, "SupportText")
    )
    if description.startswith(("[DNT", "[UNUSED")):
        return "Primary description marked internal by the client"
    return None


def check_description(arguments: Mapping[str, str], description: str) -> list[dict[str, object]]:
    """
    Some gems describe their entire effect through translated stat lines.

    Returns:
        The computed value.
    """
    actual = arguments.get("gem_description", "").strip().replace("{{!}}", "|")
    expected = process_keywords(description or "").strip()
    if expected != actual:
        return [
            {
                "severity": "error",
                "check": "wrong_description",
                "expected": expected,
                "actual": actual,
            }
        ]
    if not expected and not any(
        SECTION_TEXT.fullmatch(key) and text.strip() for key, text in arguments.items()
    ):
        return [{"severity": "review", "check": "no_description"}]
    return []


def _control_only(owner: Row, rows: Sequence[Row], *, primary: bool) -> bool:
    """
    Untranslated trigger, targeting and movement controls do not make a tooltip.

    Returns:
        The computed value.
    """
    if not rows or any(
        row_get(row, "FloatStats") or row_get(row, "AdditionalStats") for row in rows
    ):
        return False
    for stat in row_raw_list(owner, "ImplicitStats"):
        # A new public flag without a translation still needs an editor.
        if stat is None or not (isinstance(stat, DatRecord) or is_mapping(stat)):
            return False
        if row_get(stat, "IsPublic") and game_id(stat) not in {
            "disable_all_skill_indicators",
            "ignore_talisman_inherent_form_restriction",
            "projectile_uses_contact_direction",
            "projectile_uses_contact_position",
            "skill_unusable",
        }:
            return False
    controls = {
        "skill_disabled_unless_cloned",
        "skill_desired_amount_override",
        "movement_speed_+%_final_while_performing_action",
        "movement_speed_acceleration_+%_per_second_while_performing_action",
        "movement_speed_while_performing_action_locked_duration_%",
    }
    for stat, amount in zip(
        row_raw_list(owner, "ConstantStats"),
        row_raw_list(owner, "ConstantStatsValues"),
        strict=True,
    ):
        if stat is None or not (isinstance(stat, DatRecord) or is_mapping(stat)):
            return False
        key = game_id(stat)
        # The primary spear's reach is stored and independently checked in
        # gem_stats. It is not a second damage/radius line for the explosion.
        if primary and key == "main_hand_weapon_range_+" and not row_get(stat, "IsPublic"):
            continue
        if (
            key == "support_%_chance_to_trigger_forward_sword_on_attack_hit"
            and amount == _FULL_TRIGGER_CHANCE
        ):
            continue
        if key not in controls:
            return False
    return True


def _level_rows(value: object) -> Sequence[Row]:
    if isinstance(value, DatRecord) or is_mapping(value):
        return [value]
    if isinstance(value, IndexResult):
        return list(cast("list[Row]", value))
    if isinstance(value, list):
        return [
            item
            for item in cast("list[object]", value)
            if isinstance(item, DatRecord) or is_mapping(item)
        ]
    return []


def section_findings(
    arguments: Mapping[str, str],
    owners: Mapping[str, Row],
    levels: Mapping[IndexKey, IndexResult],
    source_text: Mapping[str, str],
    *,
    primary: Row | None,
) -> Iterator[dict[str, object]]:
    """
    Check the final wikitext against each stat set before grouping and display order.

    Yields:
        The computed values.
    """

    def body(value: str) -> str:
        return "\n".join(line.strip() for line in value.replace("<br>", "\n").splitlines()).strip()

    sections = [
        (arguments.get(key.removesuffix("text") + "name", "").strip(), body(text))
        for key, text in arguments.items()
        if SECTION_TEXT.fullmatch(key)
    ]
    counts = Counter(line for _, text in sections for line in set(text.splitlines()) if line)
    repeated = {line for line, count in counts.items() if count > 1}
    if repeated:
        # A projectile and its explosion can share conversion or damage. Require
        # distinct named hits and a complete independently translated block for each.
        shared = [
            (name, text) for name, text in sections if repeated.intersection(text.splitlines())
        ]
        names = {name.casefold() for name, _ in shared if name}
        texts = {text for _, text in shared}
        if not (
            len(names) == len(texts) == len(shared)
            and texts.issubset(body(text) for text in source_text.values())
        ):
            yield {
                "severity": "review",
                "check": "repeated_section_lines",
                "lines": sorted(repeated),
            }
    if len(owners) > 1 and len(sections) < len(owners):
        # Unnamed effects can be joined in one block. Display order can also
        # coalesce identical summons. Match whole lines, never partial numbers.
        blocks = [f"\n{text}\n" for _, text in sections]
        unexplained: list[str] = []
        for key, owner in owners.items():
            if key in source_text:
                translated = body(source_text[key])
                if translated and any(f"\n{translated}\n" in block for block in blocks):
                    continue
                if not translated and _control_only(
                    owner,
                    _level_rows(levels.get(cast("IndexKey", owner))),
                    primary=owner == primary,
                ):
                    continue
            unexplained.append(key)
        if unexplained:
            yield {
                "severity": "review",
                "check": "fewer_sections_than_stat_owners",
                "owners": sorted(owners),
                "unaccounted_owners": sorted(unexplained),
                "sections": len(sections),
            }
