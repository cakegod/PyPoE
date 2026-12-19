"""Build PoE Wiki item infoboxes from PoE 1 records."""

from __future__ import annotations

import re
import warnings
from collections.abc import Callable, Collection, Mapping, Sequence
from functools import cached_property
from typing import TYPE_CHECKING, ClassVar, Protocol, TypeGuard, cast, runtime_checkable

from PIL import Image
from typing_extensions import override

from pypoe.game.constants import poe1 as constants
from pypoe.game.formats.dat import DatRecord, IndexResult, RelationalReader
from pypoe.game.simulation.poe1_formulas import GemTypes, gem_stat_requirement
from pypoe.support.diagnostics import Msg, console
from pypoe.support.names import id_words
from pypoe.wiki import item_fields
from pypoe.wiki.columns import Column, joined_ids, name_of, positive, text_of
from pypoe.wiki.game_id import game_id
from pypoe.wiki.images import SHADE_LUT, decode_dds, flask_icon, resize_icon, shade_gem
from pypoe.wiki.item_rules import ItemRule
from pypoe.wiki.items import (
    Component,
    ComponentResult,
    Fields,
    ItemBuilder,
    equipment,
    poe1_component,
)
from pypoe.wiki.poe1 import GEM_CLASSES, parser
from pypoe.wiki.poe1 import parser as parser_module
from pypoe.wiki.poe1.item_constants import EXCLUSIONS, RULES

if TYPE_CHECKING:
    from PIL.Image import Image as PILImage

    from pypoe.export.options import BuilderOptions
    from pypoe.game.formats.it import ITFile
    from pypoe.game.formats.translations import StatInput
    from pypoe.wiki.selection import ItemExclusions, Row


class Record(Protocol):
    def __getitem__(self, key: str, /) -> object: ...


def _is_object_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    return isinstance(value, Mapping)


def _record(value: object) -> Record:
    if isinstance(value, DatRecord):
        return value
    if isinstance(value, IndexResult):
        return value.only()
    if _is_object_mapping(value):
        return {str(key): item for key, item in value.items()}
    raise TypeError(f"Expected a DAT record, got {type(value).__name__}")


def _is_record_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple, IndexResult))


def _records(value: object) -> list[Record]:
    if not _is_record_sequence(value):
        raise TypeError(f"Expected DAT records, got {type(value).__name__}")
    return [_record(item) for item in value]


def _text(value: object) -> str:
    if isinstance(value, str):
        return value
    raise TypeError(f"Expected text, got {type(value).__name__}")


def _number(value: object) -> int | float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    raise TypeError(f"Expected a number, got {type(value).__name__}")


def _numbers(value: object) -> list[StatInput]:
    if not _is_record_sequence(value):
        raise TypeError(f"Expected numbers, got {type(value).__name__}")
    return [int(_number(item)) for item in value]


GEM_OVERLAYS: dict[int, str] = {
    int(constants.GemStyles.TRARTHAN): "Art/2DItems/Gems/Overlays/Sparklebackground.dds",
    int(
        constants.GemStyles.EXCEPTIONAL
    ): "Art/2DItems/Gems/Overlays/ExceptionalSupportGemOverlay.dds",
}


def card_art_path(source: str) -> str:
    return source.replace("Art/", "Art/Textures/Interface/2D/DivinationCards/") + ".dds"


def card_art(image: PILImage) -> PILImage:
    return image.crop((0, 0, 390, 280))


def inventory_icon(image: PILImage, *, flask: bool) -> PILImage:
    return flask_icon(image, 78, 156) if flask else resize_icon(image, 312)


def gem_icon(
    image: PILImage,
    composition: int,
    attribute: str,
    style: int,
    overlay: Callable[[str], PILImage],
) -> PILImage:
    """Apply the same gem layers to local PNGs and missing-file proposals.

    Returns:
        The composed gem icon image.
    """
    icon = image.crop((0, 0, 78, 78))
    if composition == constants.ItemVisualCompositions.GEM:
        base = image.crop((156, 0, 234, 78))
        if style in {constants.GemStyles.TRANSFIGURED_X, constants.GemStyles.TRANSFIGURED_Y}:
            base = shade_gem(base, SHADE_LUT[attribute, style])
        icon = Image.alpha_composite(base, icon)
    if path := GEM_OVERLAYS.get(style):
        icon = Image.alpha_composite(overlay(path).crop((0, 0, 78, 78)), icon)
    return icon


# Wiki display order: per-item exceptions, then their category fallback.
_ESSENCE_CATEGORIES = (
    (None, ("OneHandWeapon", "TwoHandWeapon")),
    ("MeleeWeapon", ()),
    ("RangedWeapon", ("Wand", "Bow")),
    ("Weapon", ("TwoHandMeleeWeapon",)),
    ("Armour", ("Gloves", "Boots", "BodyArmour", "Helmet", "Shield")),
    ("Quiver", ()),
    ("Jewellery", ("Amulet", "Ring", "Belt")),
)


@runtime_checkable
class GemAttribute(Protocol):
    """An attribute constant exposing its short code (``str``/``dex``/``int``)."""

    abbr_lower: str


@runtime_checkable
class _Named(Protocol):
    @property
    def name(self) -> object: ...


@runtime_checkable
class _LowerName(Protocol):
    @property
    def name_lower(self) -> str: ...


def _is_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple))


def _field(path: str) -> Callable[[object], object]:
    def read(value: object) -> object:
        current: object = value
        for part in path.split("."):
            current = parser.row_field(current, part)
        return current

    return read


def _help_text(value: object) -> object:
    text = parser.row_field(value, "Text")
    return "<br>".join(text.splitlines()) if isinstance(text, str) else value


def _currency_text(value: str) -> str:
    return parser.process_keywords("<br>".join(value.splitlines()))


def _first_value(value: object) -> object:
    if _is_sequence(value) and value:
        return value[0]
    return value


def _name_lower(value: object) -> object:
    if isinstance(value, _Named) and isinstance(value.name, str):
        return value.name.lower()
    return value


def _join_game_ids(value: object) -> object:
    if _is_sequence(value):
        return ",".join(game_id(item) for item in value)
    return value


def _format_number(value: object) -> object:
    number = _number(value)
    return f"{number:n}"


def _format_millis(value: object) -> object:
    number = _number(value)
    return f"{number / 1000:n}"


def _heist_npc_names(value: object) -> object:
    if _is_sequence(value):
        return ", ".join(parser.row_text(item, "Name") for item in value)
    return value


def _string_lines(value: object) -> object:
    return "<br>".join(str(value).splitlines())


def _effect_names(value: object) -> object:
    names: list[str] = []
    if _is_sequence(value):
        for item in value:
            if isinstance(item, _LowerName):
                names.append(item.name_lower)
            elif isinstance(item, str):
                names.append(item)
    return "-".join(names)


def _nonzero(value: object) -> bool:
    return value != 0


def _nested_extra(
    component: Component,
) -> Callable[[ItemBuilder, Fields, Row, object], object]:
    def apply(parser: ItemBuilder, fields: Fields, item: Row, matches: object) -> object:
        linked = matches if isinstance(matches, (DatRecord, IndexResult)) else None
        return component(parser, fields, item, linked)

    return apply


def _heist_objective_value(builder: ItemBuilder, objective: object) -> object | None:
    value: object | None = None
    for row in builder.rr["HeistObjectiveValueDescriptions.dat64"]:
        value = parser.row_field(row, "Description")
        if parser.row_number(row, "ValueMultiLessThan") > parser.row_number(
            objective, "ValueMulti"
        ):
            break
    return value


def _disambiguate_quest(
    fields: Fields, item: Row, path: str, reader: RelationalReader
) -> str | None:
    name = parser.row_text(item, "Name")
    if book := re.fullmatch(r"(?:SkillBooks|Act[0-9]+)/Book-(.+)", path):
        quest = book[1]
        # Choice quests have multiple books. Keep just the first one.
        if re.search(r"v[1-9]$", quest):
            return None
        quest = quest.removesuffix("v0")
        try:
            quest_rows = parser.index_rows(reader["Quest.dat64"].index["Id"], quest)
        except KeyError:
            quest_rows = []
        if quest_rows:
            return f"{name} ({parser.row_text(quest_rows[0], 'Name')})"
        console(f"Quest {quest} not found", msg=Msg.warning)
    if descent := re.match(r"SkillBooks/Descent2_([0-9]+)", path):
        return f"{name} (Descent {descent[1]})"
    if bandit := re.match(r"SkillBooks/BanditRespec(.+)", path):
        return f"{name} ({bandit[1]})"
    if firefly := re.fullmatch(r"Act7/Firefly([1-7])", path):
        icon = f"{name} ({firefly[1]} of 7)"
        fields["inventory_icon"] = icon
        return icon
    return None


def _essence_category_text(strings: object, key: str) -> str:
    rows = parser.index_rows(strings, f"EssenceCategory{key}")
    return parser.row_text(rows[0], "Text") if rows else ""


def _essence_restriction_lines(essence: object, strings: object) -> list[str]:
    restriction = parser.row_field(essence, "ItemLevelRestriction")
    if restriction == 0:
        return []
    rows = parser.index_rows(strings, "EssenceModLevelRestriction")
    restriction_text = parser.row_text(rows[0], "Text") if rows else ""
    return [restriction_text.replace("{0}", str(restriction)) + "<br>"]


def _append_essence_line(
    stats_text: Callable[[object], str], out: list[str], text: str, mod: object
) -> None:
    if mod is not None:
        out.append(f"{text}: {stats_text(mod)}")


def _essence_category_lines(
    stats_text: Callable[[object], str], essence: object, strings: object
) -> list[str]:
    out: list[str] = []
    item_mod = parser.row_field(essence, "Display_Items_ModsKey")
    for category, category_rows in _ESSENCE_CATEGORIES:
        category_mod = (
            parser.row_field(essence, f"Display_{category}_ModsKey")
            if category is not None
            else None
        )
        start = len(out)
        for key in category_rows:
            mod = parser.row_field(essence, f"Display_{key}_ModsKey")
            if mod is None or _matches_any(mod, category_mod, item_mod):
                continue
            _append_essence_line(stats_text, out, _essence_category_text(strings, key), mod)
        if category is not None and category_mod is not None and category_mod != item_mod:
            text = _essence_category_text(strings, category)
            if start != len(out):
                text = _essence_category_text(strings, "Other").replace("{0}", text)
            _append_essence_line(stats_text, out, text, category_mod)
    if item_mod:
        # Client strings have no category label for base item fallbacks.
        _append_essence_line(
            stats_text,
            out,
            _essence_category_text(strings, "Other").replace("{0}", "Items"),
            item_mod,
        )
    return out


def _matches_any(value: object, *others: object) -> bool:
    return any(value == other for other in others)


def _part_labels(keys: Sequence[str], separator: str) -> dict[str, str]:
    """Use client ordinals, never the order of the rows. Reject gaps and duplicate keys.

    Returns:
        The complete ordinal-to-label mapping for the item series.

    Raises:
        ValueError: If the series has gaps or duplicate keys.
    """
    prefix = keys[0].rpartition(separator)[0] + separator
    total = len(keys)
    labels = {f"{prefix}{i}": f"{i} of {total}" for i in range(1, total + 1)}
    if labels.keys() != set(keys):
        raise ValueError(f"Incomplete or ambiguous item series: {prefix}")
    return labels


def _tattoo_impl(parser: ItemBuilder, fields: Fields, item: Row, linked: Row | None = None) -> bool:
    del linked
    data = next(
        iter(
            parser_module.index_rows(
                parser.index_for("PassiveSkillTattoos.dat64", "BaseItemTypesKey"),
                item,
            )
        ),
        None,
    )
    if not data:
        return True
    try:
        _fill_tattoo_fields(parser, fields, data)
    except KeyError as exc:
        raise ValueError(
            f"Incomplete tattoo data for {game_id(item)}: missing {exc.args[0]!r}"
        ) from exc
    return True


def _fill_tattoo_fields(parser: ItemBuilder, fields: Fields, data: object) -> None:
    tattoo_set = _record(parser_module.row_field(data, "Set"))
    override = _record(parser_module.row_field(data, "Override"))
    target = (
        f"{tattoo_set['Qualifier']} {tattoo_set['Name']}"
        if tattoo_set["Qualifier"]
        else tattoo_set["Name"]
    )
    fields["tattoo_target"] = target
    fields["tattoo_tribe"] = parser_module.row_field(data, "Tribe")
    limit = override["Limit"]
    if limit:
        fields["tattoo_limit"] = _record(limit)["Description"]
    if override["RequiresAdjacent"]:
        fields["tattoo_min_adjacent"] = override["RequiresAdjacent"]
    if override["MaxAdjacent"]:
        fields["tattoo_max_adjacent"] = override["MaxAdjacent"]
    stats = [game_id(s) for s in _records(override["Stats"])]
    translation = parser.tc["stat_descriptions.csd"].get_translation(
        stats,
        _numbers(override["StatValues"]),
        lang=parser.lang,
    )
    lines = [" ".join(line.splitlines()) for line in translation.lines]
    if override["Effect"]:
        skill = _record(override["Effect"])["GrantedEffect"]
        fields["tattoo_skill_id"] = game_id(skill)
    stat_text = "<br>".join(
        parser_module.make_inter_wiki_links(parser_module.process_keywords(line)) for line in lines
    )
    fields["description"] = stat_text


def _type_level_impl(
    parser: ItemBuilder, fields: Fields, item: Row, linked: Row | None = None
) -> bool:
    del parser, linked
    fields["required_level"] = parser_module.row_field(item, "DropLevel")
    return True


def _apply_flask_buffs_impl(
    parser: ItemBuilder, fields: Fields, item: Row, linked: Row | None = None
) -> ComponentResult:
    del item
    buff_values = parser_module.row_values(linked, "BuffStatValues")
    for i, value in enumerate(buff_values, start=1):
        fields[f"buff_value{i}"] = value

    definitions_key = parser_module.row_field(linked, "BuffDefinitionsKey")
    if definitions_key:
        definitions = _record(definitions_key)
        binary_stats = _records(definitions["Binary_StatsKeys"])
        stats = [game_id(s) for s in _records(definitions["StatsKeys"])] + [
            game_id(s) for s in binary_stats
        ]
        values: list[StatInput] = [_number(value) for value in buff_values]
        values.extend(1 for _ in binary_stats)
        tr = parser.tc["stat_descriptions.csd"].get_translation(
            stats,
            values,
            lang=parser.lang,
        )
        fields["buff_stat_text"] = "<br>".join(
            parser_module.make_inter_wiki_links(parser_module.process_keywords(line))
            for line in tr.lines
        )
    return True


def _type_graft_impl(
    parser: ItemBuilder, fields: Fields, item: Row, linked: Row | None = None
) -> bool:
    del linked
    grafts = parser_module.index_rows(
        parser.index_for("BrequelGraftTypes.dat64", "BaseItemType"),
        parser_module.row_id(item),
    )
    graft = parser_module.as_row(grafts[0]) if grafts else None
    if graft is not None:
        skill_gem = parser_module.as_row(parser_module.row_field(graft, "SkillGem"))
        if skill_gem is not None:
            for gem_effect in parser_module.row_records(skill_gem, "GemEffects"):
                fields["graft_skill_id"] = game_id(
                    parser_module.row_field(gem_effect, "GrantedEffect")
                )
                break
    return True


def _set_gem_identity_fields(
    infobox: Fields,
    skill_gem: DatRecord,
    gem_effect: DatRecord | Mapping[str, object],
) -> Record:
    ge_name = gem_effect["Name"]
    for kind in ("Awakened", "Regular"):
        if variant_value := skill_gem[kind + "Variant"]:
            variant = _record(variant_value)
            infobox[kind.lower() + "_variant_id"] = game_id(variant["BaseItemTypesKey"])
    if ge_name:
        # A gem effect with a given name indicates that this gem is a variant
        # derived from the base gem. These include transfigured skill gems.
        infobox["name"] = ge_name
        infobox["base_item_id"] = infobox.pop("metadata_id")
    infobox["gem_tags"] = parser.strip_keywords(
        ", ".join(_text(gt["Tag"]) for gt in _records(gem_effect["GemTags"]) if gt["Tag"])
    )
    primary_ge = _record(gem_effect["GrantedEffect"])
    infobox["skill_id"] = game_id(primary_ge)
    for source, target in (
        ("GrantedEffectHardmode", "ruthless_skill_id"),
        ("GrantedEffect2", "secondary_skill_id"),
        ("GrantedEffect2Hardmode", "ruthless_secondary_skill_id"),
    ):
        if skill := gem_effect[source]:
            infobox[target] = game_id(skill)
    return primary_ge


class ItemsParser(ItemBuilder, parser.BaseParser):
    _IGNORE_DROP_LEVEL_CLASSES: ClassVar[tuple[str, ...]] = ("InstanceLocalItem",)

    _keywords: Callable[[str], str] = staticmethod(parser.process_keywords)
    _rules: ClassVar[Mapping[str, ItemRule]] = RULES
    _exclusions: ItemExclusions = EXCLUSIONS

    _PLACEHOLDER_IMAGES: ClassVar[Collection[str]] = frozenset(
        {"Art/2DItems/Hideout/HideoutPlaceholder.dds"}
    )
    PLACEHOLDER_IMAGES: Collection[str] = _PLACEHOLDER_IMAGES

    tattoo_component: ClassVar[Component] = _tattoo_impl

    @override
    def _gem_effect(
        self,
        infobox: Fields,
        base_item_type: Row,
        skill_gem: DatRecord,
        gem_effect: DatRecord | Mapping[str, object],
    ) -> bool:
        primary_ge = _set_gem_identity_fields(infobox, skill_gem, gem_effect)
        requirements = self._gem_level_requirements(infobox, primary_ge)
        cap, name = self._gem_experience_fields(infobox, base_item_type, skill_gem, gem_effect)
        if not self._gem_weight_fields(infobox, skill_gem, requirements, cap=cap, name=name):
            return False
        self._gem_active_skill_icon(primary_ge, base_item_type)
        if self.parsed_args.store_images:
            infobox["primary_attribute"] = primary_ge["Attribute"]
            infobox["gem_style"] = gem_effect["ItemColor"]
        return True

    def _gem_level_requirements(self, infobox: Fields, primary_ge: object) -> list[int | float]:
        levels = parser.index_rows(
            self._index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect"), primary_ge
        )
        requirements = [_number(parser.row_field(row, "PlayerLevelReq")) for row in levels]
        infobox["required_level"] = int(requirements[0])
        for level, required in enumerate(requirements, 1):
            if required % 1:
                console(
                    f"{game_id(primary_ge)} level requirement for level {level} is {required}",
                    msg=Msg.warning,
                )
            infobox[f"level{level}_level_requirement"] = int(required)
        return requirements

    def _gem_experience_fields(
        self,
        infobox: Fields,
        base_item_type: Row,
        skill_gem: DatRecord,
        gem_effect: DatRecord | Mapping[str, object],
    ) -> tuple[int, str]:
        experience = self._index_for("ItemExperiencePerLevel.dat64", "ItemExperienceType")
        experience_type = skill_gem["ItemExperienceType"]
        if not isinstance(experience_type, (int, str)) or isinstance(experience_type, bool):
            raise TypeError(f"Invalid experience type {experience_type!r}")
        rows = _records(experience.get(experience_type, ()))
        ge_name = gem_effect["Name"]
        name = _text(ge_name) if ge_name else parser.row_text(base_item_type, "Name")
        if not rows:
            console(
                f'No experience progression found for "{name}" - assuming max level 1',
                msg=Msg.warning,
            )
        for level, row in enumerate(rows, 1):
            infobox[f"level{level}_experience"] = row["Experience"]
        # Corruption can raise the gem one level past the experience cap.
        cap = int(_number(rows[-1]["ItemCurrentLevel"])) if rows else 1
        return cap, name

    @staticmethod
    def _gem_weight_fields(
        infobox: Fields,
        skill_gem: DatRecord,
        requirements: list[int | float],
        *,
        cap: int,
        name: str,
    ) -> bool:
        if len(requirements) <= cap:
            console(
                f'Missing level requirements for skill gem "{name}" - Item will be skipped',
                msg=Msg.warning,
            )
            return False
        gtype = GemTypes.active if infobox["class_id"] == "Active Skill Gem" else GemTypes.support
        weights = item_fields.gem_weights(skill_gem)
        for level, required in enumerate(requirements[: cap + 1], 1):
            for attr, weight in weights.items():
                if not weight:
                    continue
                try:
                    value = gem_stat_requirement(int(required), gtype, weight)
                except ValueError as exc:
                    warnings.warn(str(exc), stacklevel=2)
                else:
                    infobox[f"level{level}_{attr}_requirement"] = value
        return True

    def _gem_active_skill_icon(self, primary_ge: object, base_item_type: Row) -> None:
        active_value = _record(primary_ge)["ActiveSkill"]
        if not active_value:
            return

        def fallback() -> str:
            return parser.row_text(base_item_type, "Name")

        skill_name, icon_name = self._export_skill_icon(
            _record(active_value), self.parsed_args, fallback=fallback
        )
        del skill_name, icon_name

    _type_level: ClassVar[Component] = _type_level_impl

    _type_attribute: Component = poe1_component(
        "ComponentAttributeRequirements", *item_fields.ATTRIBUTES, source="Id"
    )

    _apply_flask_buffs: ClassVar[Component] = _apply_flask_buffs_impl

    _type_quest_item: Component = poe1_component(
        "QuestItems",
        Column("HelpText", "help_text", _help_text, when=bool),
        Column("Description", "description", text_of, when=bool),
        key="Item",
        missing="ignore",
    )

    def _currency_extra(
        self: ItemBuilder, infobox: Fields, base_item_type: Row, _currency: object
    ) -> bool:
        description = infobox.get("description")
        if description:
            if not isinstance(description, str):
                raise TypeError(f"Expected description text, got {type(description).__name__}")
            processed = parser.process_keywords(
                "<br>".join(self._format_description_tags(description).splitlines())
            )
            # Incubators have a numerical placeholder
            if game_id(parser.row_field(base_item_type, "ItemClassesKey")) == "IncubatorStackable":
                processed = processed.replace("{0}", "#")
            infobox["description"] = processed
        return True

    _type_currency: Component = poe1_component(
        "CurrencyItems",
        *item_fields.currency(_currency_text),
        extra=_currency_extra,
        missing="warn",
    )

    def _map_fragment_extra(
        self: ItemBuilder, infobox: Fields, _base_item_type: Row, map_fragment: object
    ) -> None:
        del self
        mods = parser.row_records(map_fragment, "ModsKeys")
        if mods:
            i = 1
            while infobox.get(f"map_fragment_bonus{i}") is not None:
                i += 1
            for mod in mods:
                infobox[f"map_fragment_bonus{i}"] = game_id(mod)
                i += 1

    _type_map_fragment: Component = poe1_component(
        "MapFragmentMods",
        Column("MapFragmentLimit", "map_fragment_limit"),
        extra=_map_fragment_extra,
        missing="ignore",
    )

    def _essence_extra(
        self: ItemBuilder, infobox: Fields, _base_item_type: Row, essence: object
    ) -> bool:
        infobox["is_essence"] = True
        strings = self.rr["ClientStrings.dat64"].index["Id"]
        out = _essence_restriction_lines(essence, strings)

        def stats_text(mod: object) -> str:
            return "<br>".join(self._get_stats(mod=cast("Row | Mapping[str, object]", mod)))

        out.extend(_essence_category_lines(stats_text, essence, strings))
        extra = "<br>".join(out)
        description = infobox.get("description")
        if description:
            infobox["description"] = f"{description}<br>{extra}" if extra else description
        elif extra:
            infobox["description"] = extra
        return True

    _type_essence: Component = poe1_component(
        "Essences",
        Column("DropLevel", "drop_level", _first_value, when=bool),
        Column("ItemLevelRestriction", "essence_level_restriction", when=positive),
        Column("Level", "essence_level", when=positive),
        Column("EssenceTypeKey", "essence_type", _field("EssenceType")),
        Column("EssenceTypeKey", "essence_category", _field("WordsKey.Text")),
        Column("Monster_ModsKeys", "essence_monster_modifier_ids", joined_ids, when=bool),
        extra=_essence_extra,
        missing="ignore",
    )

    _type_blight_item: Component = poe1_component(
        "BlightCraftingItems", Column("Tier", "blight_item_tier"), missing="ignore"
    )

    _type_labyrinth_trinket: Component = poe1_component(
        "LabyrinthTrinkets",
        Column("Buff_BuffDefinitionsKey", "description", _field("Description")),
    )

    _type_harvest_seed: Component = poe1_component(
        "HarvestObjects",
        Column("ObjectType", "seed_type_id", _name_lower),
        extra=_nested_extra(
            poe1_component(
                "HarvestSeedTypes",
                Column("Text", "seed_effect"),
                Column("Tier", "seed_tier"),
                Column("GrowthCycles", "seed_growth_cycles"),
                Column("RequiredNearbySeed_Tier", "seed_required_nearby_seed_tier", when=positive),
                Column(
                    "RequiredNearbySeed_Amount", "seed_required_nearby_seed_amount", when=positive
                ),
                *(
                    Column(
                        f"{kind}LifeforceConsumedPercentage",
                        f"seed_consumed_{kind.lower()}_lifeforce_percentage",
                        when=positive,
                    )
                    for kind in ("Wild", "Vivid", "Primal")
                ),
                Column(
                    "HarvestCraftOptionsKeys",
                    "seed_granted_craft_option_ids",
                    _join_game_ids,
                    when=bool,
                ),
                key="HarvestObjectsKey",
            )
        ),
    )
    _type_harvest_plant_booster: Component = poe1_component(
        "HarvestObjects",
        extra=_nested_extra(
            poe1_component(
                "HarvestPlantBoosters",
                Column("Radius", "plant_booster_radius"),
                Column("Lifeforce", "plant_booster_lifeforce", when=positive),
                Column(
                    "AdditionalCraftingOptionsChance",
                    "plant_booster_additional_crafting_options",
                    when=positive,
                ),
                Column("RareExtraChances", "plant_booster_extra_chances", when=positive),
                key="HarvestObjectsKey",
            )
        ),
    )

    def _determine_heist_objective_value(self, objective: object) -> object | None:
        return _heist_objective_value(self, objective)

    def _heist_objective_extra(
        self: ItemBuilder, infobox: Fields, _base_item_type: Row, objective: object
    ) -> bool:
        value = _heist_objective_value(self, objective)
        if value:
            infobox["heist_target_value"] = value
        return True

    _type_heist_objective: Component = poe1_component(
        "HeistObjectives",
        Column("Client", "heist_client", when=bool),
        Column("ValueMulti", "heist_target_value_multi", _format_number, when=positive),
        key="BaseItemType",
        extra=_heist_objective_extra,
        missing="ignore",
    )

    def _heist_quest_contract_extra(
        self: ItemBuilder, infobox: Fields, _base_item_type: Row, quest_contract: object
    ) -> bool:
        objective = parser.as_row(parser.row_field(quest_contract, "HeistObjectivesKey"))
        if objective is None:
            return True
        if client := parser.row_field(objective, "Client"):
            infobox["heist_client"] = client
        target = parser.as_row(parser.row_field(objective, "BaseItemType"))
        if target is not None:
            infobox["heist_target"] = parser.row_text(target, "Name")
        value = _heist_objective_value(self, objective)
        if value:
            infobox["heist_target_value"] = value
        flavour = parser.as_row(parser.row_field(target, "FlavourTextKey"))
        if flavour is not None:
            infobox["flavour_text"] = "<br>".join(
                self._format_description_tags(parser.row_text(flavour, "Text")).splitlines()
            )
        return True

    _heist_quest_contract: Component = poe1_component(
        "HeistQuestContracts",
        Column("HeistJobsKey", "heist_required_job_id", game_id, when=bool),
        Column("JobLevel", "heist_required_job_level", when=positive),
        Column(
            "HeistNPCsKey",
            "heist_required_member",
            _heist_npc_names,
            when=bool,
        ),
        key="HeistContractsKey",
        extra=_heist_quest_contract_extra,
        missing="ignore",
    )

    _type_heist_contract: Component = poe1_component(
        "HeistContracts",
        Column("HeistAreasKey", "heist_area_id", game_id),
        extra=_nested_extra(_heist_quest_contract),
        missing="ignore",
    )

    _type_heist_equipment: Component = poe1_component(
        "HeistEquipment",
        Column("RequiredJob_HeistJobsKey", "heist_required_job_id", game_id, when=bool),
        Column("RequiredLevel", "heist_required_job_level", when=positive),
    )

    _type_corpse: Component = poe1_component(
        "ItemisedCorpse",
        Column("MonsterVariety", "monster_id", game_id, when=bool),
        Column(
            "MonsterAbilities",
            "monster_abilities",
            _string_lines,
            when=bool,
        ),
        Column("MonsterCategory", "monster_category", name_of, when=bool),
        key="BaseItem",
    )

    _type_tincture: Component = poe1_component(
        "Tinctures",
        Column("DebuffInterval", "tincture_mana_burn", _format_millis, when=bool),
        Column("Cooldown", "tincture_cooldown", _format_millis, when=bool),
        key="BaseItem",
    )

    _type_sentinel: Component = poe1_component(
        "DroneBaseTypes",
        Column("Charges", "sentinel_charge", when=bool),
        Column("Duration", "sentinel_duration", when=bool),
        Column("EnemyLimit", "sentinel_empowers", when=bool),
        Column("Empowerment", "sentinel_empowerment", when=bool),
        key="BaseType",
    )

    _type_graft: ClassVar[Component] = _type_graft_impl

    def _divination_card_extra(
        self: ItemBuilder, infobox: Fields, base_item_type: Row, divcard: object
    ) -> bool:
        del infobox
        parsed_args = self.parsed_args
        art_file = parser.row_text(divcard, "ArtFile")
        if parsed_args.store_images and art_file:
            path = card_art_path(art_file)
            try:
                self._write_dds(
                    data=self.file_system.get_file(path),
                    out_path=self._img_path
                    / (parser.row_text(base_item_type, "Name") + " card art.dds"),
                    parsed_args=parsed_args,
                    process=card_art,
                )
            except FileNotFoundError:
                console(f"Divination card art file '{path}' could not be found", msg=Msg.warning)
        return True

    _type_divination_card: Component = poe1_component(
        "DivinationCardArt",
        Column(
            "Effects",
            "card_effects",
            _effect_names,
            when=bool,
        ),
        extra=_divination_card_extra,
        missing="warn",
    )

    _cls_map: ClassVar[Mapping[str, Sequence[Component]]] = {
        **equipment(
            poe1_component,
            armour_class="Armour",
            extra_flasks=("HybridFlask",),
            buff_key="BuffDefinitionsKey",
            defence=(
                *item_fields.defences(split_bounds=True),
                Column("IncreasedMovementSpeed", "movement_speed", when=_nonzero),
                Column("WardMin", "ward_min", when=_nonzero),
                Column("WardMax", "ward_max", when=_nonzero),
            ),
            level=_type_level,
            attributes=_type_attribute,
            buffs=_apply_flask_buffs,
            weapons=(
                *item_fields.COMMON_WEAPONS,
                "Rune Dagger",
                "Wand",
                "Thrusting One Hand Sword",
                "Sceptre",
                "Staff",
            ),
        ),
        **dict.fromkeys(GEM_CLASSES, (cast("Component", ItemBuilder.type_gem),)),
        **dict.fromkeys(
            (
                "Currency",
                "DelveStackableSocketableCurrency",
                "IncubatorStackable",
                "Breachstone",
                "InstanceLocalItem",
                "Gold",
                "BrequelFruit",
            ),
            (_type_currency,),
        ),
        "StackableCurrency": (_type_currency, _type_essence, _type_blight_item, tattoo_component),
        "DivinationCard": (_type_currency, _type_divination_card),
        "HarvestSeed": (_type_currency, _type_harvest_seed),
        "HarvestPlantBooster": (_type_currency, _type_harvest_plant_booster),
        "LabyrinthTrinket": (_type_labyrinth_trinket,),
        "MapFragment": (_type_currency, _type_map_fragment),
        "QuestItem": (_type_quest_item, _type_heist_contract),
        "HeistContract": (_type_heist_contract,),
        **dict.fromkeys(
            (
                "HeistEquipmentWeapon",
                "HeistEquipmentTool",
                "HeistEquipmentUtility",
                "HeistEquipmentReward",
            ),
            (_type_heist_equipment,),
        ),
        "HeistObjective": (_type_heist_objective,),
        "ItemisedCorpse": (_type_corpse,),
        "Tincture": (_type_level, _type_tincture),
        "SentinelDrone": (_type_sentinel,),
        "BrequelGraft": (_type_graft,),
    }

    @cached_property
    def _soul_titles(self) -> dict[str, ItemRule]:
        titles: dict[str, ItemRule] = {}
        for panel, souls in self._index_for("PantheonSouls.dat64", "PanelLayout").items():
            god = id_words(game_id(panel))
            keys = [
                game_id(parser.row_field(row, "CapturedVessel")) for row in parser.value_rows(souls)
            ]
            for key, label in _part_labels(keys, "Upgrade").items():
                progress = f" {label}" if parser.row_field(panel, "IsMajorGod") else ""
                titles[key] = ItemRule(page=f"Captured Soul ({god} upgrade{progress})")
        return titles

    @override
    def _item_rule(self, item: Row, language: str) -> ItemRule:
        if language == "English":
            kind = game_id(parser.row_field(item, "ItemClassesKey"))
            if kind == "PantheonSoul":
                return self._soul_titles[game_id(item)]
            if kind == "UniqueFragment":
                pieces = self._items_named(self.english_reader, parser.row_text(item, "Name"))
                labels = _part_labels([game_id(row) for row in pieces], "_")
                return ItemRule(labels[game_id(item)])
        return super()._item_rule(item, language)

    @override
    def _disambiguate(
        self, kind: str, fields: Fields, item: Row, reader: RelationalReader
    ) -> str | None:
        name = parser.row_text(item, "Name")
        if kind in {
            "MapFragment",
            "DivinationCard",
            "LabyrinthMapItem",
            "MiscMapItem",
            "DelveStackableSocketableCurrency",
            "AtlasRegionUpgradeItem",
            "IncubatorStackable",
            "Breachstone",
        }:
            return name
        if (
            kind == "Tincture"
            and parser.row_id(item) in reader["Tinctures.dat64"].index["BaseItem"]
        ):
            return name
        if kind != "QuestItem":
            return None
        path = game_id(item).removeprefix("Metadata/Items/QuestItems/")
        return _disambiguate_quest(fields, item, path, reader)

    @override
    def _flavour_text(self, text: str) -> str:
        return "<br>".join(self._format_description_tags(text).splitlines())

    @override
    def _process_base_item_type(self, item: Row, fields: Fields) -> ITFile | None:
        definition = super()._process_base_item_type(item, fields)
        for i, mod in enumerate(parser.row_records(item, "TalismanEnchants"), 1):
            fields[f"enchantment{i}"] = game_id(mod)
        return definition

    _gem_classes: ClassVar[Collection[str]] = GEM_CLASSES

    @override
    def _in_skip_list(self, item: object) -> bool:
        kind = game_id(parser.row_field(item, "ItemClassesKey"))
        if self._exclusions.matches(game_id(item), kind):
            return True
        if kind == "MapFragment":
            # Scarabs were retired in 3.30. Untagged bestiary lures share their folder.
            return any(
                game_id(tag) == "scarab" for tag in parser.row_values(item, "TagsKeys") if tag
            )
        if kind == "StackableCurrency":
            # Sanctum invocations modify old relics. The action is independent of the keystone.
            rows = parser.index_rows(
                self._index_for("CurrencyItems.dat64", "BaseItemTypesKey"), parser.row_id(item)
            )
            return bool(rows and parser.row_field(rows[0], "Action") == "corrupt_relic")
        return False

    @override
    def _visible(self, items: Sequence[Row], options: BuilderOptions) -> list[Row]:
        visible: list[Row] = []
        for item in items:
            if self._in_skip_list(item):
                continue
            if options.item_scope is not None:
                gem = game_id(parser.row_field(item, self.schema.item_class)) in GEM_CLASSES
                if gem != (options.item_scope == "gems"):
                    continue
            visible.append(item)
        return visible

    @override
    def _get_icon_process(
        self, infobox: Fields, base_item_type: Row
    ) -> Callable[[PILImage], PILImage] | None:
        visual = parser.as_row(parser.row_field(base_item_type, self.schema.visual))
        if visual is None:
            raise TypeError("Expected an item visual identity")
        comp = parser.row_field(visual, "Composition")
        if not isinstance(comp, int) or isinstance(comp, bool):
            raise TypeError(f"Invalid visual composition {comp!r}")
        flask = comp == constants.ItemVisualCompositions.FLASK
        if flask or game_id(parser.row_field(base_item_type, "ItemClassesKey")) not in GEM_CLASSES:

            def resize(image: PILImage) -> PILImage:
                return inventory_icon(image, flask=flask)

            return resize
        attr = infobox.pop("primary_attribute", None)
        style = infobox.pop("gem_style", None)
        if not isinstance(attr, GemAttribute) or not isinstance(style, int):
            return None

        def overlay(path: str) -> PILImage:
            return decode_dds(self.file_system.dds(path)).convert("RGBA")

        def colorize(image: PILImage) -> PILImage:
            return gem_icon(image, comp, attr.abbr_lower, style, overlay)

        return colorize
