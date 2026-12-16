"""The contract between the client builders and the pages PoE2Wiki maintains."""

import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.gems.infobox import GEM_ITEM_CLASSES
from PyPoE.wiki.poe2.numeric import validate_item, validate_range
from PyPoE.wiki.poe2.publishing.article_review import (
    item_identity,
    merge_gem,
    require_editable_article,
)
from PyPoE.wiki.poe2.publishing.update_api import Snapshot


@dataclass(frozen=True, slots=True)
class Family:
    template: str
    namespace: int
    # Fields whose absence is meaningful. Never delete an arbitrary old argument.
    optional: str = ""
    series: str = ""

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
            keys.difference_update(before.keys() & {"description", "help_text", "flavour_text"})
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
    "gems": Family("Item", 0),
    "items": Family("Item", 0, series=r"implicit[1-9]\d*"),
    "mods": Family(
        "Mod",
        10004,
        """mod_groups mod_type domain_name required_level max_level
        granted_buff_id granted_buff_value granted_skill tags""",
        _STATS + r"|spawn_weight[1-9]\d*_(?:tag|value)",
    ),
    "passives": Family(
        "Passive skill",
        10002,
        """is_keystone is_notable is_multiple_choice is_multiple_choice_option is_jewel_socket
        is_ascendancy_starting_node is_atlas_starting_node is_icon_only is_attribute is_free
        is_atlas_passive skill_points weapon_points_granted buff_id granted_skill ascendancy_class
        atlas_sub_tree connections stat_text""",
        _STATS + r"|tree[1-9]\d*_(?:connections|id)",
    ),
    "areas": Family(
        "Area",
        10012,
        """connection_ids modifier_ids boss_monster_ids has_waypoint is_map_area is_unique_map_area
        is_town_area is_hideout_area parent_area_id level_restriction_max""",
    ),
    "ascendancies": Family("Ascendancy class", 0),
    "uniques": Family("Item", 0),
    "modules": Family("", 828),
}


@dataclass(frozen=True, slots=True)
class ItemKey:
    metadata: str
    skill: str = ""
    variant: str = ""

    @classmethod
    def from_fields(cls, fields: dict[str, str]) -> "ItemKey":
        return cls(
            item_identity(fields), fields.get("skill_id", ""), fields.get("gem_effect_id", "")
        )

    @property
    def legacy(self) -> tuple[str, str]:
        return self.metadata, self.skill

    @property
    def lookup(self) -> "ItemKey":
        # A patch can replace a variant's skill. Find the existing article so
        # merge_gem can flag that change before anyone proposes a second page.
        return ItemKey(self.metadata, variant=self.variant) if self.variant else self


@dataclass(frozen=True, slots=True)
class Projection:
    topic: str
    title: str
    text: str
    key: ItemKey | None = None
    internal_name: str | None = None
    hold: str = ""
    match_only: bool = False
    cleared: frozenset[str] = frozenset()
    local_only: str = ""

    @property
    def identity(self) -> tuple[str, str]:
        """Stable across display-name changes and DAT row reordering."""
        if self.key:
            return self.topic, self.key.metadata + (
                "#" + self.key.variant if self.key.variant else ""
            )
        return self.topic, self.internal_name or self.title

    def merge(self, base: Snapshot) -> str:
        """Update only a positively identified template in its real namespace."""
        family = FAMILIES[self.topic]
        if self.hold or self.local_only:
            raise ValueError(self.hold or self.local_only)
        if base.namespace != family.namespace or base.model != "wikitext" or not family.template:
            raise ValueError("Unexpected target namespace or content model")
        if self.topic == "uniques":
            raise ValueError("Reference snapshot has no verified client build")
        require_editable_article(base.text)
        source = ArticleTemplate.read(self.text, family.template)
        after = source.fields
        if str(source.template) != self.text.strip():
            raise ValueError("Generated page is not a single infobox")
        if family.template == "Item":
            key = ItemKey.from_fields(after)
            if (
                (self.key and self.key != key)
                or not after.get("class_id")
                or (after["class_id"] in GEM_ITEM_CLASSES) != (self.topic == "gems")
                or after.get("rarity_id", "normal") != "normal"
            ):
                raise ValueError("Generated Item identity, class or rarity mismatch")
        elif self.topic == "ascendancies":
            if not after.get("name") or (
                self.internal_name and after["name"] not in (self.title, self.internal_name)
            ):
                raise ValueError("Generated ascendancy identity mismatch")
        elif not after.get("id") or (self.internal_name and after["id"] != self.internal_name):
            raise ValueError(f"Generated {family.template} game ID mismatch")
        if self.topic == "passives":
            validate_range(after, "random_stats")
        if self.topic == "gems" and not base.missing:
            return merge_gem(base.text, self.text)
        if base.missing:
            if self.topic == "items":
                validate_item({}, after, self.cleared)
            if self.match_only:
                raise ValueError("A local draft name cannot be used to create an article")
            return self.text.strip()
        target = ArticleTemplate.read(base.text, family.template)
        before = target.fields
        if self.topic == "items":
            if (
                ItemKey.from_fields(before) != key
                or before.get("class_id") != after.get("class_id")
                or before.get("rarity_id", "normal") != "normal"
            ):
                raise ValueError("Item identity, class or rarity mismatch")
            validate_item(before, after, self.cleared)
        elif self.topic == "ascendancies":
            if (
                not before.get("name")
                or before["name"] not in (self.internal_name, after["name"])
                or (before.get("id") and before["id"] != self.internal_name)
            ):
                raise ValueError("Ascendancy identity mismatch")
        elif before.get("id") != after["id"]:
            raise ValueError(f"{family.template} game ID mismatch")
        if self.topic == "passives":
            validate_range(before, "random_stats")
            if "random_stats_min" in before and "random_stats_min" not in after:
                raise ValueError("No replacement for the existing random_stats range")
        if self.topic == "areas":
            for key in ("area_level", "tags", "loading_screen"):
                if before.get(key) and not after.get(key):
                    raise ValueError(f"No client evidence for {key}. Review the existing value.")
        if (
            self.topic in {"mods", "passives"}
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
        if self.topic == "items":
            owned.update(self.cleared)
            # Repair the intro-only export without replacing an editor's
            # outcomes, comments, intentional blank or different introduction.
            intro, separator, outcomes = after.get("description", "").partition("<br><br>")
            if (
                "mushrune" in after.get("tags", "").split(", ")
                and intro
                and separator
                and outcomes
                and before.get("description") == intro
            ):
                owned.add("description")
        return target.merge(source, owned)


@dataclass(frozen=True, slots=True)
class Match:
    projection: Projection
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
        sources: list[Projection],
        pages: dict[str, Snapshot | None],
        *,
        inventory: list[Projection] | None = None,
    ) -> Iterator[Match]:
        # A filtered batch cannot turn a duplicate game ID into a unique one.
        all_sources = inventory if inventory is not None else sources
        counts = Counter(src.key.legacy for src in all_sources if src.key)
        identities = Counter(src.identity for src in all_sources)
        matches = []
        identified: dict[str, list[Projection]] = defaultdict(list)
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
        targets = Counter(m.page.title for m in matches if m.page)
        for match in matches:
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
