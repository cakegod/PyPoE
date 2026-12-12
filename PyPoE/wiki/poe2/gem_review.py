"""Field-scoped review of an existing Item template."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from difflib import unified_diff
from hashlib import sha256

from mwparserfromhell import parse
from mwparserfromhell.nodes import Template
from mwparserfromhell.nodes.extras import Parameter

from PyPoE.wiki.poe2.gem_infobox import (
    GEM_CLASSES,
    GEM_ITEM_CLASSES,
    GEM_TABLES,
    decode_gem,
    gem_table_rows,
)
from PyPoE.wiki.wikitext import format_template

_IDENTITIES = ("metadata_id", "base_item_id")
_MECHANICS = re.compile(
    r"(?:gem_tags|gem_tier|(?:strength|dexterity|intelligence)_percent|"
    r"gem_description|active_skill_name|additional_skill_ids|is_support|support_gem_category|"
    r"item_class_id_restriction|equipment_requirement|cast_time|max_level|stat_text|"
    r"static_\w+|level[1-9]\d*(?:_\w+)?|quality_type[1-9]\d*_\w+)"
)


# Only these ordinary item fields are owned by the first guided publisher.
# Availability, release/removal history, display names, icons and custom text
# are deliberately not selected just because they are present in an export.
_BASE_MECHANICS = frozenset(
    {
        "required_level",
        "required_strength",
        "required_dexterity",
        "required_intelligence",
        "physical_damage_min",
        "physical_damage_max",
        "attack_speed",
        "critical_strike_chance",
        "armour",
        "evasion",
        "energy_shield",
        "block",
        "spirit",
        "stack_size",
        "quality_maximum",
    }
)


def editable_field(key: str, *, gem: bool) -> bool:
    return bool(_MECHANICS.fullmatch(key)) if gem else key in _BASE_MECHANICS


@dataclass(frozen=True, slots=True)
class ArticleReview:
    proposed: str
    changes: list[dict[str, str | None]]
    diff: str


def _item(text: str) -> tuple[object, Template, dict[str, Parameter]]:
    code = parse(text)
    items = [
        node for node in code.filter_templates() if node.name.matches(("Item", "Template:Item"))
    ]
    if len(items) != 1 or not any(node is items[0] for node in code.nodes):
        raise ValueError("Expected exactly one top-level Item template")
    item = items[0]
    params = {}
    for param in item.params:
        name = str(param.name).strip()
        if not param.showkey or not name or name in params:
            raise ValueError(f"Ambiguous Item parameter {name!r}")
        params[name] = param
    return code, item, params


def article_fields(text: str) -> dict[str, str]:
    _, _, params = _item(text)
    return {key: str(param.value).strip() for key, param in params.items()}


def require_guided_item(fields: Mapping[str, str]) -> None:
    if "gem_format" in fields or fields.get("class_id") in GEM_ITEM_CLASSES:
        raise ValueError("Gem infobox: regenerate with 'pypoe gem export' and merge manually")


def item_identity(fields: Mapping[str, str]) -> str:
    identities = [fields[key] for key in _IDENTITIES if key in fields]
    if len(identities) != 1 or not identities[0].startswith("Metadata/"):
        raise ValueError("Item identity does not match an explicit game metadata ID")
    return identities[0]


def _check_identity(fields: Mapping[str, str], item_id: str, *, gem_only: bool) -> None:
    gem = fields.get("class_id") in GEM_CLASSES
    if item_identity(fields) != item_id or not fields.get("class_id") or (gem_only and not gem):
        raise ValueError("Item identity or class does not match the requested source record")
    if gem and not fields.get("skill_id"):
        raise ValueError("Gem Item must have an explicit skill_id")


def _value(key: str, generated: str) -> str:
    """Apply legacy escaping, rejecting strings that change the template structure."""
    text = format_template({key: generated}, "Item", 1)
    code, item, params = _item(text)
    if str(code) != str(item) or list(params) != [key]:
        raise ValueError(f"Generated value for {key} changes Item template structure")
    return str(params[key].value).strip()


def review_article(
    article: str,
    generated: Mapping[str, object],
    item_id: str,
    fields: Sequence[str] = (),
    *,
    gem_only: bool = True,
) -> ArticleReview:
    """Report all differences; replace only explicitly selected mechanical fields."""
    code, item, params = _item(article)
    before = {key: str(param.value).strip() for key, param in params.items()}
    after = {key: str(value).strip() for key, value in generated.items() if value is not None}
    if fields and ("gem_format" in before or "gem_format" in after):
        raise ValueError(
            "Compact gem infobox: regenerate with 'pypoe gem export' and merge manually"
        )
    _check_identity(before, item_id, gem_only=gem_only)
    _check_identity(after, item_id, gem_only=gem_only)
    gem = before.get("class_id") in GEM_CLASSES
    if any(before.get(key) != after.get(key) for key in ("class_id", "skill_id")):
        raise ValueError("Existing and generated Item identify different skill variants")
    if len(fields) != len(set(fields)):
        raise ValueError("Select each field at most once")

    for key in fields:
        if not editable_field(key, gem=gem):
            raise ValueError(f"Not a selectable mechanical Item field: {key}")
        if key not in after or not after[key]:
            raise ValueError(f"No nonempty generated value for {key}; review removals manually")
        value = _value(key, after[key])
        if key not in params:
            item.params.append(Parameter(key, f" {value}\n"))
        elif before[key] != value:
            param = params[key]
            if param.value.filter_comments():
                raise ValueError(f"Selected field {key} contains an editor comment")
            original = str(param.value)
            leading = original[: len(original) - len(original.lstrip())]
            trailing = original[len(original.rstrip()) :] if original.strip() else ""
            param.value = leading + value + trailing
        after[key] = value

    proposed = str(code)
    # Reparse once to confirm additions/replacements did not swallow neighboring parameters.
    _, _, check = _item(proposed)
    expected = before | {key: after[key] for key in fields}
    if {key: str(param.value).strip() for key, param in check.items()} != expected:
        raise ValueError("Proposed edit does not round-trip as one Item template")
    # Compare normalized cells but report the actual editable source blocks,
    # never the internal wide representation used by the DAT audit.
    for source in (before, after):
        if "gem_format" not in source and GEM_TABLES.intersection(source):
            raise ValueError("Missing gem_format for gem tables")
    old, new = decode_gem(before), decode_gem(after)
    for key in GEM_TABLES & before.keys() & after.keys():
        if sorted(gem_table_rows(key, old[key])) == sorted(gem_table_rows(key, new[key])):
            after[key] = before[key]
    changes = [
        {"field": key, "article": before.get(key), "generated": after.get(key)}
        for key in sorted(before.keys() | after.keys())
        if before.get(key) != after.get(key)
    ]
    diff = "".join(
        unified_diff(
            article.splitlines(keepends=True),
            proposed.splitlines(keepends=True),
            "article",
            "proposed",
        )
    )
    return ArticleReview(proposed=proposed, changes=changes, diff=diff)


def content_digest(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()
