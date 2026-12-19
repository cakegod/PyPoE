"""Build PoE2Wiki item infoboxes from PoE 2 records."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Mapping
from contextlib import suppress
from enum import Enum
from functools import cached_property
from typing import TYPE_CHECKING, ClassVar, TypeAlias, TypeGuard, cast, overload

from typing_extensions import override

from PyPoE.export.draft import ItemHelp
from PyPoE.game.constants import poe2 as constants
from PyPoE.game.formats.dat import DatRecord, IndexMap, IndexResult, RelationalReader
from PyPoE.game.formats.translations import collect_partial_inputs
from PyPoE.support.names import checked_local_name, exact_names, id_words
from PyPoE.wiki import item_fields
from PyPoE.wiki.columns import Column, positive, present
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.images import flask_icon, resize_icon
from PyPoE.wiki.images import shade_sigil as _shade_map_sigil
from PyPoE.wiki.items import ItemBuilder, equipment, poe2_component
from PyPoE.wiki.parser_base import StatValues, mod_slots
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2 import parser as poe2_parser
from PyPoE.wiki.poe2.gems.infobox import (
    GEM_ITEM_CLASSES,
    UNCUT_GEM_CLASSES,
    compact_gem,
    gem_name,
)
from PyPoE.wiki.poe2.gems.source import gem_names
from PyPoE.wiki.poe2.item_constants import (
    DRAFT_SUFFIXES,
    EXCLUSIONS,
    IGNORE_DROP_LEVEL_CLASSES,
    INHERENT_SKILL_FIXED_LEVELS,
    INHERENT_SKILL_LEVEL_CLASSES,
    INHERENT_SKILL_MAX_LEVEL,
    MISSING_ATTRIBUTE_REQUIREMENTS,
    OPTIONAL_OMEN_CURRENCY,
    OPTIONAL_SOULCORE_CURRENCY,
    RULES,
    WEAPON_CLASSES,
)
from PyPoE.wiki.poe2.skills import SectionEvidence, SkillParserShared

if TYPE_CHECKING:
    import os
    from collections.abc import Callable, Collection, Iterable, Iterator, Sequence

    from PIL.Image import Image

    from PyPoE.export.context import DataContext
    from PyPoE.export.options import BuilderOptions
    from PyPoE.export.render import ExporterResult
    from PyPoE.game.formats.dat import IndexKey
    from PyPoE.game.formats.identity import GameId
    from PyPoE.game.formats.it import ITFile
    from PyPoE.wiki.item_rules import ItemRule
    from PyPoE.wiki.items import Component
    from PyPoE.wiki.selection import Row


RowLike: TypeAlias = DatRecord | Mapping[str, object]

_PAIR_SIZE = 2
_QUEST_TWIN_COUNT = 2
_JEWEL_RADIUS_NORMAL = 3


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _is_object_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _is_pair(value: object) -> TypeGuard[tuple[object, object]]:
    if not isinstance(value, tuple):
        return False
    return len(cast("tuple[object, ...]", value)) == _PAIR_SIZE


def _lookup(row: object, key: str) -> object:
    if isinstance(row, DatRecord):
        return row.get(key)
    if isinstance(row, IndexResult):
        if len(row) != 1:
            return None
        return _lookup(row.only(), key)
    if _is_mapping(row):
        return row.get(key)
    return None


def _rowlike(value: object) -> RowLike | None:
    if isinstance(value, DatRecord):
        return value
    if _is_mapping(value):
        return value
    return None


def _as_record(value: object) -> RowLike | None:
    row = _rowlike(value)
    if row is not None:
        return row
    if isinstance(value, IndexResult) and len(value) == 1:
        return value.only()
    if _is_object_list(value) and len(value) == 1:
        return _rowlike(value[0])
    return None


def _record(row: object, key: str) -> RowLike | None:
    return _as_record(_lookup(row, key))


def _required_record(row: object, key: str) -> RowLike:
    record = _record(row, key)
    if record is None:
        raise TypeError(f"Expected record in {key!r}, got {type(_lookup(row, key)).__name__}")
    return record


def _records(row: object, key: str) -> list[RowLike]:
    value = _lookup(row, key)
    single = _rowlike(value)
    if single is not None:
        return [single]
    if _is_object_list(value):
        return [found for item in value if (found := _rowlike(item)) is not None]
    return []


def _list(row: object, key: str) -> list[object]:
    value = _lookup(row, key)
    if _is_object_list(value):
        return [*value]
    return []


def _text(row: object, key: str, default: str = "") -> str:
    value = _lookup(row, key)
    return value if isinstance(value, str) else default


def _integer(row: object, key: str, default: int = 0) -> int:
    value = _lookup(row, key)
    return value if type(value) is int else default


def _number(row: object, key: str, default: float = 0) -> float:
    value = _lookup(row, key)
    if isinstance(value, (int, float)):
        return float(value)
    return default


def _keyword_text(value: object) -> str:
    return parser.process_keywords(_text(value, "Text"))


def _format_speed(value: object) -> str:
    return f"{value / 100:n}" if isinstance(value, (int, float)) else ""


def _format_time(value: object) -> str:
    return f"{value / 1000:n}" if isinstance(value, (int, float)) else ""


def _nonzero(value: object) -> bool:
    return value != 0


def _augment_limit(value: object) -> object:
    text = _text(value, "Text")
    limit = _lookup(value, "Limit")
    return parser.process_keywords(text.format(limit)) if text else limit


def _rowid(row: object) -> int:
    value = getattr(row, "rowid", None)
    return value if type(value) is int else -1


def _row_values(value: object) -> list[RowLike]:
    single = _rowlike(value)
    if single is not None:
        return [single]
    if _is_object_list(value):
        return [found for item in value if (found := _rowlike(item)) is not None]
    return []


def _index_get(index: Mapping[IndexKey, IndexResult], key: object) -> IndexResult | None:
    if isinstance(key, (DatRecord, bytes, str, int, float, bool, Enum, type(None))):
        return index.get(key)
    for candidate, value in index.items():
        if candidate is key or candidate == key:
            return value
    return None


def _gem_weights(gem: object) -> dict[str, int]:
    weights: dict[str, int] = {}
    for name in ("Strength", "Dexterity", "Intelligence"):
        weights[name.lower()] = _integer(gem, name + "RequirementPercent")
    return weights


def _stat_values_from(amounts: Iterable[object]) -> list[int | StatValues]:
    values: list[int | StatValues] = []
    for value in amounts:
        if type(value) is int:
            values.append(value)
        elif _is_pair(value):
            first: object = value[0]
            second: object = value[1]
            if (
                isinstance(first, int)
                and not isinstance(first, bool)
                and isinstance(second, int)
                and not isinstance(second, bool)
            ):
                values.append((first, second))
    return values


def _stat_values(row: object, key: str) -> list[int | StatValues]:
    return _stat_values_from(_list(row, key))


def _item_conditions(ids: list[str], values: list[int | StatValues]) -> None:
    # An individual augment or a complete essence mod is neither a gem nor
    # the weapon it can be applied to. Only its own damage override applies.
    for stat, flag in (
        ("local_physical_damage_+%", "local_weapon_no_physical_damage"),
        ("base_number_of_crossbow_bolts", "quality_display_base_number_of_crossbow_bolts_is_gem"),
    ):
        if stat in ids and flag not in ids:
            ids.append(flag)
            values.append(0)


def _soulcore_type_id(value: object) -> object:
    if isinstance(value, (DatRecord, IndexResult)) or _is_mapping(value):
        return game_id(value)
    return value


def _soulcore_type_name(value: object) -> object:
    if not isinstance(value, (DatRecord, IndexResult)) and not _is_mapping(value):
        return value
    name = _lookup(value, "Name")
    if isinstance(name, str):
        return parser.strip_keywords(name)
    raise TypeError(f"Expected a text Name, got {type(name).__name__}")


def _base_item_id(row: object) -> str:
    try:
        return game_id(row)
    except (KeyError, TypeError, AttributeError, ValueError):
        return ""


def _excluded_base(item: object) -> bool:
    key, kind = game_id(item), game_id(_lookup(item, "ItemClass"))
    if kind.endswith("_OLD") or EXCLUSIONS.matches(key, kind):
        return True
    if _lookup(item, "ModDomain") != constants.MOD_DOMAIN.ITEM:
        return False

    # Verisium equipment is crafted from a base. The last Grasping Mail is
    # a distinct base. Name prefixes and runeforged tags both miss variants.
    if "Verisium" in key:
        return key != "Metadata/Items/Armours/BodyArmours/FourBodyStrDexInt3Verisium9"
    tags = _list(item, "TagsKeys")
    return any(game_id(tag) == "demigods" for tag in tags if tag)


@overload
def visible_items(items: Iterable[Row], *, gems: bool = False) -> Iterator[Row]: ...


@overload
def visible_items(items: Iterable[object], *, gems: bool = False) -> Iterator[object]: ...


def visible_items(items: Iterable[object], *, gems: bool = False) -> Iterator[object]:
    """Gem drafts follow the client class and variant rows, independently of base items.

    Yields:
        The visible item rows from the source table.
    """
    for item in items:
        name = _text(item, "Name")
        if "[DNT" in name or "[UNUSED" in name:
            continue
        if gems:
            if game_id(_lookup(item, "ItemClass")) in GEM_ITEM_CLASSES:
                yield item
        elif not _excluded_base(item):
            yield item


def _quest_join_index(rr: RelationalReader | None) -> IndexMap | None:
    if rr is None:
        return None
    try:
        table = rr["QuestItems.dat64"]
        table.ensure_index("BaseItemType")
        return table.index["BaseItemType"]
    except (FileNotFoundError, KeyError, AttributeError, TypeError):
        return {}


def exportable_items(
    rr: RelationalReader | None, items: Iterable[Row], *, gems: bool = False
) -> Iterator[Row]:
    """Picker choices that can be rendered without inventing required data.

    The exporter and audit deliberately use :func:`_visible_items` so skipped
    rows cannot disappear from releases or completeness accounting.

    Yields:
        Items that have a usable name and pass the quest filter.
    """
    quests = None
    for item in visible_items(items, gems=gems):
        if not _text(item, "Name"):
            continue
        if not gems and game_id(_lookup(item, "ItemClass")) == "QuestItem":
            if quests is None:
                quests = _quest_join_index(rr)
            if quests is not None and item.rowid not in quests:
                continue
        yield item


def item_implicit_mods(rr: RelationalReader) -> list[DatRecord]:
    """Return unique modifier rows referenced by exportable, non-gem base items.

    Returns:
        The referenced modifier records ordered by row id.

    Raises:
        TypeError: If an implicit modifier is not a DAT record.
    """
    rows: dict[int, DatRecord] = {}
    for item in visible_items(rr["BaseItemTypes.dat64"]):
        if not _text(item, "Name"):
            continue
        for mod in _list(item, "Implicit_Mods"):
            if not isinstance(mod, DatRecord):
                raise TypeError(f"{game_id(item)}: unresolved implicit modifier")
            rows[mod.rowid] = mod
    return [rows[key] for key in sorted(rows)]


def context_names(kind: str, data: DataContext) -> set[str]:
    """List the same labels for a CLI search or a live browser context.

    Returns:
        The available labels for the requested context kind.

    Raises:
        ValueError: If the input is invalid.
    """
    if kind == "gems":
        return gem_names(data.rr)

    choices = item_choices(data.rr, data.language)
    # A generated suffix such as "(drop level 8)" can disguise an otherwise blank name.
    for row in choices.values():
        name = _text(row, "Name")
        if checked_local_name(name) != name:
            raise ValueError("Local item name changed while validating choices")
    return set(choices)


def _choice_label(
    item: Row,
    name: str,
    *,
    kinds: Mapping[GameId, int],
    levels: Counter[int],
    language: str,
) -> str | None:
    key, kind = game_id(item), game_id(_lookup(item, "ItemClass"))
    level = _lookup(item, "DropLevel")
    if type(level) is not int:
        return None
    suffix = DRAFT_SUFFIXES.get(key)
    if language == "English" and key in RULES:
        suffix = RULES[key].suffix
    if suffix is not None:
        return name + (suffix or " (Normal)")
    if kind == "QuestItem" and kinds[kind] == 1:
        return f"{name} (Quest Item)"
    if levels[level] == 1:
        return f"{name} (drop level {level})"
    return f"{name} ({id_words(kind if kinds[kind] == 1 else key)})"


def item_choices(rr: RelationalReader, language: str) -> dict[str, Row]:
    """Map each editor-facing choice to one base item, independent of wiki page names.

    Returns:
        Mapping from display labels to the selected base item rows.
    """
    groups: defaultdict[str, list[Row]] = defaultdict(list)
    for item in exportable_items(rr, rr["BaseItemTypes.dat64"]):
        name = _text(item, "Name")
        if name:
            groups[name].append(item)

    choices: dict[str, Row] = {}
    for name, items in groups.items():
        if len(items) == 1:
            choices[name] = items[0]
            continue
        kinds = Counter(game_id(_lookup(item, "ItemClass")) for item in items)
        levels = Counter(
            level for item in items if type(level := _lookup(item, "DropLevel")) is int
        )
        for item in items:
            label = _choice_label(item, name, kinds=kinds, levels=levels, language=language)
            if label is None:
                continue
            if label in choices or label in groups:
                label = f"{name} ({game_id(item)})"
            choices[label] = item
    return choices


CURRENCY_CLASSES = (
    "Currency",
    "Omen",
    "IncubatorStackable",
    "BrequelFruit",
    "DivinationCard",
    "MapFragment",
    "AtlasCurrency",
    "Expedition2Logbooks",
    "PinnacleKeyStackable",
    "Breachstone",
    "InstanceLocalItem",
)

OPTIONAL_CURRENCY_SECTIONS = {
    "InstanceLocalItem": "Quest",
    "BrequelFruit": "BrequelFruit",
    "Currency": "Usable",
}


def _client_label(strings: IndexMap, key: str) -> str:
    entry = _as_record(strings.get(key))
    text = _text(entry, "Text") if entry is not None else ""
    if not text:
        raise ValueError(f"empty client string {key}")
    return text


class ItemsParser(ItemBuilder, SkillParserShared):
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
        return _excluded_base(item)

    @staticmethod
    def _base_drop_level(row: object) -> int | None:
        level = _lookup(row, "DropLevel")
        return level if type(level) is int and level > 0 else None

    def _support_row_level(self, row: RowLike) -> int | None:
        item_class = _lookup(row, "ItemClass")
        if item_class is None:
            return None
        try:
            if game_id(item_class) != "UncutSupportGemStackable":
                return None
        except (KeyError, TypeError):
            return None
        base = _lookup(row, "BaseItemTypes")
        if type(base) is int:
            try:
                base = self.rr["BaseItemTypes.dat64"][base]
            except (FileNotFoundError, KeyError, IndexError):
                return None
        return self._base_drop_level(base)

    def _support_item_level(self, tier: object) -> int | None:
        """Read a support gem's unlock item level from the uncut-gem tier ladder.

        Returns:
            The computed value.
        """
        if not isinstance(tier, (int, float, str, bytes, bytearray)):
            return None
        try:
            tier = int(tier)
        except (TypeError, ValueError):
            return None
        if tier <= 1:
            return None
        try:
            rows = self._index_for("UncutGemTiers.dat64", "Tier").get(tier, ())
        except (FileNotFoundError, KeyError):
            return None
        for row in _row_values(rows):
            if level := self._support_row_level(row):
                return level
        return None

    @override
    def _gem_effect(
        self, infobox: dict[str, object], base_item_type: Row, skill_gem: Row, gem_type: RowLike
    ) -> bool:
        name = _text(gem_type, "Name")
        infobox["name"] = gem_name(name or _text(base_item_type, "Name"))
        if name:
            infobox["base_item_id"] = infobox.pop("metadata_id")

        weights = _gem_weights(skill_gem)
        total = sum(weights.values())
        scale = 100 / total if total else 1
        for attr, weight in weights.items():
            if (percent := math.floor(weight * scale)) > 0:
                infobox[attr + "_percent"] = percent

        infobox["gem_tags"] = parser.strip_keywords(
            ", ".join(
                _text(gt, "Name") for gt in _records(gem_type, "GemTags") if _text(gt, "Name")
            )
        )

        infobox["gem_tier"] = _lookup(skill_gem, "CraftingLevel")
        infobox["gem_effect_id"] = game_id(gem_type)

        ge = _required_record(gem_type, "GrantedEffect")

        infobox["skill_id"] = game_id(ge)
        additional = _list(gem_type, "AdditionalGrantedEffects")
        if additional:
            infobox["additional_skill_ids"] = ", ".join(game_id(a) for a in additional)

        if _lookup(ge, "IsSupport"):
            self._support_details(infobox, skill_gem, gem_type)

        primary: dict[str, object] = {}
        evidence = SectionEvidence()
        with collect_partial_inputs() as missing:
            self.skill(
                gra_eff=ge,
                infobox=primary,
                parsed_args=self._parsed_args,
                msg_name=_text(base_item_type, "Name"),
                skill_gem=skill_gem if isinstance(skill_gem, DatRecord) else None,
                gem_effect=gem_type,
                evidence=evidence,
            )
        evidence.partial_inputs = missing
        sources = getattr(self._parsed_args, "section_sources", None)
        if sources is not None:
            sources[game_id(gem_type)] = evidence

        infobox.update(primary)

        return True

    def _support_details(
        self, infobox: dict[str, object], skill_gem: Row, gem_type: RowLike
    ) -> None:
        item_level = self._support_item_level(_lookup(skill_gem, "CraftingLevel"))
        if item_level is not None:
            infobox["support_item_level"] = item_level
        support = self._index_for("SupportGems.dat64", "SkillGem").get(_rowid(skill_gem))
        support_gem = _as_record(support)
        if support_gem is not None:
            infobox["support_gem_category"] = ", ".join(
                _text(family, "Text") for family in _records(support_gem, "Family")
            )
            flavour = _record(support_gem, "FlavourText")
            if flavour is not None:
                infobox["flavour_text"] = parser.parse_and_handle_description_tags(
                    rr=self.rr,
                    text=_text(flavour, "Text"),
                )
            # Untiered supports can have an explicit unlock level, like lineage gems.
            if _lookup(support_gem, "IsLineage") or (
                not _lookup(skill_gem, "CraftingLevel") and _integer(skill_gem, "MinLevelReq") > 1
            ):
                infobox["required_level"] = _integer(skill_gem, "MinLevelReq")
            else:
                with suppress(KeyError):
                    del infobox["required_level"]
                with suppress(KeyError):
                    del infobox["drop_level"]
        if support_text := _text(gem_type, "SupportText"):
            infobox["gem_description"] = parser.process_keywords(support_text)

    def _inherent_base_skills(self, item: Row) -> dict[str, RowLike | None]:
        by_item = self.index_for("ItemInherentSkills.dat64", "BaseItemType")
        skills: dict[str, RowLike | None] = {}
        for item_row in _row_values(by_item.get(_rowid(item))):
            for skill in _records(item_row, "SkillsGranted"):
                effects = _records(skill, "GemEffects")
                if not effects:
                    continue
                effect = _record(effects[0], "GrantedEffect")
                if effect is not None:
                    skills[game_id(effect)] = effect
        return skills

    def _add_character_skills(self, item: Row, skills: dict[str, RowLike | None]) -> None:
        for mod in _records(item, "Implicit_Mods"):
            for row in _row_values(_index_get(self._character_skills, mod)):
                # Conditional off-hand grants don't apply to every item.
                if _lookup(row, "Flag0"):
                    continue
                skill_gem = _record(row, "SkillGem")
                if skill_gem is None:
                    continue
                effects = _records(skill_gem, "GemEffects")
                if not effects:
                    continue
                effect = _record(effects[0], "GrantedEffect")
                if effect is not None:
                    skills[game_id(effect)] = effect

    def _write_inherent_skills(
        self, fields: dict[str, object], skills: Mapping[str, RowLike | None], class_id: str
    ) -> None:
        for number, (skill_id, effect) in enumerate(skills.items(), 1):
            prefix = f"inherent_skill{number}_"
            fields[prefix + "id"] = skill_id
            if skill_id in INHERENT_SKILL_FIXED_LEVELS:
                fields[prefix + "min_level"] = 0
                fields[prefix + "max_level"] = 0
            elif class_id in INHERENT_SKILL_LEVEL_CLASSES:
                levels = self.index_for("GrantedEffectsPerLevel.dat64", "GrantedEffect")
                maximum = max(
                    (_integer(row, "Level") for row in _row_values(_index_get(levels, effect))),
                    default=0,
                )
                if maximum > 1:
                    # The wiki derives the minimum from the item's required level.
                    fields[prefix + "max_level"] = min(maximum, INHERENT_SKILL_MAX_LEVEL)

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
        class_id = game_id(_lookup(item, "ItemClass"))
        if self._character_skills:
            self._add_character_skills(item, skills)
        elif class_id == "Spear" and "SpearThrowPlayer" not in skills:
            skills["SpearThrowPlayer"] = None
        self._write_inherent_skills(fields, skills, class_id)
        return True

    def _item_issue(self, reason: str) -> None:
        if self.page_issues is None:
            raise ValueError(reason)
        self.page_issues.append(reason)

    def _type_level(
        self: ItemBuilder,
        fields: dict[str, object],
        item: Row,
        linked: Row | None = None,
    ) -> bool:
        del self, linked
        fields["required_level"] = _lookup(item, "DropLevel")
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
        parser = self
        cls = type(parser)
        if _base_item_id(item) in MISSING_ATTRIBUTE_REQUIREMENTS:
            return bool(cls._type_attribute_optional(parser, fields, item))
        return bool(cls._type_attribute_strict(parser, fields, item))

    def _apply_flask_buffs(
        self: ItemBuilder,
        fields: dict[str, object],
        item: Row,
        linked: Row | None = None,
    ) -> bool:
        del item
        if not isinstance(self, ItemsParser):
            raise TypeError("Expected ItemsParser")
        parser = self
        flask_row = _as_record(linked)
        if flask_row is None:
            raise TypeError(f"Expected flask record, got {type(linked).__name__}")
        buffs = _records(flask_row, "UtilityBuff")
        if not buffs:
            return True

        parts: list[str] = []
        for buff in buffs:
            # Each buff owns its values, even when two buffs use the same stat.
            definition = _required_record(buff, "BuffDefinition")
            flags = _list(definition, "GrantedFlags")
            stats = [game_id(stat) for stat in (*_list(definition, "StatsKeys"), *flags)]
            values = [*_stat_values(buff, "StatValues"), *([1] * len(flags))]
            if len(stats) != len(values):
                raise ValueError("Flask buff stats and values have different lengths")
            lines = parser._get_stats(stats, values, translation_file="stat_descriptions.csd")
            if text := poe2_parser.process_keywords(parser._format_lines(lines)):
                parts.append(text)
        fields["buff_stat_text"] = "<br>".join(parts)
        return True

    _type_spirit: Component = poe2_component(
        "ItemSpirit", Column("SpiritGranted", "spirit", when=present), missing="warn"
    )

    _type_quest_item: Component = poe2_component(
        "QuestItems",
        Column("HelpText", "help_text", _keyword_text, when=bool),
        Column(
            "Description",
            "description",
            _keyword_text,
            when=bool,
        ),
    )

    _type_forgemark: Component = poe2_component(
        "ConquerorsCurrencyTypes",
        Column("MinimumModLevel", "crafting_mod_level_min", when=bool),
        Column("MaximumItemLevel", "crafting_item_level_max", when=bool),
        missing="warn",
    )

    def _process_currency_text(self, infobox: dict[str, object]) -> None:
        for key in ("description", "help_text"):
            value = infobox.get(key)
            if isinstance(value, str) and value:
                infobox[key] = parser.process_keywords(
                    parser.parse_and_handle_description_tags(rr=self.rr, text=value)
                )

    def _stack_description(self) -> str:
        try:
            strings = self._index_for("ClientStrings.dat64", "Id")
            hint = _as_record(strings.get("ItemDisplayStackDescription"))
        except (FileNotFoundError, KeyError, AttributeError, TypeError):
            return ""
        return _text(hint, "Text") if hint is not None else ""

    def _attach_stack_help(self, infobox: dict[str, object], currency_row: RowLike) -> None:
        # The client displays this separately from CurrencyItems.Directions.
        # Keep the wiki's choice of whether to include it in the tooltip.
        help_text = _text(infobox, "help_text")
        if (
            help_text
            and _number(currency_row, "StackSize") > 1
            and (text := self._stack_description())
        ):
            self._item_help = ItemHelp(expanded=help_text + " " + text)

    def _currency_extra(
        self: ItemBuilder,
        infobox: dict[str, object],
        base_item_type: Row,
        currency: object,
    ) -> bool:
        if not isinstance(self, ItemsParser):
            raise TypeError("Expected ItemsParser")
        currency_row = _as_record(currency)
        if currency_row is None:
            raise TypeError(f"Expected currency record, got {type(currency).__name__}")
        self._process_currency_text(infobox)
        self._attach_stack_help(infobox, currency_row)
        action = _text(currency_row, "Action")
        if action and action.startswith("conquerors_reforge_"):
            cls = type(self)
            return bool(cls._type_forgemark(self, infobox, base_item_type))
        if action in {"use_liquid_emotion", "use_liquid_emotion_then_fracture"}:
            try:
                lines = self._liquid_emotion_outcomes(
                    base_item_type, fractured=action == "use_liquid_emotion_then_fracture"
                )
            except (FileNotFoundError, KeyError, ValueError) as exc:
                self._item_issue(f"Incomplete liquid emotion outcomes: {exc}")
            else:
                intro = _text(infobox, "description")
                infobox["description"] = (intro + "<br><br>" if intro else "") + "<br>".join(lines)
        return True

    def _liquid_rows(self, item: Row) -> list[RowLike]:
        # Both ordinary and Time-Lost jewels have outcomes. Only the former
        # also have the amulet instilling component in BlightCraftingItems.
        if isinstance(item, DatRecord):
            index = self._index_for("LiquidEmotionOutcomes.dat64", "BaseItemType")
            return _row_values(_index_get(index, item))
        return [
            found
            for row in self.rr["LiquidEmotionOutcomes.dat64"]
            if _lookup(row, "BaseItemType") == item and (found := _rowlike(row)) is not None
        ]

    def _liquid_mod_text(self, mod: RowLike, strings: IndexMap, *, fractured: bool) -> str:
        stats = self._get_stats(
            mod=mod, retained_private=frozenset({"local_jewel_effect_base_radius"})
        )
        text = self._format_lines(stats)
        if not text:
            raise ValueError(f"no text for {game_id(mod)}")
        radius = _integer(mod, "RadiusJewelType")
        if radius in {1, 2}:
            wrapper = _client_label(
                strings,
                "ModStatJewelAddToSmall" if radius == 1 else "ModStatJewelAddToNotable",
            )
            if "{0}" not in wrapper:
                raise ValueError("missing radius stat placeholder")
            text = wrapper.replace("{0}", text)
        elif radius != _JEWEL_RADIUS_NORMAL:
            raise ValueError(f"unknown jewel radius type {radius}")
        # The wiki lists the roll text in plain language. Several
        # internal jewel keywords have no matching wiki article.
        text = parser.strip_keywords(text)
        if fractured:
            text = "{{c|fractured|" + text + "}}"
        return text

    def _liquid_lines(
        self,
        choices: Mapping[str, tuple[RowLike | None, RowLike | None]],
        strings: IndexMap,
        *,
        fractured: bool,
    ) -> list[str]:
        lines: list[str] = []
        for jewel, pair in choices.items():
            heading = jewel
            for slot, mod in zip(("Prefix", "Suffix"), pair, strict=True):
                if mod is None:
                    continue
                text = self._liquid_mod_text(mod, strings, fractured=fractured)
                # Contempt mentions the opposite affix in its effect. Use the
                # outcome slot itself, including when the first slot is empty.
                affix = _client_label(strings, "UnifiedCraftingCategory" + slot)
                lines.append(f"{_client_label(strings, heading)} {affix}: {text}")
                heading = "LiquidEmotionAllGemsEitherMod"
        return lines

    def _liquid_emotion_outcomes(self, item: Row, *, fractured: bool) -> list[str]:
        rows = self._liquid_rows(item)
        if len(rows) != 1:
            raise ValueError(f"expected one LiquidEmotionOutcomes row, found {len(rows)}")
        row = rows[0]
        strings = self._index_for("ClientStrings.dat64", "Id")
        choices: dict[str, tuple[RowLike | None, RowLike | None]] = {
            "LiquidEmotion" + attribute: (
                _as_record(_lookup(row, jewel + "Prefix")),
                _as_record(_lookup(row, jewel + "Suffix")),
            )
            for jewel, attribute in (
                ("Ruby", "Str"),
                ("Sapphire", "Int"),
                ("Emerald", "Dex"),
                ("Diamond", "Diamond"),
            )
        }
        # An absent Diamond outcome is significant even if the other three agree.
        first = choices["LiquidEmotionStr"]
        if all(pair == first for pair in choices.values()):
            choices = {"LiquidEmotionAllGems": first}
        lines = self._liquid_lines(choices, strings, fractured=fractured)
        if not lines:
            raise ValueError("no jewel modifiers")
        return lines

    _type_currency: Component = poe2_component(
        "CurrencyItems", *item_fields.currency(), extra=_currency_extra, missing="warn"
    )

    # Some classes contain both Stack components and unrelated items. Keep
    # any explicit CurrencyItems row, but do not require one for a definition
    # with a known alternative component and no Stack.
    _optional_currency: Component = poe2_component(
        "CurrencyItems", *item_fields.currency(), extra=_currency_extra, missing="ignore"
    )

    def _currency_row_exists(self, base_item_type: Row) -> bool:
        try:
            return bool(
                self._index_for("CurrencyItems.dat64", "BaseItemType").get(_rowid(base_item_type))
            )
        except (FileNotFoundError, KeyError):
            return False

    def _type_omen_currency(
        self: ItemBuilder,
        fields: dict[str, object],
        item: Row,
        linked: Row | None = None,
    ) -> bool:
        del linked
        if not isinstance(self, ItemsParser):
            raise TypeError("Expected ItemsParser")
        parser = self
        cls = type(parser)
        if _base_item_id(item) in OPTIONAL_OMEN_CURRENCY and not parser._currency_row_exists(item):
            return bool(cls._optional_currency(parser, fields, item))
        return bool(cls._type_currency(parser, fields, item))

    _type_tiered_currency: Component = poe2_component(
        "TieredCurrency",
        Column("MinimumModLevel", "crafting_mod_level_min", when=bool),
        missing="ignore",
    )

    def _type_map_extra(
        self: ItemBuilder,
        infobox: dict[str, object],
        _base_item_type: Row,
        waystone: object,
    ) -> bool:
        if not isinstance(self, ItemsParser):
            raise TypeError("Expected ItemsParser")
        waystone_row = _as_record(waystone)
        if waystone_row is None:
            raise TypeError(f"Expected waystone record, got {type(waystone).__name__}")
        number = _lookup(waystone_row, "Tier")
        tier_raw = (
            _index_get(self._index_for("MapTiers.dat64", "Tier"), number)
            if type(number) is int
            else None
        )
        tier = _as_record(tier_raw)
        level = _lookup(tier, "Level") if tier is not None else None
        if type(level) is int and level >= 0:
            infobox["map_area_level"] = level
        elif self.page_issues is not None:
            self.page_issues.append("Missing or ambiguous map area level")
        return True

    _type_map: Callable[..., object] = poe2_component(
        "Maps", Column("Tier", "map_tier"), extra=_type_map_extra, missing="warn"
    )

    def _essence_target(self, raw_target: object) -> str:
        target_row = _as_record(raw_target)
        if type(raw_target) is int:
            try:
                target_row = _as_record(self.rr["EssenceTargetItemCategories.dat64"][raw_target])
            except (KeyError, FileNotFoundError):
                target_row = None
        return parser.process_keywords(_text(target_row, "Text")) if target_row else ""

    def _essence_mod_text(self, mod: RowLike) -> str:
        desc = _text(mod, "Text")
        # Extract from Mod or DisplayMod if no explicit text
        if desc:
            return desc
        for mod_key in ("Mod", "DisplayMod"):
            effect = _as_record(_lookup(mod, mod_key))
            if effect is None:
                continue
            ids, values = self._read_mod_stats(effect)
            kind = _record(effect, "ModType")
            stat_values: list[int | StatValues] = [*values]
            if kind is not None:
                linked = [
                    game_id(stat)
                    for _, _, stat, _ in mod_slots(effect, linked_only=True)
                    if stat is not None
                ]
                if linked == [game_id(s) for s in _list(kind, "Stat")]:
                    _item_conditions(ids, stat_values)
            return "<br>".join(self._get_stats(ids, stat_values, mod=effect))
        return desc

    def _essence_line(self, mod: RowLike) -> str | None:
        target = self._essence_target(_lookup(mod, "TargetItemCategory"))
        text = parser.process_keywords(self._essence_mod_text(mod) or "")
        line = ": ".join(filter(None, (target, text)))
        return line or None

    def _type_essence_extra(
        self: ItemBuilder,
        infobox: dict[str, object],
        _base_item_type: Row,
        essence: object,
    ) -> bool:
        if not isinstance(self, ItemsParser):
            raise TypeError("Expected ItemsParser")
        essence_row = _as_record(essence)
        if essence_row is None:
            raise TypeError(f"Expected essence record, got {type(essence).__name__}")
        lines: list[str] = []
        intro = _text(infobox, "description")
        if intro:
            lines.append(intro)
        essence_index = self._index_for("EssenceMods.dat64", "Essence")
        lines.extend(
            line
            for mod in _row_values(_index_get(essence_index, essence_row))
            if (line := self._essence_line(mod)) is not None
        )
        if lines:
            infobox["description"] = "<br>".join(lines)
        return True

    _type_essence: Callable[..., object] = poe2_component(
        "Essences",
        Column("MonsterMod", "essence_monster_modifier_ids", game_id, when=bool),
        extra=_type_essence_extra,
        missing="ignore",
    )

    _type_liquid_emotion: Callable[..., object] = poe2_component(
        "BlightCraftingItems",
        Column("Tier", "liquid_emotion_tier"),
        Column("EnchantedMod", "liquid_emotion_mod", game_id, when=bool),
        missing="ignore",
    )

    _type_abyss_bones: Callable[..., object] = poe2_component(
        "AbyssBenchTicketTypes",
        Column("MinimumModLevel", "crafting_mod_level_min", when=bool),
        Column("MaximumItemLevel", "crafting_item_level_max", when=bool),
        missing="ignore",
    )

    def _augment_lines(self, links: Sequence[RowLike], amounts: Iterable[object]) -> list[str]:
        ids = [str(game_id(stat)) for stat in links]
        values = _stat_values_from(amounts)
        if len(ids) != len(values) or len(set(ids)) != len(ids):
            self._item_issue("Augment stat IDs and values have different lengths or duplicate IDs")
            return []
        dictionary = self.tc["stat_descriptions.csd"]
        # A suffix increases both the suffix cap and the overall cap by one.
        # The Fox Idol grants the effect and enables its display. Each paired
        # effect is fully described by the first line only for equal unit flags.
        if (
            values == [1, 1]
            and tuple(ids)
            in {
                ("local_maximum_suffixes_allowed_+", "local_maximum_mods_allowed_+"),
                (
                    "local_non_fox_idols_gain_additional_socketable_mods",
                    "display_additional_socketable_mods_for_idols",
                ),
            }
            and dictionary.describes(ids[0])
            and not dictionary.describes(ids[1])
        ):
            lines = self._get_stats(ids[:1], values[:1], translation_file="stat_descriptions.csd")
            if lines:
                return lines
        # This private Buckler effect has no client prose. Distinguish an
        # editorial description from a visible, localized tooltip.
        hidden_buckler = (
            self.lang == "English"
            and ids == ["companions_gain_onslaught_when_you_parry"]
            and values == [1]
        )
        if (
            hidden_buckler
            and _lookup(links[0], "IsPublic") is False
            and not dictionary.describes(ids[0])
            and not dictionary.suppresses(ids[0])
        ):
            return ["[Companion|Companions] gain [Onslaught] when you [Parry] (Hidden)"]
        _item_conditions(ids, values)
        return self._get_stats(ids, values, translation_file="stat_descriptions.csd")

    def _soulcore_currency(
        self, infobox: dict[str, object], base_item_type: Row, soulcore_row: RowLike
    ) -> bool:
        cls = type(self)
        limit = _lookup(soulcore_row, "Limit")
        if limit and game_id(limit) == "AncientAugment":
            if self._currency_row_exists(base_item_type):
                return bool(cls._type_currency(self, infobox, base_item_type))
            return bool(cls._optional_currency(self, infobox, base_item_type))
        if _base_item_id(
            base_item_type
        ) in OPTIONAL_SOULCORE_CURRENCY and not self._currency_row_exists(base_item_type):
            return bool(cls._optional_currency(self, infobox, base_item_type))
        return bool(cls._type_currency(self, infobox, base_item_type))

    def _soulcore_ancient_help(self, infobox: dict[str, object], soulcore_row: RowLike) -> None:
        limit = _lookup(soulcore_row, "Limit")
        if not (limit and game_id(limit) == "AncientAugment"):
            return
        directions = _record(soulcore_row, "Description")
        direction_text = _text(directions, "Text")
        if directions is not None and direction_text:
            self._item_help = ItemHelp(inherited=_text(infobox, "help_text"))
            infobox["help_text"] = parser.process_keywords(direction_text)

    def _soulcore_lines(self, soulcore_row: RowLike) -> tuple[list[str], list[str], list[RowLike]]:
        ordinary: list[str] = []
        bonded: list[str] = []
        # Group translated lines by destination, keeping client order within each group.
        index = self._index_for("SoulCoreStats.dat64", "SoulCore")
        targets = _row_values(_index_get(index, soulcore_row))
        for row in targets:
            category = _required_record(row, "StatCategory")
            classes = _records(category, "TargetItemClasses")
            target = _text(category, "Display") or (_text(classes[0], "Name") if classes else "")
            for field, lines in (("Stats", ordinary), ("BondedStats", bonded)):
                entries = _records(row, field)
                if not entries:
                    continue
                text = self._augment_lines(entries, _list(row, field + "Values"))
                if text:
                    lines.append(f"{target}: {'<br>'.join(text)}")
        return ordinary, bonded, targets

    def _soulcore_help(self, infobox: dict[str, object], target: RowLike) -> None:
        classes = _required_record(target, "StatCategory")
        class_rows = _records(classes, "TargetItemClasses")
        help_text = _text(infobox, "help_text")
        if len(class_rows) != 1 or "in a Weapon or Armour " not in help_text:
            return
        # The editor may have named the sole permitted equipment class.
        name = _base_item_id(class_rows[0])
        if not name:
            return
        lower = name.casefold()
        phrase = (
            f"in {name} "
            if lower.endswith("s")
            else f"in {'an' if lower[0] in 'aeiou' else 'a'} {name} "
        )
        previous = self._item_help
        expanded = (previous.expanded or help_text).replace("in a Weapon or Armour ", phrase)
        self._item_help = ItemHelp(expanded=expanded, inherited=previous.inherited)

    def _type_soulcore_extra(
        self: ItemBuilder,
        infobox: dict[str, object],
        base_item_type: Row,
        soulcore: object,
    ) -> bool:
        if not isinstance(self, ItemsParser):
            raise TypeError("Expected ItemsParser")
        soulcore_row = _as_record(soulcore)
        if soulcore_row is None:
            raise TypeError(f"Expected soulcore record, got {type(soulcore).__name__}")
        # Ancient Augments carry their directions on SoulCores itself. They
        # have a limit and dedicated effects, but no currency stack record.
        handled = self._soulcore_currency(infobox, base_item_type, soulcore_row)
        self._soulcore_ancient_help(infobox, soulcore_row)
        # Some have extra desc that is not in game
        if _text(infobox, "description"):
            del infobox["description"]
        ordinary, bonded, targets = self._soulcore_lines(soulcore_row)
        directions = _record(soulcore_row, "Description")
        if self.lang == "English" and len(targets) == 1 and not directions:
            self._soulcore_help(infobox, targets[0])
        if ordinary:
            infobox["augment_stat_text"] = parser.process_keywords("<br>".join(ordinary))
        if bonded:
            infobox["augment_stat_text_bonded"] = parser.process_keywords("<br>".join(bonded))
        return bool(handled)

    _type_soulcore: Component = poe2_component(
        "SoulCores",
        Column("RequiredLevel", "required_level", when=positive),
        Column(
            "Limit",
            "augment_limit",
            _augment_limit,
            when=bool,
        ),
        Column("Type", "augment_type_id", _soulcore_type_id, when=bool),
        Column("Type", "augment_type", _soulcore_type_name, when=bool),
        extra=_type_soulcore_extra,
    )

    def _type_uncutgem(
        self: ItemBuilder,
        fields: dict[str, object],
        item: Row,
        linked: Row | None = None,
    ) -> bool:
        del linked
        if not isinstance(self, ItemsParser):
            msg = "Expected ItemsParser"
            raise TypeError(msg)
        parser = self
        class_id = game_id(_lookup(item, "ItemClass"))
        if class_id == "UncutSkillGemStackable":
            if "Quest" in game_id(item):
                desc_text = "SkillGemBlueTextNoLevel"
            else:
                desc_text = "SkillGemBlueText"
            help_text = "ItemDescriptionUncutSkillGem"
        elif class_id == "UncutSupportGemStackable":
            desc_text = "SupportGemBlueTextNoLevel"
            help_text = "ItemDescriptionUncutSupportGem"
        elif class_id == "UncutReservationGemStackable":
            desc_text = "PersistentBuffSkillGemBlueText"
            help_text = "ItemDescriptionUncutBuffGem"
        else:
            msg = f"Unknown uncut gem class: {class_id}"
            raise ValueError(msg)

        client_strings = parser.rr["ClientStrings.dat64"].index["Id"]
        fields["help_text"] = _text(client_strings[help_text], "Text")
        fields["description"] = _text(client_strings[desc_text], "Text").replace("{0}", "#")

        return True

    def _base_gem_component(
        self: ItemBuilder,
        fields: dict[str, object],
        item: Row,
        linked: Row | None = None,
    ) -> bool | list[dict[str, object]]:
        del linked
        if not isinstance(self, ItemsParser):
            raise TypeError("Expected ItemsParser")
        parser = self
        return parser._type_gem(fields, item)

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
                    _format_speed,
                    when=_nonzero,
                ),
            ),
            damage=(
                *item_fields.WEAPON,
                Column("ReloadTime", "reload_time", _format_time, when=positive),
            ),
            level=_type_level,
            attributes=_type_attribute,
            buffs=_apply_flask_buffs,
            inherent_skill=_type_inherent_skill,
            weapons=WEAPON_CLASSES,
        ),
        **dict.fromkeys(
            ("Amulet", "Ring", "Belt", "Quiver", "Wand", "Staff", "TrapTool"),
            (_type_inherent_skill, _type_level),
        ),
        "Sceptre": (_type_inherent_skill, _type_level, _type_spirit),
        "Active Skill Gem": (_base_gem_component,),
        "Meta Skill Gem": (_base_gem_component,),
        "Support Skill Gem": (_type_level, _base_gem_component),
        **dict.fromkeys(UNCUT_GEM_CLASSES, (_type_uncutgem,)),
        **dict.fromkeys(CURRENCY_CLASSES, (_type_currency,)),
        "StackableCurrency": (
            _type_currency,
            _type_tiered_currency,
            _type_essence,
            _type_liquid_emotion,
            _type_abyss_bones,
        ),
        "SoulCore": (_type_soulcore,),
        "Map": (_type_map,),
        "QuestItem": (_type_quest_item,),
    }

    def _quest_variant(self, item: Row) -> bool:
        kind = game_id(_lookup(item, "ItemClass"))
        if kind == "QuestItem":
            return True
        if kind != "StackableCurrency":
            return False
        inherited = _lookup(item, "InheritsFrom")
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
        if game_id(_lookup(other, "ItemClass")) not in {
            "Breachstone",
            "PinnacleKeyStackable",
            "MapFragment",
            "StackableCurrency",
        }:
            return False
        art, twin = _record(quest, "ItemVisualIdentity"), _record(other, "ItemVisualIdentity")
        if not art or not twin or game_id(art) != game_id(twin):
            return False
        try:
            links = self._index_for("QuestItems.dat64", "BaseItemType").get(_rowid(quest))
        except (FileNotFoundError, KeyError):
            return False
        link_rows = _row_values(links)
        return len(link_rows) == 1 and bool(_lookup(link_rows[0], "TriggeredQuestFlag"))

    @override
    def _disambiguate(
        self, kind: str, fields: dict[str, object], item: Row, reader: RelationalReader
    ) -> str | None:
        name = _text(item, "Name")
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
        implicit_mods = _records(item, self.schema.implicits)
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
                cls._type_omen_currency if fn is cls._type_currency else fn for fn in components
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
                cls._optional_currency if fn is cls._type_currency else fn for fn in components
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
        visual = _required_record(base_item_type, self.schema.visual)
        comp = _lookup(visual, "Composition")

        def process(img: Image) -> Image:
            if comp == constants.ITEM_VISUAL_COMPOSITIONS.FLASK:
                img = flask_icon(img, 105, 212)
            return resize_icon(img, 420)

        return process

    _shade_sigil: Callable[..., Image] = _shade_map_sigil
