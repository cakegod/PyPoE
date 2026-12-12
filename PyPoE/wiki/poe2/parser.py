"""Wiki Export Handler

Base classes and related functions for Wiki Export Handlers.

Classes
-------------------------------------------------------------------------------

.. autoclass:: BaseParser

.. autoclass:: WikiCondition

.. autoclass:: TagHandler

Functions
-------------------------------------------------------------------------------

.. autofunction:: find_template

.. autofunction:: format_result_rows

.. autofunction:: make_inter_wiki_links

.. autofunction:: parse_and_handle_description_tags
"""

import os
import re
import warnings
from collections import OrderedDict
from collections.abc import Callable, Iterable, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cached_property, lru_cache, partial
from types import NotImplementedType
from typing import ClassVar, Unpack

from PyPoE.cli.console import Msg, console
from PyPoE.cli.data_paths import resolve_data_root
from PyPoE.game import constants as gameconstants
from PyPoE.game.constants import poe2 as constants
from PyPoE.game.formats.dat import DatFile, RelationalReader, RelationColumns, Table
from PyPoE.game.formats.identity import Language, TranslationId
from PyPoE.game.formats.it import ITFileCache
from PyPoE.game.formats.ot import OTFileCache
from PyPoE.game.formats.table_paths import find_table, table_is_64bit
from PyPoE.game.formats.translations import (
    CUSTOM_HIDDEN,
    MissingIdentifierWarning,
    TranslationFileCache,
    TranslationOptions,
    TranslationResult,
    TranslationStringFormatResult,
    get_custom_translation_file,
    install_data_dependant_quantifiers,
    use_translation_quantifiers,
)
from PyPoE.game.schemas import load, load_for_poe2_patch
from PyPoE.game.simulation.mods import get_mod_translation_file
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.game.text import TagHandler as TagHandlerCallable
from PyPoE.game.text import parse_description_tags
from PyPoE.wiki.arguments import BuilderOptions
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.lua_tokens import format_template_module
from PyPoE.wiki.parser_base import ParserPrimitives, get_language
from PyPoE.wiki.poe2.keyword_links import KEYWORD_LINKS as _KEYWORD_LINK_MAP
from PyPoE.wiki.poe2.keyword_links import KeywordLink as KeywordLink
from PyPoE.wiki.selection import Row
from PyPoE.wiki.wikitext import (
    TemplateMatch,
    apply_simple_column_map,
    find_template,
    format_template,
)

_ACTIVE_DATA_CONTEXT = ContextVar("poe2_export_data", default=None)

__all__ = [
    "BaseParser",
    "TagHandler",
    "WikiCondition",
    "apply_simple_column_map",
    "find_template",
    "format_result_rows",
    "make_inter_wiki_links",
    "parse_and_handle_description_tags",
    "process_keywords",
    "strip_keywords",
]

DEFAULT_INDENT = 32

LanguageKey = str
"""Language name used as the key of per-language lookup tables."""

StatId = str
"""Identifier of a stat in translation files and .dat stat tables."""

TranslationValue = int | tuple[int, int]
"""Stat value or (min, max) value pair as interpolated into a stat string."""


def _get_poe2_data_path(
    base_path: str | os.PathLike[str] | None, args: BuilderOptions | None = None
) -> str:
    return str(
        resolve_data_root(
            poe2=True,
            base_path=None if base_path is None else os.fspath(base_path),
            data_dir=getattr(args, "data_dir", None),
            patch=getattr(args, "patch", None),
        )
    )


_LANG: dict[LanguageKey, dict[str, str]] = {
    "English": {
        "Hidden": "Hidden",
    },
}


class DataContext:
    """Game data owned by one export invocation, loaded only when needed."""

    def __init__(self, base_path: str, language: Language, patch: object = None) -> None:
        self.base_path = base_path
        self.language = language
        self.patch = patch or os.path.basename(os.path.normpath(base_path))
        self._translations = {}

    @cached_property
    def specification(self):
        return load_for_poe2_patch(self.patch)

    @cached_property
    def file_system(self):
        return FileSystem(root_path=self.base_path, sparse_lookup=True)

    @cached_property
    def rr(self):
        return self.relational_reader(defer_relations=True)

    def relational_reader(
        self,
        *,
        relation_columns: RelationColumns | None = None,
        defer_relations: bool = False,
    ) -> RelationalReader:
        return RelationalReader(
            path_or_file_system=self.file_system,
            read_options={"use_dat_value": False, "auto_build_index": True, "x64": True},
            specification=self.specification,
            raise_error_on_missing_relation=False,
            language=self.language,
            relation_columns=relation_columns,
            defer_relations=defer_relations,
        )

    @cached_property
    def quantifiers(self):
        overrides = {}
        with use_translation_quantifiers(overrides):
            install_data_dependant_quantifiers(self.rr)
        return overrides

    def translation_cache(self, **options: Unpack[TranslationOptions]) -> TranslationFileCache:
        key = tuple(sorted(options.items()))
        cache = self._translations.get(key)
        if cache is None:
            cache = TranslationFileCache(path_or_file_system=self.file_system, sequel=2, **options)
            self._translations[key] = cache
        return cache

    @cached_property
    def ot(self):
        return OTFileCache(path_or_file_system=self.file_system)

    @cached_property
    def it(self):
        return ITFileCache(path_or_file_system=self.file_system)

    @cached_property
    def custom(self):
        return get_custom_translation_file(sequel=2)

    @cached_property
    def keywords(self):
        return _read_keywords(self.file_system, self.specification)


@contextmanager
def use_data_context(context):
    token = _ACTIVE_DATA_CONTEXT.set(context)
    try:
        with use_translation_quantifiers(context.quantifiers if context else None):
            yield
    finally:
        _ACTIVE_DATA_CONTEXT.reset(token)


class BaseParser(ParserPrimitives):
    """
    :ivar str base_path:

    :ivar rr:
    :type rr: RelationalReader

    :ivar tc:
    :type tc: TranslationFileCache

    :ivar custom:
    :type custom: TranslationFile
    """

    _DETAILED_FORMAT = '<span class="tooltip" title="%s">%s</span>'

    _HIDDEN_FORMAT: dict[LanguageKey, str] = {
        "English": "%s (Hidden)",
    }

    _files: list[str] = []
    _translations: list[str] = []
    _TC_KWARGS: ClassVar[TranslationOptions] = {}
    _LOCALIZED_TRANSLATIONS = False
    _RELATION_COLUMNS: ClassVar[RelationColumns | None] = None
    _parsed_args: BuilderOptions | None

    @property
    def parsed_args(self) -> BuilderOptions:
        """The CLI options for this run; accessible once parsing has started."""
        if self._parsed_args is None:
            raise RuntimeError("Parser options have not been initialized")
        return self._parsed_args

    @parsed_args.setter
    def parsed_args(self, value: BuilderOptions | None) -> None:
        self._parsed_args = value

    def __init__(
        self,
        base_path: str | os.PathLike[str],
        parsed_args: BuilderOptions | None = None,
    ) -> None:
        self.parsed_args = parsed_args
        self.base_path: str | os.PathLike[str] = base_path
        shared = getattr(parsed_args, "data_context", None)
        if shared is None:
            root = _get_poe2_data_path(base_path, parsed_args)
            if parsed_args is not None:
                console(f"PoE 2 data: {root}")
            shared = DataContext(root, get_language(), getattr(parsed_args, "patch", None))
        self.data_context: DataContext = shared
        self.lang: LanguageKey = self.data_context.language
        self.specification = self.data_context.specification
        self.file_system: FileSystem = self.data_context.file_system
        self.rr: RelationalReader = (
            self.data_context.rr
            if self._RELATION_COLUMNS is None
            else self.data_context.relational_reader(relation_columns=self._RELATION_COLUMNS)
        )
        tc_options = self._TC_KWARGS.copy()
        if self._LOCALIZED_TRANSLATIONS:
            tc_options["language"] = self.lang
        self.tc: TranslationFileCache = self.data_context.translation_cache(**tc_options)
        self.ot: OTFileCache = self.data_context.ot
        self.it: ITFileCache = self.data_context.it
        self.custom = self.data_context.custom

        # A standalone command eagerly checks its declared inputs. The batch
        # runner checks its primary table itself and reads other tables lazily.
        if getattr(parsed_args, "data_context", None) is None:
            for file_name in self._files:
                self.rr[file_name]
        with use_data_context(self.data_context):
            for file_name in self._translations:
                self.tc[file_name]

    # Format translation result
    def _format_tr(self, tr: TranslationResult) -> str:
        return make_inter_wiki_links(self._format_lines(tr.lines))

    def _format_hidden(self, custom: str) -> str:
        return self._HIDDEN_FORMAT[self.lang] % make_inter_wiki_links(custom)

    def _format_detailed(self, custom: str, ingame: str) -> str:
        return self._DETAILED_FORMAT % (custom, ingame)

    def _format_custom_hidden(self, string: str) -> str:
        return "%s (%s)" % (string, _LANG[self.lang]["Hidden"])

    def _format_description_tags(self, text: str, tag_handler: "TagHandler | None" = None) -> str:

        tag_handler = tag_handler or _tag_handler_for(self.rr)
        try:
            text = parse_description_tags(text).handle_tags(tag_handler.tag_handlers)
        except KeyError as e:
            console("An undefined tag was encountered when parsing tags: %s" % e, msg=Msg.error)
            raise
        return text

    def _read_mod_stats(
        self, mod: Row, excluded_stats: Iterable[object] = ()
    ) -> tuple[list[StatId], list[tuple[int, int]]]:
        """Read the populated ``StatN`` pairs of one mod row."""
        stats: list[StatId] = []
        values: list[tuple[int, int]] = []
        columns = mod.parent.table_columns
        for i in constants.MOD_STATS_RANGE:
            if "StatsKey%s" % i in columns:
                k = mod["StatsKey%s" % i]
            elif "Stat%s" % i in columns:
                # PoE 2 renamed the stat reference column from StatsKeyN to StatN.
                k = mod["Stat%s" % i]
            else:
                continue
            if k is None or k in excluded_stats or "Stat%sMin" % i not in columns:
                continue

            value = mod["Stat%sMin" % i], mod["Stat%sMax" % i]
            if value[0] == 0 and value[1] == 0:
                continue

            stats.append(game_id(k))
            values.append(value)
        return stats, values

    def _get_stats(
        self,
        stats: Iterable[StatId] | None = None,
        values: Iterable[TranslationValue] | None = None,
        mod: Row | None = None,
        translation_file: str | None = None,
    ) -> list[str]:
        if translation_file is None:
            if mod is None:
                raise ValueError(
                    "Can not automatically determine translation file if mod is not set"
                )
            else:
                translation_file = get_mod_translation_file(mod, constants)
        stats_list: Sequence[StatId]
        values_list: Sequence[TranslationValue]
        if stats is None or values is None:
            if mod is None:
                raise ValueError("Mod must be set if any of stats or values aren't set")
            else:
                stats_list, values_list = self._read_mod_stats(mod)
        else:
            stats_list = list(stats)
            values_list = list(values)

        if mod is not None:
            values_by_stat = {
                stat: self._fix_sign(value, game_id(mod), stat)
                if isinstance(value, tuple)
                else value
                for stat, value in zip(stats_list, values_list, strict=False)
            }
        else:
            values_by_stat = dict(zip(stats_list, values_list, strict=False))

        result = self.tc[translation_file].get_translation(
            stats_list,
            values_by_stat,
            full_result=True,
            lang=self.lang,
        )
        out: list[str] = []

        def _translation_text(value: TranslationStringFormatResult | None) -> str:
            return value.string if value is not None else ""

        def _values_for(stat_ids: Iterable[StatId]) -> list[TranslationValue]:
            # A translation covers the ids of one translation entry; values the
            # caller did not supply default to 0, like the translation itself.
            return [
                value if (value := values_by_stat.get(stat_id)) is not None else 0
                for stat_id in stat_ids
            ]

        if mod and mod["Domain"] == constants.MOD_DOMAIN.MONSTER:
            default = self.tc["stat_descriptions.csd"].get_translation(
                result.source_ids, result.source_values, full_result=True, lang=self.lang
            )
            temp_ids: list[list[TranslationId]] = []
            temp_trans: list[str] = []

            for tr in default.found:
                for tr2 in result.found:
                    if tr.ids != tr2.ids:
                        continue

                    r1 = _translation_text(
                        tr.get_language(self.lang).format_string(_values_for(tr.ids))
                    )
                    r2 = _translation_text(
                        tr2.get_language(self.lang).format_string(_values_for(tr2.ids))
                    )
                    if r1 and r2 and r1 != r2:
                        temp_trans.append(self._format_detailed(r1, r2))
                    elif r2:
                        temp_trans.append(self._format_hidden(r2))
                    temp_ids.append(tr.ids)

                is_missing = False
                for tid in tr.ids:
                    if tid in result.missing_ids:
                        is_missing = True
                        break

                if not is_missing:
                    continue

                r1 = _translation_text(
                    tr.get_language(self.lang).format_string(_values_for(tr.ids))
                )
                if r1:
                    temp_trans.append(self._format_hidden(r1))
                    temp_ids.append(tr.ids)

                for tid in tr.ids:
                    try:
                        i = result.missing_ids.index(tid)
                    except ValueError:
                        continue
                    del result.missing_ids[i]
                    del result.missing_values[i]

            index = 0
            for tr in result.found:
                try:
                    index = temp_ids.index(tr.ids)
                except ValueError:
                    temp_ids.insert(index, tr.ids)
                    temp_trans.insert(
                        index,
                        make_inter_wiki_links(
                            _translation_text(
                                tr.get_language(self.lang).format_string(_values_for(tr.ids))
                            )
                        ),
                    )
                else:
                    pass

            for line in temp_trans:
                if line:
                    out.append(line)
        else:
            for i, line in enumerate(result.lines):
                if line:
                    # Append "(Hidden)" to custom hidden stats
                    if CUSTOM_HIDDEN in result.markers[i]:
                        line = self._format_custom_hidden(line)

                    out.append(make_inter_wiki_links(line))

        # Warn about missing translations
        if result.missing_ids:
            warnings.warn(
                f"Mod {game_id(mod) if mod is not None else '??'}: Missing translations for ids"
                f" {result.missing_ids} and values {result.missing_values}",
                MissingIdentifierWarning,
            )

        finalout: list[str] = []
        for line in out:
            if "\n" in line:
                # By request differentiate between breaks from the source file
                # and different stats
                finalout.append("<br>".join(line.split("\n")))
            else:
                finalout.append(line)

        return finalout

    _INVERTED_STAT_SIGNS: ClassVar[Mapping[str, int]] = {
        "base_maximum_life": -1,
        "base_maximum_mana": -1,
        "base_maximum_energy_shield": -1,
        "base_cold_damage_resistance_%": -1,
        "base_fire_damage_resistance_%": -1,
        "base_lightning_damage_resistance_%": -1,
        "base_mana_cost_+_with_non_channelling_skills": +1,
        "base_mana_cost_+_with_channelling_skills": +1,
        "base_minimum_endurance_charges": -1,
        "base_minimum_frenzy_charges": -1,
        "base_minimum_power_charges": -1,
    }


class TagHandler:
    """
    Provides tag handlers for use with :func:`parse_description_tags`

    Parameters
    ----------
    tag_handlers : dict[str, callable]
        dictionary containing tags and a callable function for passing to
        :func:`parse_description_tags`
    """

    _IL_FORMAT: ClassVar[str] = "{{il|html=|%s}}"
    _C_FORMAT: ClassVar[str] = "{{c|%s|%s}}"

    # Language should not be necessary as we are checking Words.dat['Text'],
    # while the translated name is in Text2
    UNIQ_FORMATS: ClassVar[dict[str, str]] = {}

    CUSTOM_LINKS: ClassVar[dict[str, str]] = {}

    rr: RelationalReader
    tag_handlers: dict[str, TagHandlerCallable]

    def __init__(self, rr: RelationalReader) -> None:
        """
        Parameters
        ----------
        rr : RelationalReader
            RelationalReader instance to use when looking up whether items are
            'real' for linking purposes
        """
        self.rr = rr
        base_items = self.rr["BaseItemTypes.dat64"]
        if "Name" not in base_items.index:
            base_items.build_index("Name")
        words = self.rr["Words.dat64"]
        if "Text" not in words.index:
            words.build_index("Text")

        self.tag_handlers = {}
        for key, func in self.TAG_HANDLERS.items():
            self.tag_handlers[key] = partial(func, self)

    def _check_link(self, string: str) -> str:
        if string in self.CUSTOM_LINKS:
            return self.CUSTOM_LINKS[string]
        if any(category["Text"] == string for category in self.rr["ItemClassCategories.dat64"]):
            return "[[%s]]" % string
        items = self.rr["BaseItemTypes.dat64"].index["Name"][string]
        if items:
            if len(items) > 1:
                return "[[%s]]" % string
            else:
                string = self._IL_FORMAT % string
        return string

    def _basic_handler(self, hstr, parameter, tid):
        return self._C_FORMAT % (tid, hstr)

    def _default_handler(self, hstr, parameter, tid):
        return self._C_FORMAT % (tid, self._check_link(hstr))

    def _link_handler(self, hstr, parameter, tid):
        return self._C_FORMAT % (tid, "[[%s]]" % hstr)

    def _unique_handler(self, hstr: str, parameter: str) -> str:
        words = self.rr["Words.dat64"].index["Text"][hstr]
        if words and words[0]["Wordlist"] == constants.WORDLISTS.UNIQUE_ITEM:
            # Check whether unique item name clashes with base item name
            items = self.rr["BaseItemTypes.dat64"].index["Name"][hstr]
            if len(items) > 0:
                hstr = "[[%s]]" % hstr
            elif hstr in self.UNIQ_FORMATS:
                hstr = self.UNIQ_FORMATS[hstr] % hstr
            else:
                hstr = self._IL_FORMAT % hstr
        else:
            hstr = self._check_link(hstr)
        return self._C_FORMAT % ("unique", hstr)

    def _currency_handler(self, hstr, parameter):
        if "x " in hstr:
            s = hstr.split("x ", maxsplit=1)
            return self._C_FORMAT % ("currency", "%sx %s" % (s[0], self._check_link(s[1])))
        else:
            return self._default_handler(hstr, parameter, "currency")

    def _pass_through_handler(self, hstr, parameter):
        return hstr

    def _italic_handler(self, hstr, parameter):
        return "''%s''" % hstr

    TAG_HANDLERS: ClassVar[dict[str, Callable[..., str]]] = {
        "normal": partial(_default_handler, tid="normal"),
        "default": partial(_default_handler, tid="default"),
        "augmented": partial(_default_handler, tid="augmented"),
        "enchanted": partial(_default_handler, tid="enchanted"),
        "size": _pass_through_handler,
        "smaller": _pass_through_handler,
        "gemitem": partial(_default_handler, tid="gem"),
        "currencyitem": _currency_handler,
        "whiteitem": partial(_default_handler, tid="white"),
        "magicitem": partial(_default_handler, tid="magic"),
        "rareitem": partial(_default_handler, tid="rare"),
        "uniqueitem": _unique_handler,
        "divination": partial(_default_handler, tid="divination"),
        "corrupted": partial(_link_handler, tid="corrupted"),
        "fractured": partial(_link_handler, tid="fractured"),
        "i": _italic_handler,
        "italic": _italic_handler,
    }


class WikiCondition:
    COPY_KEYS: ClassVar[tuple[str, ...]] = ()
    COPY_MATCH: ClassVar[re.Pattern[str] | None] = None
    COPY_CONDITIONS: ClassVar[dict[str, Callable[..., bool]]] = {}

    NAME: ClassVar[str | NotImplementedType] = NotImplemented
    MATCH: ClassVar[str | None] = None
    INDENT: ClassVar[int] = 33
    ADD_INCLUDE: ClassVar[bool] = False

    data: Mapping[str, object]
    cmdargs: BuilderOptions
    handler: Callable[[str], str]

    def __init__(
        self,
        data: Mapping[str, object],
        cmdargs: BuilderOptions,
        handler: Callable[[str], str] | None = None,
    ) -> None:
        self.data = data
        self.cmdargs = cmdargs
        self.handler = handler if handler is not None else self._handler

    @property
    def template_name(self) -> str:
        """Name of the template this condition maintains; subclasses set ``NAME``."""
        name = self.MATCH or self.NAME
        if not isinstance(name, str):
            raise NotImplementedError(f"{type(self).__name__} does not name a template")
        return name

    def match(self, existing_text: str) -> TemplateMatch | None:
        """Return the matched template without storing state on the renderer."""
        template = find_template(existing_text, self.template_name)
        return template if len(template["texts"]) > 1 else None

    def render(self, template: TemplateMatch | None = None, existing_text: str = "") -> str:
        if template is None:
            return self.handler(self._get_text(self.data))

        data: OrderedDict[str, object] = OrderedDict(self.data)
        previous = template["kwargs"]
        for key in self.COPY_KEYS:
            if key in previous:
                data[key] = previous[key]
        if self.COPY_MATCH:
            for key, value in previous.items():
                if self.COPY_MATCH.match(key):
                    data[key] = value
        for key, condition in self.COPY_CONDITIONS.items():
            if key in previous and condition(previous[key], data.get(key)):
                data[key] = previous[key]

        prefix = ""
        if self.ADD_INCLUDE and "<onlyinclude></onlyinclude>" not in existing_text:
            prefix = "<onlyinclude></onlyinclude>"
        before, *after = template["texts"]
        return self.handler(prefix + before + self._get_text(data) + "".join(after))

    def _handler(self, text: str) -> str:
        return text

    def _get_text(self, data: Mapping[str, object]) -> str:
        return format_result_rows(
            parsed_args=self.cmdargs,
            template_name=self.template_name,
            indent=self.INDENT,
            ordered_dict=data,
        )

    def tagsets_equal(page_value: str, new_value: str):
        return new_value and set(page_value.split(", ")) == set(new_value.split(", "))


def format_result_rows(
    parsed_args: BuilderOptions,
    ordered_dict: Mapping[str, object],
    template_name: str,
    indent: int = DEFAULT_INDENT,
) -> str:
    """
    Formats the given result rows as mediawiki template or module.

    Parameters
    ----------
    parsed_args
        argument parser argument containing the format argument
    ordered_dict : OrderedDict
        OrderedDict instance of the rows to format
    template_name : str
        name of the template
    indent : int
        number of spaces to use for indentation/padding up to the given size

    Returns
    -------
    out : str
        formatted string
    """
    if parsed_args.format == "template":
        return format_template(ordered_dict, template_name, indent)
    if parsed_args.format == "module":
        return format_template_module(ordered_dict)
    raise ValueError('Unknown output format "%s"' % parsed_args.format)


def make_inter_wiki_links(string):
    """Return the text unchanged; PoE 2 links come from ``process_keywords``."""
    return string


def _read_keywords(file_system: FileSystem, specification) -> Table:
    # The keyword renderer only needs one table, not a full relational read.
    path, raw = find_table("KeywordPopups.dat", file_system.get_file, sequel=2)
    dat_file = DatFile("KeywordPopups.dat", specification)
    dat_file.read(file_path_or_raw=raw, x64=table_is_64bit(path))
    reader = dat_file.reader
    if reader is None:
        raise ValueError("KeywordPopups.dat has no parsed reader")
    reader.build_index("Id")
    return reader


@lru_cache(maxsize=1)
def _keywords_for_root(root: str) -> Table:
    return _read_keywords(FileSystem(root), load(version=gameconstants.VERSION.POE2))


def get_keywords_rr() -> Table:
    context = _ACTIVE_DATA_CONTEXT.get()
    if context is not None:
        return context.keywords
    return _keywords_for_root(_get_poe2_data_path(None))


def _link_suffix(display: str, prefix: str) -> str | None:
    """A wiki link can absorb a word ending, but never a possessive or another word."""
    if display.startswith(prefix):
        suffix = display[len(prefix) :]
        if "'" not in suffix and " " not in suffix:
            return suffix
    return None


def _keyword_target(key: str, display: str) -> str | None:
    rule: KeywordLink = _KEYWORD_LINK_MAP.get(key, {})
    if rule.get("no_link"):
        return None
    default = rule.get("default")
    if default and display == default:
        return default

    # Prefer the longest matching spelling. Equal lengths keep declaration order.
    best = default or None
    longest = -1
    for entry in rule.get("links", ()):
        spelling, target = (entry, entry) if isinstance(entry, str) else entry
        if len(spelling) > longest and _link_suffix(display, spelling) is not None:
            best, longest = target, len(spelling)
    if best is not None:
        return best
    records = get_keywords_rr().index["Id"].get(key)
    return records[0]["Term"] if records else key


def _keyword_markup(match: re.Match[str]) -> str:
    key, separator, label = match[1].partition("|")
    display = label if separator else key
    target = _keyword_target(key, display)
    if not target:
        return display
    if not separator:
        return f"[[{target}|{key}]]" if "(" in target else f"[[{key}]]"
    if key == display:
        return f"[[{display}]]"
    if (suffix := _link_suffix(display, target)) is not None:
        return f"[[{target}]]{suffix}"
    return f"[[{target}|{display}]]"


def process_keywords(text: str) -> str:
    """Render client [keyword|label] tags, leaving existing wiki links alone."""
    if "[DNT" in text or "[UNUSED" in text:
        return text
    text = text.replace("\r", "").replace("\n", "<br>")
    return re.sub(r"(?<!\[)\[([^\[\]]+)\](?!\])", _keyword_markup, text)


def visible_name(name: str | None) -> bool:
    """Skip unnamed and disabled rows when selecting named wiki pages."""
    return bool(name and not name.startswith(("[DNT", "[UNUSED")))


def strip_keywords(text: str) -> str:
    return re.sub(r"\[(.+?)\]", lambda match: match[1].split("|", 1)[-1], text)


def _tag_handler_for(rr):
    """Reuse one TagHandler for an immutable RelationalReader."""
    handler = getattr(rr, "_pypoe_tag_handler", None)
    if handler is None:
        handler = TagHandler(rr)
        rr._pypoe_tag_handler = handler
    return handler


def parse_and_handle_description_tags(rr, text):
    """
    Parses and handles description texts

    Parameters
    ----------
    rr : RelationalReader
        RelationalReader instance to pass to TagHandler when parsing
    text : str
        Text which to parse

    Returns
    -------
    str
        Parsed texts with wiki templates/links
    """
    return (
        parse_description_tags(text)
        .handle_tags(_tag_handler_for(rr).tag_handlers)
        .replace("{0}", "#")  # Numerical placeholder
        .replace("\n", "<br>")
        .replace("\r", "")
    )
