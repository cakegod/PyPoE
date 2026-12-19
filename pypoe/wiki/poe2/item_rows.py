"""Shared row access and selection helpers for PoE 2 items."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from enum import Enum
from typing import TYPE_CHECKING, TypeAlias, TypeGuard, cast, overload

from pypoe.game.constants import poe2 as constants
from pypoe.game.formats.dat import DatRecord, IndexMap, IndexResult, RelationalReader
from pypoe.support.names import checked_local_name, id_words
from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2 import parser
from pypoe.wiki.poe2.gems.infobox import GEM_ITEM_CLASSES
from pypoe.wiki.poe2.gems.source import gem_names
from pypoe.wiki.poe2.item_constants import DRAFT_SUFFIXES, EXCLUSIONS, RULES

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from pypoe.export.context import DataContext
    from pypoe.game.formats.dat import IndexKey
    from pypoe.game.formats.identity import GameId
    from pypoe.wiki.parser_base import StatValues
    from pypoe.wiki.selection import Row

RowLike: TypeAlias = DatRecord | Mapping[str, object]

_PAIR_SIZE = 2


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _is_object_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _is_pair(value: object) -> TypeGuard[tuple[object, object]]:
    if not isinstance(value, tuple):
        return False
    return len(cast("tuple[object, ...]", value)) == _PAIR_SIZE


def lookup(row: object, key: str) -> object:
    if isinstance(row, DatRecord):
        return row.get(key)
    if isinstance(row, IndexResult):
        if len(row) != 1:
            return None
        return lookup(row.only(), key)
    if _is_mapping(row):
        return row.get(key)
    return None


def rowlike(value: object) -> RowLike | None:
    if isinstance(value, DatRecord):
        return value
    if _is_mapping(value):
        return value
    return None


def as_record(value: object) -> RowLike | None:
    row = rowlike(value)
    if row is not None:
        return row
    if isinstance(value, IndexResult) and len(value) == 1:
        return value.only()
    if _is_object_list(value) and len(value) == 1:
        return rowlike(value[0])
    return None


def record(row: object, key: str) -> RowLike | None:
    return as_record(lookup(row, key))


def required_record(row: object, key: str) -> RowLike:
    found = record(row, key)
    if found is None:
        raise TypeError(f"Expected record in {key!r}, got {type(lookup(row, key)).__name__}")
    return found


def records(row: object, key: str) -> list[RowLike]:
    value = lookup(row, key)
    single = rowlike(value)
    if single is not None:
        return [single]
    if _is_object_list(value):
        return [found for item in value if (found := rowlike(item)) is not None]
    return []


def as_list(row: object, key: str) -> list[object]:
    value = lookup(row, key)
    if _is_object_list(value):
        return [*value]
    return []


def text(row: object, key: str, default: str = "") -> str:
    value = lookup(row, key)
    return value if isinstance(value, str) else default


def integer(row: object, key: str, default: int = 0) -> int:
    value = lookup(row, key)
    return value if type(value) is int else default


def number(row: object, key: str, default: float = 0) -> float:
    value = lookup(row, key)
    if isinstance(value, (int, float)):
        return float(value)
    return default


def keyword_text(value: object) -> str:
    return parser.process_keywords(text(value, "Text"))


def format_speed(value: object) -> str:
    return f"{value / 100:n}" if isinstance(value, (int, float)) else ""


def format_time(value: object) -> str:
    return f"{value / 1000:n}" if isinstance(value, (int, float)) else ""


def nonzero(value: object) -> bool:
    return value != 0


def augment_limit(value: object) -> object:
    content = text(value, "Text")
    limit = lookup(value, "Limit")
    return parser.process_keywords(content.format(limit)) if content else limit


def rowid(row: object) -> int:
    value = getattr(row, "rowid", None)
    return value if type(value) is int else -1


def row_values(value: object) -> list[RowLike]:
    single = rowlike(value)
    if single is not None:
        return [single]
    if _is_object_list(value):
        return [found for item in value if (found := rowlike(item)) is not None]
    return []


def index_get(index: Mapping[IndexKey, IndexResult], key: object) -> IndexResult | None:
    if isinstance(key, (DatRecord, bytes, str, int, float, bool, Enum, type(None))):
        return index.get(key)
    for candidate, value in index.items():
        if candidate is key or candidate == key:
            return value
    return None


def gem_weights(gem: object) -> dict[str, int]:
    weights: dict[str, int] = {}
    for name in ("Strength", "Dexterity", "Intelligence"):
        weights[name.lower()] = integer(gem, name + "RequirementPercent")
    return weights


def stat_values_from(amounts: Iterable[object]) -> list[int | StatValues]:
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


def stat_values(row: object, key: str) -> list[int | StatValues]:
    return stat_values_from(as_list(row, key))


def item_conditions(ids: list[str], values: list[int | StatValues]) -> None:
    # An individual augment or a complete essence mod is neither a gem nor
    # the weapon it can be applied to. Only its own damage override applies.
    for stat, flag in (
        ("local_physical_damage_+%", "local_weapon_no_physical_damage"),
        ("base_number_of_crossbow_bolts", "quality_display_base_number_of_crossbow_bolts_is_gem"),
    ):
        if stat in ids and flag not in ids:
            ids.append(flag)
            values.append(0)


def soulcore_type_id(value: object) -> object:
    if isinstance(value, (DatRecord, IndexResult)) or _is_mapping(value):
        return game_id(value)
    return value


def soulcore_type_name(value: object) -> object:
    if not isinstance(value, (DatRecord, IndexResult)) and not _is_mapping(value):
        return value
    name = lookup(value, "Name")
    if isinstance(name, str):
        return parser.strip_keywords(name)
    raise TypeError(f"Expected a text Name, got {type(name).__name__}")


def base_item_id(row: object) -> str:
    try:
        return game_id(row)
    except (KeyError, TypeError, AttributeError, ValueError):
        return ""


def excluded_base(item: object) -> bool:
    key, kind = game_id(item), game_id(lookup(item, "ItemClass"))
    if kind.endswith("_OLD") or EXCLUSIONS.matches(key, kind):
        return True
    if lookup(item, "ModDomain") != constants.ModDomain.ITEM:
        return False

    # Verisium equipment is crafted from a base. The last Grasping Mail is
    # a distinct base. Name prefixes and runeforged tags both miss variants.
    if "Verisium" in key:
        return key != "Metadata/Items/Armours/BodyArmours/FourBodyStrDexInt3Verisium9"
    tags = as_list(item, "TagsKeys")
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
        name = text(item, "Name")
        if "[DNT" in name or "[UNUSED" in name:
            continue
        if gems:
            if game_id(lookup(item, "ItemClass")) in GEM_ITEM_CLASSES:
                yield item
        elif not excluded_base(item):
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
        if not text(item, "Name"):
            continue
        if not gems and game_id(lookup(item, "ItemClass")) == "QuestItem":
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
        if not text(item, "Name"):
            continue
        for mod in as_list(item, "Implicit_Mods"):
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
        name = text(row, "Name")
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
    key, kind = game_id(item), game_id(lookup(item, "ItemClass"))
    level = lookup(item, "DropLevel")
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
        name = text(item, "Name")
        if name:
            groups[name].append(item)

    choices: dict[str, Row] = {}
    for name, items in groups.items():
        if len(items) == 1:
            choices[name] = items[0]
            continue
        kinds = Counter(game_id(lookup(item, "ItemClass")) for item in items)
        levels = Counter(level for item in items if type(level := lookup(item, "DropLevel")) is int)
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


def client_label(strings: IndexMap, key: str) -> str:
    entry = as_record(strings.get(key))
    label = text(entry, "Text") if entry is not None else ""
    if not label:
        raise ValueError(f"empty client string {key}")
    return label
