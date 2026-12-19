"""Build PoE2Wiki item infoboxes from PoE 2 records."""

from __future__ import annotations

import re
from functools import cached_property
from typing import TYPE_CHECKING, ClassVar

from typing_extensions import override

from pypoe.game.constants import poe2 as constants
from pypoe.support.names import exact_names
from pypoe.wiki import item_fields
from pypoe.wiki.columns import Column, positive, present
from pypoe.wiki.game_id import game_id
from pypoe.wiki.images import flask_icon, resize_icon
from pypoe.wiki.images import shade_sigil as _shade_map_sigil
from pypoe.wiki.items import ItemBuilder, equipment, poe2_component
from pypoe.wiki.poe2 import parser
from pypoe.wiki.poe2.gems.infobox import GEM_ITEM_CLASSES, UNCUT_GEM_CLASSES, compact_gem
from pypoe.wiki.poe2.item_constants import (
    IGNORE_DROP_LEVEL_CLASSES,
    MISSING_ATTRIBUTE_REQUIREMENTS,
    RULES,
    WEAPON_CLASSES,
)
from pypoe.wiki.poe2.item_currency import ItemCurrencyMixin
from pypoe.wiki.poe2.item_essence import ItemEssenceMixin
from pypoe.wiki.poe2.item_rows import (
    CURRENCY_CLASSES,
    OPTIONAL_CURRENCY_SECTIONS,
    RowLike,
    base_item_id,
    context_names,
    excluded_base,
    exportable_items,
    format_speed,
    format_time,
    item_choices,
    item_implicit_mods,
    keyword_text,
    lookup,
    nonzero,
    record,
    records,
    required_record,
    row_values,
    rowid,
    text,
    visible_items,
)
from pypoe.wiki.poe2.item_skills import ItemSkillMixin
from pypoe.wiki.poe2.item_soulcore import ItemSoulcoreMixin

if TYPE_CHECKING:
    import os
    from collections.abc import Callable, Collection, Mapping, Sequence

    from PIL.Image import Image

    from pypoe.export.context import DataContext
    from pypoe.export.draft import ItemHelp
    from pypoe.export.options import BuilderOptions
    from pypoe.export.render import ExporterResult
    from pypoe.game.formats.dat import RelationalReader
    from pypoe.game.formats.it import ITFile
    from pypoe.wiki.item_rules import ItemRule
    from pypoe.wiki.items import Component
    from pypoe.wiki.selection import Row

__all__ = [
    "CURRENCY_CLASSES",
    "OPTIONAL_CURRENCY_SECTIONS",
    "ItemsParser",
    "RowLike",
    "context_names",
    "exportable_items",
    "item_choices",
    "item_implicit_mods",
    "visible_items",
]

_QUEST_TWIN_COUNT = 2


class ItemsParser(ItemSkillMixin, ItemEssenceMixin, ItemSoulcoreMixin):
    _IGNORE_DROP_LEVEL_CLASSES: ClassVar[tuple[str, ...]] = IGNORE_DROP_LEVEL_CLASSES

    _strict_items: ClassVar[bool] = False

    _description: Callable[[str], str] = staticmethod(parser.process_keywords)
    _keywords: Callable[[str], str] = staticmethod(parser.process_keywords)

    _rules: ClassVar[Mapping[str, ItemRule]] = RULES
    _item_help: ItemHelp

    def __init__(
        self,
        base_path: str | os.PathLike[str],
        parsed_args: BuilderOptions | None = None,
        *,
        context: DataContext | None = None,
    ) -> None:
        super().__init__(base_path, parsed_args, context=context)
        self._draft_names: Mapping[str, str] = {
            game_id(row): label for label, row in self._choices.items()
        }

    @override
    def _in_skip_list(self, item: object) -> bool:
        return excluded_base(item)

    def _type_inherent_skill(
        self: ItemBuilder,
        fields: dict[str, object],
        item: Row,
        linked: Row | None = None,
    ) -> bool:
        del linked
        if not isinstance(self, ItemsParser):
            raise TypeError("Expected ItemsParser")
        skills = self._inherent_base_skills(item)
        class_id = game_id(lookup(item, "ItemClass"))
        if self._character_skills:
            self._add_character_skills(item, skills)
        elif class_id == "Spear" and "SpearThrowPlayer" not in skills:
            skills["SpearThrowPlayer"] = None
        self._write_inherent_skills(fields, skills, class_id)
        return True

    def _type_level(
        self: ItemBuilder,
        fields: dict[str, object],
        item: Row,
        linked: Row | None = None,
    ) -> bool:
        del self, linked
        fields["required_level"] = lookup(item, "DropLevel")
        return True

    _type_attribute_optional: Component = poe2_component(
        "AttributeRequirements", *item_fields.ATTRIBUTES, missing="ignore"
    )
    _type_attribute_strict: Component = poe2_component(
        "AttributeRequirements", *item_fields.ATTRIBUTES, missing="warn"
    )

    def _type_attribute(
        self: ItemBuilder,
        fields: dict[str, object],
        item: Row,
        linked: Row | None = None,
    ) -> bool:
        del linked
        if not isinstance(self, ItemsParser):
            raise TypeError("Expected ItemsParser")
        parser_owner = self
        cls = type(parser_owner)
        if base_item_id(item) in MISSING_ATTRIBUTE_REQUIREMENTS:
            return bool(cls._type_attribute_optional(parser_owner, fields, item))
        return bool(cls._type_attribute_strict(parser_owner, fields, item))

    _type_spirit: Component = poe2_component(
        "ItemSpirit", Column("SpiritGranted", "spirit", when=present), missing="warn"
    )

    _type_quest_item: Component = poe2_component(
        "QuestItems",
        Column("HelpText", "help_text", keyword_text, when=bool),
        Column(
            "Description",
            "description",
            keyword_text,
            when=bool,
        ),
    )

    _cls_map: ClassVar[Mapping[str, Sequence[Component]]] = {
        **equipment(
            poe2_component,
            armour_class="Focus",
            extra_shields=("Buckler", "TowerShield", "Targe", "CrestShield"),
            buff_key="BuffDefinition",
            defence=(
                *item_fields.defences(split_bounds=False),
                Column(
                    "IncreasedMovementSpeed",
                    "movement_speed",
                    format_speed,
                    when=nonzero,
                ),
            ),
            damage=(
                *item_fields.WEAPON,
                Column("ReloadTime", "reload_time", format_time, when=positive),
            ),
            level=_type_level,
            attributes=_type_attribute,
            buffs=ItemCurrencyMixin.flask_buffs,
            inherent_skill=_type_inherent_skill,
            weapons=WEAPON_CLASSES,
        ),
        **dict.fromkeys(
            ("Amulet", "Ring", "Belt", "Quiver", "Wand", "Staff", "TrapTool"),
            (_type_inherent_skill, _type_level),
        ),
        "Sceptre": (_type_inherent_skill, _type_level, _type_spirit),
        "Active Skill Gem": (ItemSkillMixin.base_gem_component,),
        "Meta Skill Gem": (ItemSkillMixin.base_gem_component,),
        "Support Skill Gem": (_type_level, ItemSkillMixin.base_gem_component),
        **dict.fromkeys(UNCUT_GEM_CLASSES, (ItemSkillMixin.uncutgem_component,)),
        **dict.fromkeys(CURRENCY_CLASSES, (ItemCurrencyMixin.currency_component,)),
        "StackableCurrency": (
            ItemCurrencyMixin.currency_component,
            ItemCurrencyMixin.tiered_currency,
            ItemEssenceMixin.essence_component,
            ItemCurrencyMixin.liquid_emotion,
            ItemCurrencyMixin.abyss_bones,
        ),
        "SoulCore": (ItemSoulcoreMixin.soulcore_component,),
        "Map": (ItemEssenceMixin.map_component,),
        "QuestItem": (_type_quest_item,),
    }

    def _quest_variant(self, item: Row) -> bool:
        kind = game_id(lookup(item, "ItemClass"))
        if kind == "QuestItem":
            return True
        if kind != "StackableCurrency":
            return False
        inherited = lookup(item, "InheritsFrom")
        if not isinstance(inherited, str):
            return False
        try:
            base = self._definition(inherited, inherited=True)
            definition = self._definition(game_id(item), inherited=False)
        except (KeyError, TypeError, AttributeError, ValueError):
            return False
        if definition is None:
            definition = base
        elif base is not None:
            definition.merge(base)
        return definition is not None and "Quest" in definition

    def _quest_pair(self, reader: RelationalReader, name: str) -> bool:
        # Breachstone and Raven's Reflection establish the wiki convention for
        # quest versions of currency. Require a real quest and a single twin.
        pair = self._items_named(reader, name)
        if len(pair) != _QUEST_TWIN_COUNT:
            return False
        quests = [item for item in pair if self._quest_variant(item)]
        if len(quests) != 1:
            return False
        quest = quests[0]
        other = pair[1] if pair[0] is quest else pair[0]
        if game_id(lookup(other, "ItemClass")) not in {
            "Breachstone",
            "PinnacleKeyStackable",
            "MapFragment",
            "StackableCurrency",
        }:
            return False
        art, twin = record(quest, "ItemVisualIdentity"), record(other, "ItemVisualIdentity")
        if not art or not twin or game_id(art) != game_id(twin):
            return False
        try:
            links = self._index_for("QuestItems.dat64", "BaseItemType").get(rowid(quest))
        except (FileNotFoundError, KeyError):
            return False
        link_rows = row_values(links)
        return len(link_rows) == 1 and bool(lookup(link_rows[0], "TriggeredQuestFlag"))

    @override
    def _disambiguate(
        self, kind: str, fields: dict[str, object], item: Row, reader: RelationalReader
    ) -> str | None:
        del fields
        name = text(item, "Name")
        if kind in {"MapFragment", "DivinationCard", "MiscMapItem"}:
            return name
        if kind == "QuestItem":
            path = game_id(item).removeprefix("Metadata/Items/QuestItems/Gallows/")
            if part := re.fullmatch(r"Act4/MapFragment([1-4])", path):
                return f"{name} ({part[1]} of 4)"
        if self._quest_pair(reader, name):
            return name + (" (quest item)" if self._quest_variant(item) else "")
        return None

    @override
    def _flavour_text(self, text: str) -> str:
        return parser.parse_and_handle_description_tags(rr=self.rr, text=text)

    @override
    def _process_base_item_type(self, item: Row, fields: dict[str, object]) -> ITFile | None:
        definition = super()._process_base_item_type(item, fields)
        if fields.get("class_id") == "AtlasCurrency":
            fields["class_id"] = "MapFragment"
        if (
            fields.get("class_id") == "StackableCurrency"
            and definition is not None
            and "Quest" in definition
        ):
            fields["class_id"] = "QuestItem"
        # Ordinary belts receive their default charm-slot implicit outside
        # BaseItemTypes, so it is absent from Implicit_Mods. Special belts
        # carry BeltImplicitCharmSlots1 explicitly; do not duplicate it.
        implicit_mods = records(item, self.schema.implicits)
        if fields["class_id"] == "Belt" and not any(
            game_id(mod).startswith("BeltImplicitCharmSlots") for mod in implicit_mods
        ):
            for key in [key for key in fields if re.fullmatch(r"implicit\d+", key)]:
                del fields[key]
            fields["implicit1"] = "BeltImplicitCharmSlots2"
            for index, mod in enumerate(implicit_mods, 2):
                fields[f"implicit{index}"] = game_id(mod)
        return definition

    @cached_property
    def _choices(self) -> dict[str, Row]:
        return item_choices(self.rr, self.lang)

    @override
    def by_name(self, parsed_args: BuilderOptions) -> ExporterResult:
        choices = self._choices
        names = exact_names(
            parsed_args.name,
            set(choices),
            "Find base items with pypoe item find TEXT. For gems use pypoe gem export NAME.",
        )
        return self.export(parsed_args, [choices[name] for name in names])

    _gem_classes: ClassVar[Collection[str]] = GEM_ITEM_CLASSES
    _compact_gem: Callable[[dict[str, object]], dict[str, object]] | None = staticmethod(
        compact_gem
    )

    @override
    def _visible(self, items: Sequence[Row], options: BuilderOptions) -> Sequence[Row]:
        if options.item_scope == "gems":
            return list(visible_items(items, gems=True))
        return list(visible_items(items))

    @override
    def _components(self, kind: str, definition: ITFile | None) -> Sequence[Component]:
        components: Sequence[Component] = self._cls_map.get(kind, ())
        cls = type(self)
        if kind == "Omen":
            components = tuple(
                cls.omen_currency if fn is cls.currency_component else fn for fn in components
            )
        alternative = OPTIONAL_CURRENCY_SECTIONS.get(kind)
        if (
            alternative
            and definition is not None
            and alternative in definition
            and "Stack" not in definition
            and not self.page_issues
        ):
            components = tuple(
                cls.optional_currency if fn is cls.currency_component else fn for fn in components
            )
        if getattr(self.specification, "poe2_patch", None) and kind in {
            "Sceptre",
            "Wand",
            "Staff",
        }:
            components = (*components, cls._type_attribute)
        return components

    @override
    def _get_icon_process(
        self, fields: dict[str, object], base_item_type: Row, /
    ) -> Callable[[Image], Image] | None:
        del fields
        visual = required_record(base_item_type, self.schema.visual)
        comp = lookup(visual, "Composition")

        def process(img: Image) -> Image:
            if comp == constants.ItemVisualCompositions.FLASK:
                img = flask_icon(img, 105, 212)
            return resize_icon(img, 420)

        return process

    _shade_sigil: Callable[..., Image] = _shade_map_sigil
