"""The contract between the client builders and the pages PoE2Wiki maintains."""

import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from PyPoE.export.draft import Draft, ItemKey
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.gems.infobox import GEM_ITEM_CLASSES
from PyPoE.wiki.poe2.numeric import validate_item, validate_range
from PyPoE.wiki.poe2.publishing.article_review import (
    merge_gem,
    require_editable_article,
)
from PyPoE.wiki.release.tooltips import TOOLTIPS, TooltipReview


@dataclass(frozen=True, slots=True)
class Family:
    template: str
    namespace: int
    # Fields whose absence is meaningful. Never delete an arbitrary old argument.
    optional: str = ""
    series: str = ""
    cargo: str = ""

    def owned(self, before: dict[str, str], after: dict[str, str]) -> set[str]:
        keys = set(after).union(self.optional.split())
        if self.series:
            keys.update(key for key in before if re.fullmatch(self.series, key))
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
                if not re.fullmatch(r"inherent_skill\d+_(?:min|max)_level", key)
                or key not in before
            }
        if "tags" in after and set(after["tags"].split(", ")) == set(
            before.get("tags", "").split(", ")
        ):
            keys.discard("tags")
        return keys


_ITEM_EDITOR_FIELDS = frozenset(
    """name name_list metadata_id base_item_id class_id rarity_id inventory_icon skill_icon
    skill_card_cover drop_enabled drop_rarities_ids drop_text quality frame_type""".split()
)
_STATS = r"stat[1-9]\d*_(?:id|min|max|value)"
FAMILIES = {
    "gems": Family("Item", 0, cargo="items.metadata_id"),
    "items": Family("Item", 0, series=r"implicit[1-9]\d*", cargo="items.metadata_id"),
    "mods": Family(
        "Mod",
        10004,
        """mod_groups mod_type domain_name required_level max_level
        granted_buff_id granted_buff_value granted_skill tags""",
        _STATS + r"|spawn_weight[1-9]\d*_(?:tag|value)",
        cargo="mods.id",
    ),
    "passives": Family(
        "Passive skill",
        10002,
        """is_keystone is_notable is_multiple_choice is_multiple_choice_option is_jewel_socket
        is_ascendancy_starting_node is_atlas_starting_node is_icon_only is_attribute is_free
        is_atlas_passive skill_points weapon_points_granted buff_id granted_skill ascendancy_class
        atlas_sub_tree connections stat_text""",
        _STATS + r"|tree[1-9]\d*_(?:connections|id)",
        cargo="passive_skills.id",
    ),
    "areas": Family(
        "Area",
        10012,
        """connection_ids modifier_ids boss_monster_ids has_waypoint is_map_area is_unique_map_area
        is_town_area is_hideout_area parent_area_id level_restriction_max""",
        cargo="areas.id",
    ),
    "ascendancies": Family("Ascendancy class", 0, cargo="ascendancy_classes.name"),
    "uniques": Family("Item", 0),
    "modules": Family("", 828),
}


def merge(
    draft: Draft,
    base: Snapshot,
    *,
    tooltips: TooltipReview | None = None,
    fields: tuple[str, ...] = (),
) -> str:
    """Update only a positively identified template in its real namespace."""
    if draft.game != 2:
        raise ValueError("Expected a PoE 2 draft")
    family = FAMILIES[draft.topic]
    if draft.hold or draft.local_only:
        raise ValueError(draft.hold or draft.local_only)
    if base.namespace != family.namespace or base.model != "wikitext" or not family.template:
        raise ValueError("Unexpected target namespace or content model")
    if draft.topic == "uniques":
        raise ValueError("Reference snapshot has no verified client build")
    require_editable_article(base.text)
    source = ArticleTemplate.read(draft.text, family.template)
    after = source.fields
    if str(source.template) != draft.text.strip():
        raise ValueError("Generated page is not a single infobox")
    if family.template == "Item":
        key = ItemKey.from_fields(after)
        if (
            (draft.key and draft.key != key)
            or not after.get("class_id")
            or (after["class_id"] in GEM_ITEM_CLASSES) != (draft.topic == "gems")
            or after.get("rarity_id", "normal") != "normal"
        ):
            raise ValueError("Generated Item identity, class or rarity mismatch")
    elif draft.topic == "ascendancies":
        if not after.get("name") or (
            draft.internal_name and after["name"] not in (draft.title, draft.internal_name)
        ):
            raise ValueError("Generated ascendancy identity mismatch")
    elif not after.get("id") or (draft.internal_name and after["id"] != draft.internal_name):
        raise ValueError(f"Generated {family.template} game ID mismatch")
    if draft.topic == "passives":
        validate_range(after, "random_stats")
    if fields:
        if base.missing or draft.topic not in {"items", "gems"}:
            raise ValueError("Field selection requires an existing Item article.")
        from PyPoE.wiki.poe2.publishing.article_review import review_article, selected_fields

        before = ArticleTemplate.read(base.text).fields
        selected = selected_fields(before, after, fields)
        return review_article(
            base.text, after, ItemKey.from_fields(after).metadata, selected, gem_only=False
        ).proposed
    if draft.topic == "gems" and not base.missing:
        return merge_gem(base.text, draft.text)
    if base.missing:
        if draft.topic == "items":
            validate_item({}, after, draft.cleared)
        if draft.match_only:
            raise ValueError("A local draft name cannot be used to create an article")
        return draft.text.strip()
    target = ArticleTemplate.read(base.text, family.template)
    before = target.fields
    if draft.topic == "items":
        if (
            ItemKey.from_fields(before) != key
            or before.get("class_id") != after.get("class_id")
            or before.get("rarity_id", "normal") != "normal"
        ):
            raise ValueError("Item identity, class or rarity mismatch")
        validate_item(before, after, draft.cleared)
    elif draft.topic == "ascendancies":
        if (
            not before.get("name")
            or before["name"] not in (draft.internal_name, after["name"])
            or (before.get("id") and before["id"] != draft.internal_name)
        ):
            raise ValueError("Ascendancy identity mismatch")
    elif before.get("id") != after["id"]:
        raise ValueError(f"{family.template} game ID mismatch")
    if draft.topic == "passives":
        validate_range(before, "random_stats")
        if "random_stats_min" in before and "random_stats_min" not in after:
            raise ValueError("No replacement for the existing random_stats range")
    if draft.topic == "areas":
        for key in ("area_level", "tags", "loading_screen"):
            if before.get(key) and not after.get(key):
                raise ValueError(f"No client evidence for {key}. Review the existing value.")
    if (
        draft.topic in {"mods", "passives"}
        and before.get("stat_text")
        and not after.get("stat_text")
    ):
        raise ValueError("No replacement for the existing stat description")
    if before.get("removal_version") or before.get("is_in_game", "").casefold() in {
        "false",
        "no",
        "0",
    }:
        raise ValueError("Article is marked as historical")
    owned = family.owned(before, after)
    if draft.topic == "items":
        owned.update(draft.cleared)
        owned.update((tooltips or TooltipReview()).updates(before, after))
    return target.merge(source, owned)


@dataclass(frozen=True, slots=True)
class Match:
    projection: Draft
    page: Snapshot | None
    reason: str = ""


class ItemIndex:
    """Find renamed articles by game ID, including old pages without GemEffects.Id."""

    def __init__(self) -> None:
        self.exact: dict[ItemKey, list[Snapshot]] = defaultdict(list)

    def add(self, page: Snapshot) -> ItemKey | None:
        if page.namespace != 0 or page.model != "wikitext" or page.missing:
            return None
        try:
            fields = ArticleTemplate.read(page.text).fields
            if fields.get("rarity_id", "normal") != "normal":
                return None
            key = ItemKey.from_fields(fields)
        except ValueError:
            return None
        self.exact[key.lookup].append(page)
        return key

    def resolve(
        self,
        sources: list[Draft],
        pages: dict[str, Snapshot | None],
        *,
        inventory: list[Draft] | None = None,
    ) -> Iterator[Match]:
        # A filtered batch cannot turn a duplicate game ID into a unique one.
        all_sources = inventory if inventory is not None else sources
        counts = Counter(src.key.legacy for src in all_sources if src.key)
        identities = Counter(src.identity for src in all_sources)
        matches = []
        identified: dict[str, list[Draft]] = defaultdict(list)
        for source in sources:
            if identities[source.identity] > 1:
                matches.append(Match(source, None, "Duplicate game identity in export"))
                continue
            page = pages.get(source.title)
            if source.key:
                key = source.key
                named = self.exact.get(key.lookup, [])
                legacy = self.exact.get(ItemKey(*key.legacy), []) if key.variant else []
                if len(named) + len(legacy) > 1 or (legacy and counts[key.legacy] > 1):
                    matches.append(Match(source, None, "Ambiguous wiki identity"))
                    continue
                if named or legacy:
                    page = (named or legacy)[0]
                    identified[page.title].append(source)
                elif source.match_only:
                    matches.append(
                        Match(source, None, "Shared name. No article matches this metadata ID")
                    )
                    continue
            matches.append(Match(source, page))
        # Account for aliases and title collisions before the first edit in a group.
        targets = Counter(
            m.page.title if m.page else m.projection.title for m in matches if not m.reason
        )
        for match in matches:
            if not match.page and not match.reason and targets[match.projection.title] > 1:
                yield Match(match.projection, None, "Multiple client records target this title")
                continue
            if not match.page or targets[match.page.title] == 1:
                yield match
                continue
            # A second skill with the same display name cannot displace an
            # existing, unambiguous ID match. Its own title still needs review.
            owners = identified[match.page.title]
            if len(owners) == 1 and owners[0] is match.projection:
                yield match
            else:
                reason = (
                    "Another client record matches this article by ID"
                    if len(owners) == 1
                    else "Multiple client records target this title"
                )
                yield Match(match.projection, match.page, reason)
