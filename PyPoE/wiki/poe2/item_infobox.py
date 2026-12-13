"""One editable Item layout for PoE 2 base items, uniques and gems."""

import re
from collections.abc import Mapping
from textwrap import indent

from mwparserfromhell import parse
from mwparserfromhell.nodes import Text

from PyPoE.wiki.poe2.gems.infobox import GEM_TABLES, decode_gem, gem_table_rows
from PyPoE.wiki.wikitext import format_template


def _aligned_rows(rows: list[list[str]]) -> list[str]:
    widths = [max(map(len, column)) for column in zip(*rows, strict=True)]
    return [
        " ; ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in rows
    ]


def _aligned_table(key: str, value: str) -> str:
    rows = gem_table_rows(key, value)
    return "\n".join(_aligned_rows(rows))


# Blank lines separate editor tasks. Unrecognized fields remain visible in mechanics.
_GROUPS = (
    "gem_format name class_id rarity_id base_item metadata_id base_item_id gem_effect_id skill_id active_skill_name additional_skill_ids size_x size_y tags inventory_icon skill_icon skill_card_cover",
    "gem_tags gem_tier gem_min_level drop_level required_level required_strength required_dexterity required_intelligence strength_percent dexterity_percent intelligence_percent item_class_id_restriction equipment_requirement",
    "quality is_support support_gem_category cast_time gem_description description help_text stat_text static_stat_text",
    "gem_quality_stats",
    "gem_static gem_level_count gem_fixed_level gem_levels gem_stats gem_level_text",
    "flavour_text release_version removal_version",
)
_ORDER = {
    key: (group, index, 0, "")
    for group, keys in enumerate(_GROUPS)
    for index, key in enumerate(keys.split())
}


def _order(key: str) -> tuple[int, int, int, str]:
    if key in _ORDER:
        return _ORDER[key]
    if match := re.fullmatch(r"skill_section(\d+)_(name|kind|text)", key):
        return 2, 100, int(match[1]), str(("name", "kind", "text").index(match[2]))
    if match := re.fullmatch(r"(quality_type|level)(\d+)_(.+)", key):
        return (3 if match[1] == "quality_type" else 4), -1, int(match[2]), match[3]
    if match := re.fullmatch(r"(implicit|explicit)(\d+)_(.+)", key):
        return 2, 60 if match[1] == "implicit" else 70, int(match[2]), match[3]
    return 2, 50, 0, key


def format_item_infobox(data: Mapping[str, object]) -> str:
    """Indent arguments and only the continuation blocks understood by the gem readers."""
    if "gem_format" in data or "gem_level_count" in data or "gem_fixed_level" in data:
        decode_gem(data)
    formatted: dict[str, object] = {}
    breaks = set()
    previous = None
    for key in sorted(data, key=_order):
        value = data[key]
        if value is None:
            continue
        group = _order(key)[0]
        if previous is not None and group != previous:
            breaks.add(key)
        previous = group
        formatted[key] = value
        if not isinstance(value, str):
            continue
        if key in GEM_TABLES:
            formatted[key] = "\n" + indent(_aligned_table(key, value), " " * 8)
        elif re.fullmatch(
            r"(?:quality_type[1-9]\d*|static|level[1-9]\d*)_stat_text|stat_text", key
        ):
            # Preserve authored newlines (leading spaces can change MediaWiki markup).
            if "\n" not in value.strip():
                formatted[key] = "\n" + indent(value.strip().replace("<br>", "<br>\n"), " " * 8)
        elif re.fullmatch(r"skill_section[1-9]\d*_text", key):
            formatted[key] = "\n" + indent(value.lstrip("\n"), " " * 8)
        # A bare pipe is an argument separator even when the same value also
        # contains a piped link or nested template. Escape only outer text.
        if "|" in value and ("[[" in value or "{{" in value):
            formatted[key] = "".join(
                str(node).replace("|", "{{!}}") if isinstance(node, Text) else str(node)
                for node in parse(str(formatted[key])).nodes
            )
    return format_template(formatted, "Item", 0, parameter_indent=4, break_before=breaks)
