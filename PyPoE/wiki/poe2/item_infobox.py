"""One editable Item layout for PoE 2 base items, uniques and gems."""

import re
from collections.abc import Mapping
from itertools import count
from textwrap import indent

from mwparserfromhell import parse
from mwparserfromhell.nodes import Text

from PyPoE.wiki.poe2.article import article_fields
from PyPoE.wiki.poe2.gems.infobox import GEM_FORMAT, GEM_TABLES, decode_gem, gem_table_rows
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


def legacy_gem_draft(fields: Mapping[str, str]) -> str:
    """Expand one generated Item for readers that iterate level1, level2, … and stop at a gap."""
    data = decode_gem(fields)
    if data.pop("gem_format", None) != str(GEM_FORMAT):
        raise ValueError("Expected a newly generated gem infobox")
    if (fixed := data.pop("gem_fixed_level", None)) and fixed != "1":
        raise ValueError(f"The legacy reader cannot represent a fixed skill at level {fixed}")

    def rows(key: str) -> list[list[str]]:
        return gem_table_rows(key, data.pop(key, ""))[1:]

    # The current public reader has one stat block. Preserve each effect and its heading.
    sections = []
    for i in count(1):
        prefix = f"skill_section{i}_"
        if prefix + "text" not in data:
            break
        label = data.pop(prefix + "name", "")
        data.pop(prefix + "kind", None)
        body = "<br>".join(line.strip() for line in data.pop(prefix + "text").splitlines())
        sections.append(f"'''{label}'''<br>{body}" if label else body)
    if any(key.startswith("skill_section") for key in data):
        raise ValueError("Legacy gem requires consecutive effect sections with text")
    if sections:
        data["stat_text"] = "<br>".join(filter(None, [data.get("stat_text"), *sections]))
    for field, value in rows("gem_static"):
        data[f"static_{field}"] = value
    levels = gem_table_rows("gem_levels", data.pop("gem_levels", ""))
    if levels:
        for level, *values in levels[1:]:
            data[f"level{level}"] = "True"
            for name, value in zip(levels[0][1:], values, strict=True):
                if value:
                    data[f"level{level}_{name}"] = value
    for level, text_value in rows("gem_level_text"):
        data[f"level{level}_stat_text"] = text_value
    for table in ("gem_stats", "gem_quality_stats"):
        for group, slot, stat, value in rows(table):
            if table == "gem_quality_stats":
                prefix = f"quality_type{group}"
            else:
                prefix = "static" if group == "0" else f"level{group}"
            data[f"{prefix}_stat{slot}_id"] = stat
            data[f"{prefix}_stat{slot}_value"] = value

    draft = format_template(data, "Item", 40)
    if article_fields(draft) != data:
        raise ValueError("Legacy gem arguments changed during wikitext formatting")
    return draft
