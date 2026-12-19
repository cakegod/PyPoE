"""Field-scoped review of an existing Item template."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from difflib import unified_diff
from typing import Protocol, cast

from mwparserfromhell.nodes.extras import Parameter

from PyPoE.export.draft import ItemKey
from PyPoE.wiki.numeric import ITEM_RANGES, item_update
from PyPoE.wiki.poe2.article import ArticleTemplate, article_fields, replace_value
from PyPoE.wiki.poe2.gems.comparison import projection_fields
from PyPoE.wiki.poe2.gems.infobox import (
    GEM_CLASSES,
    GEM_ITEM_CLASSES,
    GEM_TABLES,
    CompactGem,
    decode_gem,
    flat_gem,
    gem_table_rows,
    progression_field,
)
from PyPoE.wiki.wikitext import format_template

HISTORICAL = re.compile(
    r"\{\{\s*(?:Template\s*:\s*)?(?:Historical[\s_]+content|Unreleased)\s*[|}]", re.IGNORECASE
)


class _CommentFilter(Protocol):
    def filter_comments(self, *, recursive: bool = ...) -> list[object]: ...


_BOT_RESTRICTIONS = re.compile(r"\{\{\s*(?:Template\s*:\s*)?(?:nobots|bots)\s*[|}]", re.IGNORECASE)

_MECHANICS = re.compile(
    r"(?:gem_tags|gem_tier|support_item_level|(?:strength|dexterity|intelligence)_percent|gem_description|active_skill_name|additional_skill_ids|is_support|support_gem_category|item_class_id_restriction|equipment_requirement|cast_time|max_level|stat_text|static_\w+|level[1-9]\d*(?:_\w+)?|quality_type[1-9]\d*_\w+)"
)


# Only these ordinary item fields are owned by the first guided publisher.
# Availability, release/removal history, display names, icons and custom text
# are deliberately not selected just because they are present in an export.
_PAIRS = tuple({f"{stem}_min", f"{stem}_max"} for stem in ITEM_RANGES if stem != "ward")
_BASE_MECHANICS = frozenset(
    {
        "required_level",
        "required_strength",
        "required_dexterity",
        "required_intelligence",
        "attack_speed",
        "critical_strike_chance",
        "block",
        "spirit",
        "stack_size",
    }
).union(*_PAIRS)


def editable_field(key: str, *, gem: bool) -> bool:
    return bool(_MECHANICS.fullmatch(key)) if gem else key in _BASE_MECHANICS


@dataclass(frozen=True, slots=True)
class ArticleReview:
    proposed: str
    changes: list[dict[str, str | None]]
    diff: str


def require_editable_article(article: str) -> None:
    if _BOT_RESTRICTIONS.search(article):
        msg = "Article has bot restrictions"
        raise ValueError(msg)
    if HISTORICAL.search(article):
        msg = "Article is marked as historical or unreleased"
        raise UnavailableItemError(msg)


def require_guided_item(fields: Mapping[str, str], article: str = "") -> None:
    """
    Only current ordinary base items can use field-by-field updates.

    Raises:
        ValueError: If the input is invalid.
    """
    require_editable_article(article)
    if (
        fields.get("class_id") in GEM_ITEM_CLASSES
        or {"gem_format", "skill_id", "gem_effect_id"}.intersection(fields)
        or GEM_TABLES.intersection(fields)
    ):
        msg = "Gem infobox: regenerate with 'pypoe gem export' and merge manually"
        raise ValueError(msg)
    if (
        not fields.get("class_id")
        or fields.get("rarity_id", "normal") != "normal"
        or fields.get("base_item")
    ):
        msg = "Expected an ordinary base item, not a unique or unidentified item"
        raise ValueError(msg)
    require_current(fields)


class UnavailableItemError(ValueError):
    """The infobox explicitly rules out current-item edits."""


# Compatibility for callers that still catch the historical class name.
UnavailableItem = UnavailableItemError


def require_current(fields: Mapping[str, str]) -> None:
    if (
        fields.get("removal_version")
        or fields.get("release_version", "").casefold() == "unreleased"
        or fields.get("is_in_game", "true").casefold() not in {"true", "yes", "1"}
    ):
        msg = "Item is marked as historical or unavailable"
        raise UnavailableItemError(msg)


def _check_guided_fields(
    before: Mapping[str, str], after: Mapping[str, str], fields: Sequence[str]
) -> None:
    # Check the whole range even if one bound is unchanged. Unrelated manual
    # fields are not part of this edit and must not prevent a targeted update.
    scope = set(fields)
    for pair in _PAIRS:
        if scope.isdisjoint(pair):
            continue
        if any(before.get(key) != after.get(key) for key in pair - scope):
            msg = f"{' and '.join(sorted(pair))} must be reviewed together"
            raise ValueError(msg)
        scope.update(pair)
    updates = item_update(
        {key: before[key] for key in scope & before.keys()},
        {key: after[key] for key in scope & after.keys()},
    )
    if not updates:
        return


_GEM_FIELDS = re.compile(
    r"gem_effect_id|gem_tags|gem_tier|support_item_level|gem_min_level|gem_description|active_skill_name|additional_skill_ids|is_support|is_vaal_skill_gem|vaal_variant_id|support_gem_category|item_class_id_restriction|equipment_requirement|cast_time|max_level|stat_text|(?:strength|dexterity|intelligence)_percent|skill_section[1-9]\d*_(?:name|kind|text)|quality_type1_(?:stat[1-9]\d*_(?:id|value)|stat_text|breakpoints)"
)


def merge_gem(article: str | None, generated: str, *, expected_key: ItemKey | None = None) -> str:
    """
    Parse the same complete projection for creates, migrations and updates.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    source = ArticleTemplate.generated(generated)
    after = source.fields
    gem = CompactGem.parse(after)
    if expected_key is not None and gem.key != expected_key:
        msg = "Generated gem identity mismatch"
        raise ValueError(msg)
    if article is None:
        return generated.strip()

    require_editable_article(article)
    target = ArticleTemplate.read(article)
    before = target.fields
    cls = after["class_id"]
    key = _check_identity(before, gem.key.metadata, gem_only=True)
    require_current(before)
    if (
        before["class_id"] != cls
        or key.skill != gem.key.skill
        or (key.variant and key.variant != gem.key.variant)
        or before.get("rarity_id", "normal") != "normal"
    ):
        msg = "Existing and generated Item identify different skill variants"
        raise ValueError(msg)
    if "gem_format" not in before and GEM_TABLES.intersection(before):
        msg = "Missing gem_format for gem tables"
        raise ValueError(msg)
    if (
        cls in GEM_CLASSES
        and not after.get("gem_level_count")
        and ("gem_level_count" in before or "gem_levels" in before or "level1" in before)
    ):
        msg = "Generated gem would erase the entire existing progression"
        raise ValueError(msg)
    if any(re.match(r"quality_type(?!1_)\d+_stat", k) for k in before) or any(
        row[0] != "1"
        for row in gem_table_rows("gem_quality_stats", before.get("gem_quality_stats", ""))[1:]
    ):
        msg = "Review alternate quality types before migrating this gem"
        raise ValueError(msg)
    owned = {
        key
        for key in before.keys() | after.keys()
        if progression_field(key) or _GEM_FIELDS.fullmatch(key)
    }
    # Projectile links are partial and older tables have no reservation column
    # or support item level data. An absent value cannot establish obsolescence.
    for key in ("projectile_speed", "reservation_multiplier", "support_item_level"):
        if key in after:
            owned.add(key)
        elif before.get(key):
            msg = f"Check {key} against the client. No value was exported."
            raise ValueError(msg)
    owned.update(
        {"required_level", "drop_level"}
        if cls in GEM_CLASSES
        else {"description", "help_text", "stack_size"}
    )
    # Keep manual alignment, stat order and equivalent link escaping on current pages.
    expected = {key: value for key, value in before.items() if key not in owned}
    expected.update((key, value) for key, value in after.items() if key in owned)
    if before.get("gem_format") not in {None, "1", "2", "3"}:
        msg = "Unsupported gem_format on article"
        raise ValueError(msg)
    flat = flat_gem(before)
    if projection_fields(expected) == (projection_fields(before) if flat else None):
        return article
    proposed = target.merge(source, owned, regroup=not flat)
    if article_fields(proposed) != expected:
        msg = "Gem migration did not preserve the surrounding Item fields"
        raise ValueError(msg)
    return proposed


def _check_identity(fields: Mapping[str, str], item_id: str, *, gem_only: bool) -> ItemKey:
    cls = fields.get("class_id")
    key = ItemKey.from_fields(fields)
    if key.metadata != item_id or not cls or (gem_only and cls not in GEM_ITEM_CLASSES):
        msg = "Item identity or class does not match the requested source record"
        raise ValueError(msg)
    if cls in GEM_CLASSES and not key.skill:
        msg = "Gem Item must have an explicit skill_id"
        raise ValueError(msg)
    return key


def _value(key: str, generated: str) -> str:
    """
    Apply legacy escaping, rejecting strings that change the template structure.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    text = format_template({key: generated}, "Item", 1)
    block = ArticleTemplate.read(text)
    if str(block.code) != str(block.template) or list(block.params) != [key]:
        msg = f"Generated value for {key} changes Item template structure"
        raise ValueError(msg)
    return block.fields[key]


def article_diff(before: str, after: str) -> str:
    """
    Keep the last removed and added lines separate even without final newlines.

    Returns:
        The computed value.
    """
    return "".join(
        line if line.endswith("\n") else line + "\n"
        for line in unified_diff(
            before.splitlines(keepends=True), after.splitlines(keepends=True), "article", "proposed"
        )
    )


def selected_fields(
    existing: Mapping[str, str], candidate: Mapping[str, object], requested: Sequence[str]
) -> list[str]:
    gem = existing["class_id"] in GEM_CLASSES
    after = {key: str(value).strip() for key, value in candidate.items() if value is not None}
    if len(set(requested)) != len(requested):
        msg = "Select a field at most once"
        raise ValueError(msg)
    if requested:
        for key in requested:
            if not editable_field(key, gem=gem) or not after.get(key):
                msg = f"{key} is not a supported field with a generated value"
                raise ValueError(msg)
        selected = set(requested)
    else:
        selected = {
            key
            for key in existing
            if editable_field(key, gem=gem)
            and after.get(key)
            and after[key] != existing[key]
            and "<!--" not in existing[key]
            and not re.fullmatch(r"level\d+", key)
            and not key.startswith("quality_type")
        }

    # ID/value pairs, cost vectors and quality groups must stay aligned.
    # A removed dependency can make another selected field unsafe.
    def dependencies(key: str) -> list[str]:
        if group := re.match(r"quality_type\d+_", key):
            return [k for k in existing.keys() | after.keys() if k.startswith(group[0])]
        if match := re.fullmatch(r"(.+stat\d+_)(id|value)", key):
            return [match[1] + ("value" if match[2] == "id" else "id")]
        if key.endswith("_cost_amounts"):
            return ["static_cost_types"]
        if key == "static_cost_types":
            return [k for k in existing.keys() | after.keys() if k.endswith("_cost_amounts")]
        return []

    while blocked := {
        key
        for key in selected
        if any(
            dep not in selected and existing.get(dep) != after.get(dep) for dep in dependencies(key)
        )
    }:
        if requested:
            msg = f"{', '.join(sorted(blocked))} and related fields must be reviewed together"
            raise ValueError(msg)
        selected -= blocked
    return sorted(selected)


def review_article(
    article: str,
    generated: Mapping[str, object],
    item_id: str,
    fields: Sequence[str] = (),
    *,
    gem_only: bool = True,
) -> ArticleReview:
    """
    Report all differences; replace only explicitly selected mechanical fields.

    Returns:
        The computed value.

    Raises:
        ValueError: If the input is invalid.
    """
    block = ArticleTemplate.read(article)
    item, params, before = block.template, block.params, block.fields
    after = {key: str(value).strip() for key, value in generated.items() if value is not None}
    if not gem_only:
        require_guided_item(before, article)
        require_guided_item(after)
        _check_guided_fields(before, after, fields)
    if fields and ("gem_format" in before or "gem_format" in after):
        msg = "Compact gem infobox: regenerate with 'pypoe gem export' and merge manually"
        raise ValueError(msg)
    before_id = _check_identity(before, item_id, gem_only=gem_only)
    after_id = _check_identity(after, item_id, gem_only=gem_only)
    if not before_id.metadata or not after_id.metadata:
        msg = "Existing and generated Item need an identity"
        raise ValueError(msg)
    gem = before.get("class_id") in GEM_CLASSES
    if any(before.get(key) != after.get(key) for key in ("class_id", "skill_id")):
        msg = "Existing and generated Item identify different skill variants"
        raise ValueError(msg)
    if len(fields) != len(set(fields)):
        msg = "Select each field at most once"
        raise ValueError(msg)

    for key in fields:
        if not editable_field(key, gem=gem):
            msg = f"Not a selectable mechanical Item field: {key}"
            raise ValueError(msg)
        if key not in after or not after[key]:
            msg = f"No nonempty generated value for {key}; review removals manually"
            raise ValueError(msg)
        value = _value(key, after[key])
        if key not in params:
            item.params.append(Parameter(key, f" {value}\n"))
        elif before[key] != value:
            param = params[key]
            if cast("_CommentFilter", cast("object", param.value)).filter_comments():
                msg = f"Selected field {key} contains an editor comment"
                raise ValueError(msg)
            replace_value(param, value)
        after[key] = value

    proposed = str(block.code)
    # Reparse once to confirm additions/replacements did not swallow neighboring parameters.
    expected = before | {key: after[key] for key in fields}
    if article_fields(proposed) != expected:
        msg = "Proposed edit does not round-trip as one Item template"
        raise ValueError(msg)
    # Compare normalized cells but report the actual editable source blocks,
    # never the internal wide representation used by the DAT audit.
    for source in (before, after):
        if "gem_format" not in source and GEM_TABLES.intersection(source):
            msg = "Missing gem_format for gem tables"
            raise ValueError(msg)
    old, new = decode_gem(before), decode_gem(after)
    for key in GEM_TABLES & before.keys() & after.keys():
        if sorted(gem_table_rows(key, old[key])) == sorted(gem_table_rows(key, new[key])):
            after[key] = before[key]
    changes = [
        {"field": key, "article": before.get(key), "generated": after.get(key)}
        for key in sorted(before.keys() | after.keys())
        if before.get(key) != after.get(key)
    ]
    return ArticleReview(proposed=proposed, changes=changes, diff=article_diff(article, proposed))
