"""Field-scoped review of an existing Item template."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from difflib import unified_diff
from typing import Protocol, cast

from mwparserfromhell.nodes.extras import Parameter

from pypoe.export.draft import ItemKey
from pypoe.wiki.numeric import ITEM_RANGES, item_update
from pypoe.wiki.poe2.article import ArticleTemplate, article_fields, replace_value
from pypoe.wiki.poe2.gems.comparison import projection_fields
from pypoe.wiki.poe2.gems.infobox import (
    GEM_CLASSES,
    GEM_ITEM_CLASSES,
    GEM_TABLES,
    CompactGem,
    decode_gem,
    flat_gem,
    gem_table_rows,
    progression_field,
)
from pypoe.wiki.wikitext import format_template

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
        raise ValueError("Article has bot restrictions")
    if HISTORICAL.search(article):
        raise UnavailableItemError("Article is marked as historical or unreleased")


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
        raise ValueError("Gem infobox: regenerate with 'pypoe gem export' and merge manually")
    if (
        not fields.get("class_id")
        or fields.get("rarity_id", "normal") != "normal"
        or fields.get("base_item")
    ):
        raise ValueError("Expected an ordinary base item, not a unique or unidentified item")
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
        raise UnavailableItemError("Item is marked as historical or unavailable")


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
            raise ValueError(f"{' and '.join(sorted(pair))} must be reviewed together")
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


def _validate_gem_compatibility(
    before: Mapping[str, str], gem: CompactGem, cls: str, key: ItemKey
) -> None:
    if (
        before["class_id"] != cls
        or key.skill != gem.key.skill
        or (key.variant and key.variant != gem.key.variant)
        or before.get("rarity_id", "normal") != "normal"
    ):
        raise ValueError("Existing and generated Item identify different skill variants")


def _validate_gem_tables(before: Mapping[str, str], after: Mapping[str, str], cls: str) -> None:
    if "gem_format" not in before and GEM_TABLES.intersection(before):
        raise ValueError("Missing gem_format for gem tables")
    if (
        cls in GEM_CLASSES
        and not after.get("gem_level_count")
        and ("gem_level_count" in before or "gem_levels" in before or "level1" in before)
    ):
        raise ValueError("Generated gem would erase the entire existing progression")
    if any(re.match(r"quality_type(?!1_)\d+_stat", k) for k in before) or any(
        row[0] != "1"
        for row in gem_table_rows("gem_quality_stats", before.get("gem_quality_stats", ""))[1:]
    ):
        raise ValueError("Review alternate quality types before migrating this gem")


def _owned_gem_fields(before: Mapping[str, str], after: Mapping[str, str], cls: str) -> set[str]:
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
            raise ValueError(f"Check {key} against the client. No value was exported.")
    owned.update(
        {"required_level", "drop_level"}
        if cls in GEM_CLASSES
        else {"description", "help_text", "stack_size"}
    )
    return owned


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
        raise ValueError("Generated gem identity mismatch")
    if article is None:
        return generated.strip()

    require_editable_article(article)
    target = ArticleTemplate.read(article)
    before = target.fields
    cls = after["class_id"]
    key = _check_identity(before, gem.key.metadata, gem_only=True)
    require_current(before)
    _validate_gem_compatibility(before, gem, cls, key)
    _validate_gem_tables(before, after, cls)
    owned = _owned_gem_fields(before, after, cls)
    expected = {key: value for key, value in before.items() if key not in owned}
    expected.update((key, value) for key, value in after.items() if key in owned)
    if before.get("gem_format") not in {None, "1", "2", "3"}:
        raise ValueError("Unsupported gem_format on article")
    flat = flat_gem(before)
    if projection_fields(expected) == (projection_fields(before) if flat else None):
        return article
    proposed = target.merge(source, owned, regroup=not flat)
    if article_fields(proposed) != expected:
        raise ValueError("Gem migration did not preserve the surrounding Item fields")
    return proposed


def _check_identity(fields: Mapping[str, str], item_id: str, *, gem_only: bool) -> ItemKey:
    cls = fields.get("class_id")
    key = ItemKey.from_fields(fields)
    if key.metadata != item_id or not cls or (gem_only and cls not in GEM_ITEM_CLASSES):
        raise ValueError("Item identity or class does not match the requested source record")
    if cls in GEM_CLASSES and not key.skill:
        raise ValueError("Gem Item must have an explicit skill_id")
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
        raise ValueError(f"Generated value for {key} changes Item template structure")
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


def _field_dependencies(
    key: str, existing: Mapping[str, str], after: Mapping[str, str]
) -> list[str]:
    if group := re.match(r"quality_type\d+_", key):
        return [other for other in existing.keys() | after.keys() if other.startswith(group[0])]
    if match := re.fullmatch(r"(.+stat\d+_)(id|value)", key):
        return [match[1] + ("value" if match[2] == "id" else "id")]
    if key.endswith("_cost_amounts"):
        return ["static_cost_types"]
    if key == "static_cost_types":
        return [
            other for other in existing.keys() | after.keys() if other.endswith("_cost_amounts")
        ]
    return []


def _default_selection(
    existing: Mapping[str, str], after: Mapping[str, str], *, gem: bool
) -> set[str]:
    return {
        key
        for key in existing
        if editable_field(key, gem=gem)
        and after.get(key)
        and after[key] != existing[key]
        and "<!--" not in existing[key]
        and not re.fullmatch(r"level\d+", key)
        and not key.startswith("quality_type")
    }


def _requested_selection(
    requested: Sequence[str], after: Mapping[str, str], *, gem: bool
) -> set[str]:
    for key in requested:
        if not editable_field(key, gem=gem) or not after.get(key):
            raise ValueError(f"{key} is not a supported field with a generated value")
    return set(requested)


def _blocked_selection(
    selected: set[str], existing: Mapping[str, str], after: Mapping[str, str]
) -> set[str]:
    return {
        key
        for key in selected
        if any(
            dep not in selected and existing.get(dep) != after.get(dep)
            for dep in _field_dependencies(key, existing, after)
        )
    }


def selected_fields(
    existing: Mapping[str, str], candidate: Mapping[str, object], requested: Sequence[str]
) -> list[str]:
    gem = existing["class_id"] in GEM_CLASSES
    after = {key: str(value).strip() for key, value in candidate.items() if value is not None}
    if len(set(requested)) != len(requested):
        raise ValueError("Select a field at most once")
    selected = (
        _requested_selection(requested, after, gem=gem)
        if requested
        else _default_selection(existing, after, gem=gem)
    )
    while blocked := _blocked_selection(selected, existing, after):
        if requested:
            raise ValueError(
                f"{', '.join(sorted(blocked))} and related fields must be reviewed together"
            )
        selected -= blocked
    return sorted(selected)


def _validate_review_inputs(
    article: str,
    before: Mapping[str, str],
    after: Mapping[str, str],
    fields: Sequence[str],
    *,
    gem_only: bool,
) -> None:
    if not gem_only:
        require_guided_item(before, article)
        require_guided_item(after)
        _check_guided_fields(before, after, fields)
    if fields and ("gem_format" in before or "gem_format" in after):
        raise ValueError(
            "Compact gem infobox: regenerate with 'pypoe gem export' and merge manually"
        )


def _validate_review_identity(
    before: Mapping[str, str], after: Mapping[str, str], item_id: str, *, gem_only: bool
) -> None:
    before_id = _check_identity(before, item_id, gem_only=gem_only)
    after_id = _check_identity(after, item_id, gem_only=gem_only)
    if not before_id.metadata or not after_id.metadata:
        raise ValueError("Existing and generated Item need an identity")
    if any(before.get(key) != after.get(key) for key in ("class_id", "skill_id")):
        raise ValueError("Existing and generated Item identify different skill variants")


def _apply_review_field(block: ArticleTemplate, key: str, value: str) -> None:
    item, params = block.template, block.params
    if key not in params:
        item.params.append(Parameter(key, f" {value}\n"))
        return
    target = block.fields
    if target[key] != value:
        param = params[key]
        if cast("_CommentFilter", cast("object", param.value)).filter_comments():
            raise ValueError(f"Selected field {key} contains an editor comment")
        replace_value(param, value)


def _apply_review_fields(
    block: ArticleTemplate,
    after: dict[str, str],
    fields: Sequence[str],
    *,
    gem: bool,
) -> None:
    for key in fields:
        if not editable_field(key, gem=gem):
            raise ValueError(f"Not a selectable mechanical Item field: {key}")
        if key not in after or not after[key]:
            raise ValueError(f"No nonempty generated value for {key}; review removals manually")
        value = _value(key, after[key])
        _apply_review_field(block, key, value)
        after[key] = value


def _validate_round_trip(
    proposed: str, before: dict[str, str], after: Mapping[str, str], fields: Sequence[str]
) -> None:
    expected = before | {key: after[key] for key in fields}
    if article_fields(proposed) != expected:
        raise ValueError("Proposed edit does not round-trip as one Item template")


def _validate_review_tables(before: Mapping[str, str], after: Mapping[str, str]) -> None:
    for source in (before, after):
        if "gem_format" not in source and GEM_TABLES.intersection(source):
            raise ValueError("Missing gem_format for gem tables")


def _normalize_gem_tables(before: Mapping[str, str], after: dict[str, str]) -> None:
    old, new = decode_gem(before), decode_gem(after)
    for key in GEM_TABLES & before.keys() & after.keys():
        if sorted(gem_table_rows(key, old[key])) == sorted(gem_table_rows(key, new[key])):
            after[key] = before[key]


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
    before = block.fields
    after = {key: str(value).strip() for key, value in generated.items() if value is not None}
    _validate_review_inputs(article, before, after, fields, gem_only=gem_only)
    _validate_review_identity(before, after, item_id, gem_only=gem_only)
    gem = before.get("class_id") in GEM_CLASSES
    if len(fields) != len(set(fields)):
        raise ValueError("Select a field at most once")
    _apply_review_fields(block, after, fields, gem=gem)
    proposed = str(block.code)
    # Reparse once to confirm additions/replacements did not swallow neighboring parameters.
    _validate_round_trip(proposed, before, after, fields)
    # Compare normalized cells but report the actual editable source blocks,
    # never the internal wide representation used by the DAT audit.
    _validate_review_tables(before, after)
    _normalize_gem_tables(before, after)
    changes = [
        {"field": key, "article": before.get(key), "generated": after.get(key)}
        for key in sorted(before.keys() | after.keys())
        if before.get(key) != after.get(key)
    ]
    return ArticleReview(proposed=proposed, changes=changes, diff=article_diff(article, proposed))
