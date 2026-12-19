"""Load PoE 1 data and format tagged text for wiki page builders."""

from __future__ import annotations

from collections.abc import Mapping
from functools import cached_property
from typing import TYPE_CHECKING, ClassVar, Protocol, TypeAlias, TypeGuard, cast, runtime_checkable

from typing_extensions import override

from PyPoE.export.context import DataContext
from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats.dat import DatRecord, IndexResult
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.wiki.description_tags import KEYWORD, DescriptionTags, strip_keywords
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.model import POE1, GameAdapter
from PyPoE.wiki.parser_base import WikiParser, get_language
from PyPoE.wiki.poe1.inter_wiki import link_english
from PyPoE.wiki.wikitext import find_template

if TYPE_CHECKING:
    import re
    from collections.abc import Callable

    from PyPoE.export.options import BuilderOptions
    from PyPoE.game.formats.translations import TranslationResult
    from PyPoE.wiki.selection import Row

__all__ = [
    "BaseParser",
    "RowValue",
    "TagHandler",
    "as_row",
    "find_template",
    "index_rows",
    "make_inter_wiki_links",
    "process_keywords",
    "row_field",
    "row_id",
    "row_lookup",
    "row_number",
    "row_records",
    "row_text",
    "row_values",
    "strip_keywords",
]

RowValue: TypeAlias = DatRecord | Mapping[str, object]


@runtime_checkable
class _HasRowId(Protocol):
    @property
    def rowid(self) -> object: ...


@runtime_checkable
class _IndexLike(Protocol):
    def get(self, key: object) -> object: ...


def row_id(row: object) -> int:
    """Return a row's integer rowid.

    Returns:
        The row's rowid.

    Raises:
        TypeError: If the value has no integer rowid.
    """
    if isinstance(row, _HasRowId) and isinstance(row.rowid, int):
        return row.rowid
    if isinstance(row, IndexResult) and len(row) == 1:
        return int(row.only().rowid)
    msg = f"Expected a row with an integer rowid, got {type(row).__name__}"
    raise TypeError(msg)


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _is_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple))


def as_row(value: object) -> RowValue | None:
    """Return a record or string-keyed mapping, accepting a unique relation result.

    Returns:
        The record, mapping, or None when no unique row is present.
    """
    if isinstance(value, DatRecord) or _is_mapping(value):
        return value
    if isinstance(value, IndexResult) and len(value) == 1:
        return value.only()
    if _is_list(value) and len(value) == 1:
        item = value[0]
        if isinstance(item, DatRecord) or _is_mapping(item):
            return item
    return None


def row_field(row: object, key: str) -> object:
    """Read a named field from a DAT record or a plain mapping.

    Returns:
        The raw field value, or None when the row has no such field.
    """
    if isinstance(row, DatRecord):
        return row[key]
    if _is_mapping(row):
        return row[key]
    return None


def row_lookup(row: object, key: str) -> object:
    """Read an optional field without failing when the column is absent.

    Returns:
        The raw field value, or None when the field is absent.
    """
    if isinstance(row, DatRecord):
        return row.get(key)
    if _is_mapping(row):
        return row.get(key)
    return None


def _is_object_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    return isinstance(value, Mapping)


def value_rows(value: object) -> list[RowValue]:
    """Return every record contained in a relation value or index result.

    Returns:
        The contained records, preserving source order.
    """
    if isinstance(value, DatRecord) or _is_mapping(value):
        return [value]
    if isinstance(value, IndexResult):
        return list(value)
    if _is_sequence(value):
        rows: list[RowValue] = []
        for item in value:
            row = as_row(item)
            if row is not None:
                rows.append(row)
        return rows
    return []


def index_rows(index: object, key: object) -> list[RowValue]:
    """Look up a key in an index whose runtime shape can be a plain mapping.

    Returns:
        The records stored for the key, or an empty list.
    """
    if _is_object_mapping(index):
        for entry_key, value in index.items():
            if entry_key == key:
                return value_rows(value)
    elif isinstance(index, _IndexLike):
        return value_rows(index.get(key))
    return []


def row_text(row: object, key: str) -> str:
    value = row_field(row, key)
    return value if isinstance(value, str) else ""


def row_number(row: object, key: str, default: float = 0) -> float:
    value = row_field(row, key)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if value is None:
        return default
    msg = f"Expected number in {key!r}, got {type(value).__name__}"
    raise TypeError(msg)


def row_values(row: object, key: str) -> list[object]:
    value = row_field(row, key)
    if _is_sequence(value):
        return list(value)
    return []


def row_records(row: object, key: str) -> list[RowValue]:
    value = row_field(row, key)
    if isinstance(value, DatRecord) or _is_mapping(value):
        return [value]
    if _is_sequence(value):
        records: list[RowValue] = []
        for item in value:
            record = as_row(item)
            if record is not None:
                records.append(record)
        return records
    return []


def skill_icon_name(active: object) -> str:
    """Transfigured skills reuse their base name only when the artwork matches.

    Returns:
        The display name to use for the skill icon.
    """
    base = as_row(row_field(active, "TransfigureBase"))
    if base and row_text(active, "Icon_DDSFile") == row_text(base, "Icon_DDSFile"):
        return row_text(base, "DisplayedName")
    return row_text(active, "DisplayedName")


class _PassiveSkillSizes(Protocol):
    KEYSTONE: object
    NOTABLE: object


class _ParserConstants(Protocol):
    MOD_TRANSLATION_MAP: Mapping[str, str]
    PASSIVE_SKILL_SIZES: _PassiveSkillSizes


def _as_constants(module: object) -> _ParserConstants:
    return cast("_ParserConstants", module)


class BaseParser(WikiParser):
    schema: ClassVar[GameAdapter] = POE1
    _constants: ClassVar[_ParserConstants] = _as_constants(constants)

    @override
    def _source(self, _options: BuilderOptions | None) -> DataContext:
        language = getattr(_options, "language", None) or get_language()
        root = getattr(_options, "data_dir", None) or resolve_data_root(poe2=False)
        return DataContext(str(root), language, getattr(_options, "patch", None), game=self.game)

    def _export_skill_icon(
        self, active: object, parsed_args: BuilderOptions, *, fallback: Callable[[], str]
    ) -> tuple[str, str]:
        name, icon_name = row_text(active, "DisplayedName"), skill_icon_name(active)
        icon = row_text(active, "Icon_DDSFile")
        if parsed_args.store_images and icon:
            self._write_dds(
                data=self.file_system.get_file(icon),
                out_path=self._img_path / f"{icon_name or fallback()} skill icon.dds",
                parsed_args=parsed_args,
            )
        return name, icon_name

    # Format translation result
    @override
    def _format_tr(self, tr: TranslationResult) -> str:
        return make_inter_wiki_links(super()._format_tr(tr))

    @cached_property
    def _tags(self) -> DescriptionTags:
        return TagHandler(self.rr)

    @override
    def _stat_markup(self, text: str, *, hidden: bool = False, veiled: str | None = None) -> str:
        del self
        if veiled is not None:
            text = f"{{{{Veiled|{veiled}|{text}}}}}"
        return make_inter_wiki_links(text if hidden else process_keywords(text))

    @override
    def _granted_effect(self, mod: Row, result: TranslationResult) -> str | None:
        effects = row_records(mod, "GrantedEffectsPerLevelKeys")
        if not effects or not effects[0]:
            return None
        found = {stat for match in result.matches for stat in match.translation.ids}
        if not any(
            key.startswith("local_display_")
            and key not in found
            and result.source_values[key] == (0, 0)
            for key in result.source_ids
        ):
            return None

        granted = as_row(row_field(effects[0], "GrantedEffect"))
        if granted is None:
            return None
        skill = game_id(granted)
        link = f"{{{{sl|id={skill}}}}}"
        if row_field(granted, "IsSupport"):
            message = "ModGrantsSupportEffectWithLevel"
            if name := row_text(granted, "SupportName"):
                link = f"{{{{sl|id={skill}|name={name}}}}}"
        else:
            message = (
                "ModGrantsEffect"
                if row_field(granted, "CannotBeSupported")
                else "ModGrantsEffectWithLevel"
            )
        strings = self._index_for("ClientStrings.dat64", "Id")
        return row_text(strings[message], "Text").format(link, row_field(effects[0], "Level"))


class TagHandler(DescriptionTags):
    _ITEM_LINK: ClassVar[str] = "{{iil|%s}}"
    _WORDLIST_COLUMN: ClassVar[str] = "WordlistsKey"
    UNIQ_FORMATS: ClassVar[dict[str, str]] = {
        "Grand Spectrum": "[[%s]]",
        "Precursor's Emblem": "[[%s]]",
    }

    CUSTOM_LINKS: ClassVar[dict[str, str]] = {
        "4x Scarab": "4x [[Scarab]]",
        "Horned Scarab": "[[Horned Scarab]]",
        "Cartography Scarab": "[[Cartography Scarab (disambiguation)|Cartography Scarab]]",
        "Divination Scarab": "[[Divination Scarab (disambiguation)|Divination Scarab]]",
        "Bestiary Scarab": "[[Bestiary Scarab (disambiguation)|Bestiary Scarab]]",
        "Sulphite Scarab": "[[Sulphite Scarab (disambiguation)|Sulphite Scarab]]",
        "Torrent's Reclamation": "{{iil|The Torrent's Reclamation|Torrent's Reclamation}}",
        "League-Specific Item": "[[League-Specific Item]]",
        "Replica Item": "[[Replica Item]]",
    }

    colours: ClassVar[dict[str, str]] = DescriptionTags.colours | {
        "corrupted": "corrupted",
        "fractured": "fractured",
        "brequelmutated": "foulborn",
        "legiondivergent": "vestigial",
    }


def make_inter_wiki_links(string: str) -> str:
    """Add wiki links in languages with known link rules.

    Returns:
        The text with wiki links applied for the active language.
    """
    return link_english(string) if get_language() == "English" else string


def process_keywords(text: str) -> str:
    """Convert client keyword tags into wiki keyword templates.

    Returns:
        The text with client keyword tags converted to templates.
    """
    if "[DNT" in text or "[UNUSED" in text:
        # Don't treat these tags as keywords
        return text

    def replace(match: re.Match[str]) -> str:
        key, _, label = match[1].partition("|")
        return "{{keyword|" + (key if key == label else match[1]) + "}}"

    return KEYWORD.sub(replace, text)
