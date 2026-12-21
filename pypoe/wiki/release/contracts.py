"""Match generated fields to the templates and game identities of each wiki."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
lazy from collections.abc import Iterator
lazy from decimal import Decimal

from pypoe.export.catalog import RESOURCES
from pypoe.export.draft import Draft, ItemKey
from pypoe.wiki.numeric import ITEM_RANGES, item_update, random_stats
from pypoe.wiki.poe1 import GEM_CLASSES as POE1_GEMS
from pypoe.wiki.poe2.article import ArticleTemplate, comparison_fields
from pypoe.wiki.poe2.gems.infobox import GEM_ITEM_CLASSES
from pypoe.wiki.poe2.item_constants import (
    IGNORE_DROP_LEVEL_CLASSES,
    LEGACY_METADATA_ALIASES,
)
from pypoe.wiki.poe2.publishing.article_review import (
    merge_gem,
    require_current,
    require_editable_article,
)
from pypoe.wiki.release.tooltips import TOOLTIPS, TooltipReview
from pypoe.wiki.sites import SITES
from pypoe.wiki.skill_fields import POE1_FIELDS
lazy from pypoe.wiki.api import Snapshot

_POE2_GAME = 2


@dataclass(frozen=True, slots=True)
class Family:
    resource: str
    namespace: int
    # Fields whose absence is meaningful. Never delete an arbitrary old argument.
    optional: str = ""
    series: str = ""
    cargo: str = ""
    identity: str = "id"

    @property
    def template(self) -> str:
        return RESOURCES[self.resource].template

    def owned(self, before: dict[str, str], after: dict[str, str]) -> set[str]:
        keys = set(after).union(self.optional.split())
        if bool(self.series):
            keys.update(key for key in before if bool(re.fullmatch(self.series, key)))
        keys.difference_update(
            {
                "id",
                "release_version",
                "removal_version",
                "is_in_game",
                "icon",
                "screenshot",
                "tier_text",
                "entry_text",
            }
        )
        if self.template == "Item":
            keys.difference_update(_ITEM_EDITOR_FIELDS)
            # CurrencyItems can supply only the introductory sentence of an
            # editor's tooltip. A new field is useful, replacing the whole
            # existing parameter would lose lists, links and annotations.
            keys.difference_update(before.keys() & set(TOOLTIPS))
            keys = {
                key
                for key in keys
                if not bool(re.fullmatch(r"inherent_skill\d+_(?:min|max)_level", key))
                or key not in before
            }
        if "tags" in after and set(after["tags"].split(", ")) == set(
            before.get("tags", "").split(", ")
        ):
            keys.discard("tags")
        return keys


_ITEM_EDITOR_FIELDS = frozenset(
    [
        "name",
        "name_list",
        "metadata_id",
        "base_item_id",
        "class_id",
        "rarity_id",
        "inventory_icon",
        "skill_icon",
        "skill_card_cover",
        "map_series_icon",
        "drop_enabled",
        "drop_rarities_ids",
        "drop_text",
        "quality",
        "frame_type",
    ]
)
_STATS = r"stat[1-9]\d*_(?:id|min|max|value)"
_WEIGHTS = r"spawn_weight[1-9]\d*_(?:tag|value)"
FAMILIES = {
    "gems": Family("gem", 0, cargo="items.metadata_id"),
    "items": Family("item", 0, series=r"implicit[1-9]\d*", cargo="items.metadata_id"),
    "mods": Family(
        "mod",
        10004,
        """mod_groups mod_type domain_name required_level max_level
        granted_buff_id granted_buff_value granted_skill tags""",
        _STATS + "|" + _WEIGHTS,
        cargo="mods.id",
    ),
    "passives": Family(
        "passive",
        10002,
        """is_keystone is_notable is_multiple_choice is_multiple_choice_option is_jewel_socket
        is_ascendancy_starting_node is_atlas_starting_node is_icon_only is_attribute is_free
        is_atlas_passive skill_points weapon_points_granted buff_id granted_skill ascendancy_class
        atlas_sub_tree connections stat_text""",
        _STATS + r"|tree[1-9]\d*_(?:connections|id)",
        cargo="passive_skills.id",
    ),
    "areas": Family(
        "area",
        10012,
        """connection_ids modifier_ids boss_monster_ids has_waypoint is_map_area is_unique_map_area
        is_town_area is_hideout_area parent_area_id level_restriction_max""",
        cargo="areas.id",
    ),
    "ascendancies": Family("ascendancy", 0, cargo="ascendancy_classes.name"),
    "uniques": Family("unique", 0),
    "modules": Family("module", 828),
}


# PoE 1 uses separate Skill articles and numbered level rows. Only fields
# emitted by the builder belong to the group, never arbitrary level notes.
_SKILL_FIELDS = "|".join(sorted({column.target for column in POE1_FIELDS.columns}))
_LEVELS = (
    rf"level[1-9]\d*|(?:static|level[1-9]\d*)_(?:{_SKILL_FIELDS}|stat_text|level_requirement)"
    r"|(?:static|level[1-9]\d*|quality_type1)_stat[1-9]\d*_(?:id|value)"
    r"|quality_type1_(?:stat_text|breakpoints)"
)
_GEM_LEVELS = r"level[1-9]\d*_(?:experience|(?:level|strength|dexterity|intelligence)_requirement)"
_POE1 = {
    "items": Family(
        "item", 0, series=r"(?:implicit|enchantment)[1-9]\d*", cargo="items.metadata_id"
    ),
    "gems": Family("gem", 0, series=_GEM_LEVELS, cargo="items.metadata_id"),
    "skills": Family(
        "skill",
        10010,
        "is_support max_level support_gem_letter",
        _LEVELS,
        "skills.skill_id",
        "skill_id",
    ),
    "mods": Family(
        "mod",
        10004,
        "mod_groups mod_type required_level granted_buff_id granted_buff_value granted_skill tags",
        _STATS
        + "|"
        + _WEIGHTS
        + r"|generation_weight[1-9]\d*_(?:tag|value)|granted_effect[1-9]\d*_(?:id|level)|sell_price[1-9]\d*_(?:name|amount)",
        "mods.id",
    ),
    "passives": Family(
        "passive",
        10002,
        """is_keystone is_notable is_multiple_choice is_multiple_choice_option is_jewel_socket
        is_ascendancy_starting_node is_icon_only is_atlas_passive skill_points ascendancy_class
        connections is_anointment_only is_expansion mastery is_atlas_wormhole descendancy_class
        is_genesis_passive is_genesis_starting_node is_genesis_womb genesis_branch""",
        r"(?:ruthless_)?" + _STATS + r"|tree[1-9]\d*_(?:connections|id)",
        "passive_skills.id",
    ),
    "masteries": Family(
        "mastery",
        10000,
        series=r"effect[1-9]\d*_(?:id|stat_text|stat[1-9]\d*_(?:id|value))",
        cargo="masteries.id",
    ),
    "areas": Family(
        "area",
        10012,
        """connection_ids modifier_ids boss_monster_ids has_waypoint is_map_area is_unique_map_area
        is_town_area is_hideout_area parent_area_id level_restriction_max monster_ids vaal_area_ids
        is_vaal_area is_labyrinth_area is_labyrinth_airlock_area is_labyrinth_boss_area""",
        _WEIGHTS,
        "areas.id",
    ),
    "monsters": Family("monster", 10006, cargo="monsters.metadata_id", identity="metadata_id"),
    "incursion": Family("incursion", 0, cargo="incursion_rooms.id"),
    "maps": Family("map", 10016, cargo="items.metadata_id"),
    "modules": FAMILIES["modules"],
    "map-series": FAMILIES["modules"],
    "atlas-nodes": FAMILIES["modules"],
}


_BY_GAME = {1: _POE1, 2: FAMILIES}
DATA_NAMESPACES = {
    game: {
        rule.namespace: topic for topic, rule in families.items() if rule.namespace not in {0, 828}
    }
    for game, families in _BY_GAME.items()
}


def family_for(game: int, topic: str) -> Family:
    try:
        return _BY_GAME[game][topic]
    except KeyError:
        raise ValueError(f"Unknown PoE {game} wiki topic {topic!r}") from None


def _check_poe1_map(draft: Draft, before: dict[str, str], after: dict[str, str]) -> None:
    metadata = ItemKey.from_fields(after).metadata
    internal = draft.internal_name
    map_identity = (
        not bool(internal)
        or internal.partition("#")[0] != metadata
        or not bool(internal.partition("#")[2])
    )
    if (
        map_identity
        or not bool(after.get("map_series"))
        or after.get("class_id") not in {"Map", "MapKey"}
        or (bool(before) and before.get("map_series") != after["map_series"])
    ):
        raise ValueError("Map identity, series or destination mismatch")


_GEM_VARIANT_FIELDS = (
    "secondary_skill_id",
    "ruthless_skill_id",
    "ruthless_secondary_skill_id",
    "vaal_variant_id",
    "awakened_variant_id",
    "regular_variant_id",
)


def _check_poe1_gem(before: dict[str, str], after: dict[str, str]) -> None:
    if not bool(after.get("skill_id")) or "gem_effect_id" in after:
        raise ValueError("Expected a PoE 1 gem with a granted skill")
    if not bool(before):
        return
    if ("base_item_id" in before) != ("base_item_id" in after) or any(
        bool(before.get(key)) and before[key] != after.get(key) for key in _GEM_VARIANT_FIELDS
    ):
        raise ValueError("Gem variant or linked skill mismatch")
    vaal_before = before.get("is_vaal_skill_gem", "").lower() in {"1", "yes", "true"}
    vaal_after = after.get("is_vaal_skill_gem", "").lower() in {"1", "yes", "true"}
    if vaal_before != vaal_after:
        raise ValueError("Gem variant or linked skill mismatch")


def _check_poe1_before(topic: str, before: dict[str, str], after: dict[str, str]) -> None:
    if before.get("alternate_tree") != after.get("alternate_tree"):
        raise ValueError("Alternate passive tree mismatch")
    if bool(before.get("game_mode")) and before["game_mode"] != after.get("game_mode"):
        raise ValueError("Modifier game mode mismatch")
    for key in ("ruthless_stat_text", "has_ruthless_alternate"):
        if bool(before.get(key)) and not bool(after.get(key)):
            raise ValueError(f"No replacement for {key}")
    first = {"gems": "level1_level_requirement", "skills": "level1", "masteries": "effect1_id"}.get(
        topic
    )
    if bool(first) and first in before and not bool(after.get(first)):
        raise ValueError(f"No replacement for {first}")


def _check_poe1_groups(after: dict[str, str]) -> None:
    groups: defaultdict[str, set[str]] = defaultdict(set)
    for key in after:
        if bool(match := _SLOT.fullmatch(key)):
            groups[match[1]].add(match[2])
    for name, parts in groups.items():
        if parts not in _COMPLETE_SLOTS:
            raise ValueError(f"Incomplete {name} group")


def _check_poe1(draft: Draft, before: dict[str, str], after: dict[str, str]) -> None:
    topic = draft.topic
    if topic == "maps":
        _check_poe1_map(draft, before, after)
    if topic == "gems":
        _check_poe1_gem(before, after)
    if topic == "items" and (after.get("class_id") in {"Map", "MapKey"} or "base_item_id" in after):
        raise ValueError("Expected an ordinary base item")
    if bool(before):
        _check_poe1_before(topic, before, after)
    _check_poe1_groups(after)


_SLOT = re.compile(
    r"((?:spawn|generation)_weight\d+|granted_effect\d+|sell_price\d+|(?:(?:effect\d+|quality_type1|level\d+|static|ruthless)_)?stat\d+)_(\w+)"
)
_COMPLETE_SLOTS = (
    {"tag", "value"},
    {"id", "level"},
    {"name", "amount"},
    {"id", "value"},
    {"id", "min", "max"},
)


def _poe1_selection(
    fields: tuple[str, ...],
    owned: set[str],
    after: dict[str, str],
    cleared: frozenset[str],
) -> set[str]:
    selected = set(fields)
    # A cleared client zero may be absent from the generated draft but remains
    # selectable because owned already includes its proven replacement.
    available = owned & (after.keys() | cleared)
    if len(selected) != len(fields) or not selected <= available:
        raise ValueError("Choose distinct generated fields managed by this template")
    for stem in ITEM_RANGES:
        pair = {stem + "_min", stem + "_max"}
        if bool(selected & pair):
            selected.update(pair & owned)
    for pattern in (_GEM_LEVELS, r"implicit[1-9]\d*", r"enchantment[1-9]\d*"):
        if any(re.fullmatch(pattern, k) for k in selected):
            selected.update(k for k in owned if bool(re.fullmatch(pattern, k)))
    return selected


_CLASS_MIGRATIONS = (
    ("QuestItem", "InstanceLocalItem", "quest_item"),
    ("Warstaff", "Spear", "spear"),
    ("ExpeditionLogbook", "Expedition2Logbooks", None),
)


@dataclass(frozen=True, slots=True)
class _ItemUpdate:
    numbers: dict[str, Decimal]
    migrate_metadata: bool = False
    omit_drop_level: bool = False


@dataclass(frozen=True, slots=True)
class _OwnedInputs:
    draft: Draft
    family: Family
    poe1: bool
    before: dict[str, str]
    after: dict[str, str]
    update: _ItemUpdate
    tooltips: TooltipReview | None
    fields: tuple[str, ...]


def _validate_merge_targets(
    draft: Draft, base: Snapshot, family: Family, *, fields: tuple[str, ...]
) -> None:
    if bool(bool(draft.hold) or draft.local_only):
        raise ValueError(draft.hold or draft.local_only)
    if base.model != "wikitext" or not bool(family.template):
        raise ValueError("Unexpected target namespace or content model")
    if draft.topic == "uniques":
        raise ValueError("Reference snapshot has no verified client build")
    if draft.game == 1 and SITES[1].normalize(base.title)[1] != base.namespace:
        raise ValueError("Unexpected PoE 1 namespace")
    if bool(fields) and (base.missing or draft.topic not in {"items", "gems"}):
        raise ValueError("Field selection requires an existing Item article.")
    if base.missing and draft.match_only:
        raise ValueError("A local draft name cannot be used to create an article")


def _merge_compact_gem(
    draft: Draft, base: Snapshot, family: Family, *, fields: tuple[str, ...]
) -> str | None:
    if draft.game == 1 or draft.topic != "gems":
        return None
    if bool(fields):
        raise ValueError("Compact gem fields must be reviewed together")
    if base.namespace != family.namespace:
        raise ValueError("Unexpected target namespace")
    return merge_gem(None if base.missing else base.text, draft.text, expected_key=draft.key)


def _validate_merge_namespace(
    draft: Draft, base: Snapshot, family: Family, after: dict[str, str]
) -> None:
    namespace = (
        0 if draft.topic == "maps" and after.get("class_id") == "MapKey" else family.namespace
    )
    if base.namespace != namespace:
        raise ValueError("Unexpected target namespace")


def _validate_item_identity(draft: Draft, after: dict[str, str], *, poe1: bool) -> None:
    key = ItemKey.from_fields(after)
    gem_classes = POE1_GEMS if poe1 else GEM_ITEM_CLASSES
    if (
        (bool(draft.key) and draft.key != key)
        or not bool(after.get("class_id"))
        or (after["class_id"] in gem_classes) != (draft.topic == "gems")
        or after.get("rarity_id", "normal") != "normal"
    ):
        raise ValueError("Generated Item identity, class or rarity mismatch")


def _validate_generated_identity(
    draft: Draft, family: Family, after: dict[str, str], *, poe1: bool
) -> None:
    if family.template == "Item":
        _validate_item_identity(draft, after, poe1=poe1)
    elif draft.topic == "ascendancies":
        if not bool(after.get("name")) or (
            bool(draft.internal_name) and after["name"] not in {draft.title, draft.internal_name}
        ):
            raise ValueError("Generated ascendancy identity mismatch")
    elif not bool(after.get(family.identity)) or (
        bool(draft.internal_name) and after[family.identity] != draft.internal_name
    ):
        raise ValueError(f"Generated {family.template} game ID mismatch")


def _merge_selected_fields(base: Snapshot, after: dict[str, str], fields: tuple[str, ...]) -> str:
    from pypoe.wiki.poe2.publishing.article_review import review_article, selected_fields

    before = comparison_fields(base.text)
    selected = selected_fields(before, after, fields)
    return review_article(
        base.text, after, ItemKey.from_fields(after).metadata, selected, gem_only=False
    ).proposed


def _item_migration_key(
    draft: Draft, base: Snapshot, before: dict[str, str], after: dict[str, str], key: ItemKey
) -> tuple[ItemKey, bool]:
    before_metadata = before.get("metadata_id", "")
    migratable = draft.game == _POE2_GAME and draft.topic == "items"
    identity_free = (
        "base_item_id" not in before and "skill_id" not in before and "gem_effect_id" not in before
    )
    identity_agrees = (
        identity_free
        and bool(before.get("name"))
        and before.get("name") == after.get("name")
        and base.title == draft.title
    )
    legacy_alias = (
        migratable
        and identity_agrees
        and before_metadata in LEGACY_METADATA_ALIASES
        and LEGACY_METADATA_ALIASES[before_metadata] == key.metadata
    )
    blank_metadata = migratable and identity_agrees and not bool(before_metadata)
    if legacy_alias or blank_metadata:
        return key, True
    return ItemKey.from_fields(before), False


def _item_class_compatible(before: dict[str, str], after: dict[str, str], *, shield: bool) -> bool:
    if shield or before.get("class_id") == after.get("class_id"):
        return True
    tags = set(before.get("tags", "").split(", "))
    return any(
        before.get("class_id") == old
        and after.get("class_id") == new
        and (tag is None or tag in tags)
        for old, new, tag in _CLASS_MIGRATIONS
    )


def _item_update(
    draft: Draft, base: Snapshot, before: dict[str, str], after: dict[str, str]
) -> _ItemUpdate:
    key = ItemKey.from_fields(after)
    migrate_metadata = False
    omit_drop_level = False
    if not base.missing:
        before_key, migrate_metadata = _item_migration_key(draft, base, before, after, key)
        shield = (
            draft.game == _POE2_GAME
            and draft.topic == "items"
            and before.get("class_id") == "Shield"
            and after.get("class_id") in {"TowerShield", "CrestShield", "Targe"}
        )
        if (
            before_key != key
            or (
                before.get("class_id") != after.get("class_id")
                and not _item_class_compatible(before, after, shield=shield)
            )
            or before.get("rarity_id", "normal") != "normal"
        ):
            raise ValueError("Item identity, class or rarity mismatch")
        omit_drop_level = (
            draft.game == _POE2_GAME
            and draft.topic == "items"
            and "drop_level" in before
            and "drop_level" not in after
            and after.get("class_id") in IGNORE_DROP_LEVEL_CLASSES
        )
    numeric_before = (
        {key: value for key, value in before.items() if key != "drop_level"}
        if omit_drop_level
        else before
    )
    numbers = item_update(numeric_before, after, draft.cleared, game=draft.game)
    return _ItemUpdate(numbers, migrate_metadata, omit_drop_level)


def _validate_existing_article(
    draft: Draft, family: Family, before: dict[str, str], after: dict[str, str]
) -> None:
    if draft.topic == "ascendancies":
        if (
            not bool(before.get("name"))
            or before["name"] not in {draft.internal_name, after["name"]}
            or (bool(before.get("id")) and before["id"] != draft.internal_name)
        ):
            raise ValueError("Ascendancy identity mismatch")
    elif family.template != "Item" and before.get(family.identity) != after[family.identity]:
        raise ValueError(f"{family.template} game ID mismatch")
    if draft.topic == "areas":
        for key in ("area_level", "tags", "loading_screen"):
            if bool(before.get(key)) and not bool(after.get(key)):
                raise ValueError(f"No client evidence for {key}. Review the existing value.")
    if (
        draft.topic in {"mods", "passives", "skills"}
        and bool(before.get("stat_text"))
        and not bool(after.get("stat_text"))
    ):
        raise ValueError("No replacement for the existing stat description")
    require_current(before)


def _mod_stat_lines(fields: dict[str, str]) -> list[str]:
    lines = re.split(r"<br\s*/?>", fields.get("stat_text", ""), flags=re.IGNORECASE)
    return sorted(line.strip() for line in lines)


def _owned_fields(inputs: _OwnedInputs) -> set[str]:
    owned = inputs.family.owned(inputs.before, inputs.after)
    if inputs.draft.topic == "mods" and _mod_stat_lines(inputs.before) == _mod_stat_lines(
        inputs.after
    ):
        owned.discard("stat_text")
    if inputs.poe1:
        owned.difference_update(
            inputs.before.keys()
            & {"name", "description", "gem_description", "flavour_text", "skill_icon"}
        )
    if inputs.draft.topic == "items":
        owned.update(inputs.update.numbers)
        if inputs.update.migrate_metadata:
            owned.add("metadata_id")
        if inputs.update.omit_drop_level:
            owned.add("drop_level")
        if not inputs.poe1:
            owned.update(
                (inputs.tooltips or TooltipReview()).updates(
                    inputs.before, inputs.after, item_help=inputs.draft.item_help
                )
            )
    if bool(inputs.fields):
        owned = _poe1_selection(inputs.fields, owned, inputs.after, inputs.draft.cleared)
    return owned


def _render_merge(inputs: _OwnedInputs, base: Snapshot, owned: set[str]) -> str:
    before, after = inputs.before, inputs.after
    if all(before.get(key) == after.get(key) for key in owned):
        return base.text
    target = ArticleTemplate.read(base.text, inputs.family.template)
    source = ArticleTemplate.generated(inputs.draft.text, inputs.family.template)
    if target.fields != before or source.fields != after:
        raise ValueError("Field comparison disagrees with the editable template")
    return target.merge(source, owned)


def merge(
    draft: Draft,
    base: Snapshot,
    *,
    tooltips: TooltipReview | None = None,
    fields: tuple[str, ...] = (),
) -> str:
    """Update only a positively identified template in its real namespace.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    family = family_for(draft.game, draft.topic)
    poe1 = draft.game == 1
    _validate_merge_targets(draft, base, family, fields=fields)
    if bool(gem := _merge_compact_gem(draft, base, family, fields=fields)):
        return gem
    require_editable_article(base.text)
    after = comparison_fields(draft.text, family.template, generated=True)
    _validate_merge_namespace(draft, base, family, after)
    _validate_generated_identity(draft, family, after, poe1=poe1)
    if bool(fields) and not poe1:
        return _merge_selected_fields(base, after, fields)
    before = {} if base.missing else comparison_fields(base.text, family.template)
    if poe1:
        _check_poe1(draft, before, after)
    if draft.topic == "passives":
        counts = random_stats(after)
        if random_stats(before) is not None and counts is None:
            raise ValueError("No replacement for the existing random_stats range")
    update = (
        _item_update(draft, base, before, after) if family.template == "Item" else _ItemUpdate({})
    )
    if base.missing:
        return draft.text.strip()
    _validate_existing_article(draft, family, before, after)
    inputs = _OwnedInputs(draft, family, poe1, before, after, update, tooltips, fields)
    owned = _owned_fields(inputs)
    return _render_merge(inputs, base, owned)


@dataclass(frozen=True, slots=True)
class Match:
    projection: Draft
    page: Snapshot | None
    reason: str = ""
    candidates: tuple[str, ...] = ()


def _map_identity_fields(source: Draft, rule: Family) -> dict[str, str] | None:
    if not bool(source.internal_name):
        return None
    expected = {rule.identity: source.internal_name}
    if source.topic != "maps":
        return expected
    try:
        fields = comparison_fields(source.text)
    except KeyError, ValueError:
        return None
    return {key: fields[key] for key in ("metadata_id", "map_series")}


def _ambiguous_destination(source: Draft, existing: dict[int, Snapshot]) -> Match:
    rule = family_for(source.game, source.topic)
    if not bool(source.internal_name):
        return Match(
            source, None, "Ambiguous wiki destinations", tuple(p.title for p in existing.values())
        )
    expected = _map_identity_fields(source, rule)
    if expected is None:
        return Match(source, None, "Missing map identity or series")
    matches: list[Snapshot] = []
    for page in existing.values():
        try:
            fields = comparison_fields(page.text, rule.template)
        except ValueError:
            continue
        if expected.items() <= fields.items():
            matches.append(page)
    if len(matches) == 1:
        return Match(source, matches[0])
    return Match(
        source, None, "Ambiguous wiki destinations", tuple(p.title for p in existing.values())
    )


def _destination(source: Draft, pages: dict[str, Snapshot | None]) -> Match:
    """An alternate title can identify an existing page, never a second creation.

    Returns:
        The computed value."""
    primary = pages.get(source.title)
    if not bool(source.alternatives):
        return Match(source, primary)
    candidates = [pages.get(title) for title in source.titles]
    existing = {p.page_id: p for p in candidates if (bool(p) and not p.missing)}
    if not bool(existing):
        return Match(source, primary if all(candidates) else None)
    if len(existing) == 1:
        return Match(source, next(iter(existing.values())))
    return _ambiguous_destination(source, existing)


class ItemIndex:
    """Find renamed articles by game ID, including old pages without GemEffects.Id."""

    def __init__(self) -> None:
        self.exact: dict[tuple[str, str, str], list[Snapshot]] = defaultdict(list)

    def add(self, page: Snapshot) -> ItemKey | None:
        if page.namespace != 0 or page.model != "wikitext" or page.missing:
            return None
        if bool(re.search(r"\(\s*(?:to delete|delete this)\s*\)\s*$", page.title, re.IGNORECASE)):
            return None
        try:
            fields = comparison_fields(page.text)
            if fields.get("rarity_id", "normal") != "normal":
                return None
            key = ItemKey.from_fields(fields)
        except ValueError:
            return None
        self.exact[key.lookup].append(page)
        return key

    def _match_one(
        self,
        source: Draft,
        counts: Counter[tuple[str, str, str]],
        identities: Counter[tuple[str, str]],
        pages: dict[str, Snapshot | None],
        identified: dict[str, Draft | None],
    ) -> Match:
        if identities[source.identity] > 1:
            return Match(source, None, "Duplicate game identity in export")
        if bool(source.key):
            key = source.key
            named = self.exact.get(key.lookup, [])
            legacy = self.exact.get(key.legacy, []) if bool(key.variant) else []
            if len(named) + len(legacy) > 1 or (bool(legacy) and counts[key.legacy] > 1):
                return Match(
                    source,
                    None,
                    "Ambiguous wiki identity",
                    tuple(p.title for p in (*named, *legacy)),
                )
            if bool(bool(named) or legacy):
                page = (named or legacy)[0]
                identified[page.title] = None if page.title in identified else source
                return Match(source, page)
            if source.match_only:
                return Match(source, None, "Shared name. No article matches this metadata ID")
        return _destination(source, pages)

    def resolve(
        self,
        sources: list[Draft],
        pages: dict[str, Snapshot | None],
        *,
        inventory: list[Draft] | None = None,
    ) -> Iterator[Match]:
        # A filtered batch cannot turn a duplicate game ID into a unique one.
        all_sources = inventory if inventory is not None else sources
        counts = Counter(src.key.legacy for src in all_sources if bool(src.key))
        identities = Counter(src.identity for src in all_sources)
        identified: dict[str, Draft | None] = {}
        matches = [
            self._match_one(source, counts, identities, pages, identified) for source in sources
        ]
        # Account for aliases and title collisions before the first edit in a group.
        targets: Counter[str] = Counter(
            m.page.title if bool(m.page) else m.projection.title
            for m in matches
            if not bool(m.reason)
        )
        yield from self._yield_matches(matches, targets, identified)

    @staticmethod
    def _yield_matches(
        matches: list[Match],
        targets: Counter[str],
        identified: dict[str, Draft | None],
    ) -> Iterator[Match]:
        for match in matches:
            title = match.page.title if bool(match.page) else match.projection.title
            if bool(match.reason) or targets[title] <= 1:
                yield match
                continue
            # A single game-ID match can claim a contested title.
            owner = identified.get(title) if bool(match.page) else None
            if owner is match.projection:
                yield match
            else:
                reason = (
                    "Another client record matches this article by ID"
                    if owner is not None
                    else "Multiple client records target this title"
                )
                yield replace(match, reason=reason)
