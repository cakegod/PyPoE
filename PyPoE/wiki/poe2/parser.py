"""Share PoE 2 data and keyword translations across builders in one export."""

import os
import re
from collections.abc import Callable, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cached_property, lru_cache, partial
from pathlib import Path
from types import NotImplementedType
from typing import ClassVar

from PyPoE.game.constants import poe2 as constants
from PyPoE.game.formats.dat import DatFile, RelationalReader, RelationColumns, Table
from PyPoE.game.formats.identity import Language
from PyPoE.game.formats.it import ITFileCache
from PyPoE.game.formats.ot import OTFileCache
from PyPoE.game.formats.table_paths import find_table, table_is_64bit
from PyPoE.game.formats.translation_quantifiers import install_data_dependant_quantifiers
from PyPoE.game.formats.translations import (
    TranslationFileCache,
    TranslationResult,
    get_custom_translation_file,
    use_translation_quantifiers,
)
from PyPoE.game.schemas import load_for_poe2_patch
from PyPoE.game.source.builds import PatchVersion
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.game.source.manifest import poe2_build
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.game.text import parse_description_tags
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.arguments import BuilderOptions
from PyPoE.wiki.description_tags import DescriptionTags
from PyPoE.wiki.parser_base import ParserPrimitives, format_result_rows, get_language, wiki_reader
from PyPoE.wiki.poe2.keyword_links import KEYWORD_LINKS as _KEYWORD_LINK_MAP
from PyPoE.wiki.poe2.keyword_links import KeywordLink as KeywordLink

_ACTIVE_DATA_CONTEXT = ContextVar("poe2_export_data", default=None)

__all__ = [
    "BaseParser",
    "TagHandler",
    "WikiCondition",
    "format_result_rows",
    "parse_and_handle_description_tags",
    "process_keywords",
    "strip_keywords",
]


LanguageKey = str
"""Language name used as the key of per-language lookup tables."""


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


class DataContext:
    """Game data owned by one export invocation, loaded only when needed."""

    def __init__(
        self, base_path: str, language: Language, patch: PatchVersion | str | None = None
    ) -> None:
        self.base_path = base_path
        self.language = language
        self.patch = PatchVersion(patch) if isinstance(patch, str) else patch
        self._translations = {}

    @cached_property
    def specification(self):
        return load_for_poe2_patch(poe2_build(Path(self.base_path), self.patch))

    @cached_property
    def file_system(self):
        return FileSystem(root_path=self.base_path, sparse_lookup=True)

    @cached_property
    def rr(self):
        return self.relational_reader()

    def relational_reader(
        self,
        *,
        relation_columns: RelationColumns | None = None,
    ) -> RelationalReader:
        return wiki_reader(self.file_system, self.specification, self.language, relation_columns)

    @cached_property
    def quantifiers(self):
        overrides = {}
        with use_translation_quantifiers(overrides):
            install_data_dependant_quantifiers(self.rr)
        return overrides

    def translation_cache(
        self, *, language: str | None = None, merge_with_custom_file: bool = False
    ) -> TranslationFileCache:
        language = language or self.language
        key = (language, merge_with_custom_file)
        if key not in self._translations:
            self._translations[key] = TranslationFileCache(
                path_or_file_system=self.file_system,
                sequel=2,
                language=language,
                share_includes=True,
                merge_with_custom_file=merge_with_custom_file,
            )
        return self._translations[key]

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
    _constants = constants
    _RELATION_COLUMNS: ClassVar[RelationColumns | None] = None
    _index_on_demand: ClassVar[bool] = False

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
            language = getattr(parsed_args, "language", None) or get_language()
            shared = DataContext(root, language, getattr(parsed_args, "patch", None))
            # Never change the indexing policy of a caller's shared batch reader.
            if self._index_on_demand:
                shared.rr.read_options["auto_build_index"] = False
        self.data_context: DataContext = shared
        self.lang: LanguageKey = self.data_context.language
        self.specification = self.data_context.specification
        self.file_system: FileSystem = self.data_context.file_system
        self.rr: RelationalReader = (
            self.data_context.rr
            if self._RELATION_COLUMNS is None
            else self.data_context.relational_reader(relation_columns=self._RELATION_COLUMNS)
        )
        self.tc = self.data_context.translation_cache(
            merge_with_custom_file=self._merge_custom_translations
        )
        self.ot: OTFileCache = self.data_context.ot
        self.it: ITFileCache = self.data_context.it
        self.custom = self.data_context.custom

    def _mod_skill_index(self, table: str):
        # Older and partial clients can lack these auxiliary tables.
        try:
            links = self.rr[table]
        except (FileNotFoundError, KeyError):
            return {}
        links.ensure_index("Mod")
        return links.index["Mod"]

    @cached_property
    def _character_skills(self):
        return self._mod_skill_index("CharacterSkillDisplayMods.dat64")

    def _format_tr(self, tr: TranslationResult) -> str:
        return self._format_lines(tr.lines)

    def _format_description_tags(self, text: str, tag_handler: "TagHandler | None" = None) -> str:

        tag_handler = tag_handler or _tag_handler_for(self.rr)
        try:
            text = parse_description_tags(text).handle_tags(tag_handler.tag_handlers)
        except KeyError as e:
            console("An undefined tag was encountered when parsing tags: %s" % e, msg=Msg.error)
            raise
        return text


class TagHandler(DescriptionTags):
    _ITEM_LINK = "{{il|html=|%s}}"
    _WORDLIST_COLUMN = "Wordlist"
    UNIQ_FORMATS: ClassVar[dict[str, str]] = {}

    CUSTOM_LINKS: ClassVar[dict[str, str]] = {}

    def __init__(self, rr: RelationalReader) -> None:
        super().__init__(rr, self.TAG_HANDLERS)

    def _link_handler(self, hstr, parameter, tid):
        return self._C_FORMAT % (tid, "[[%s]]" % hstr)

    def _italic_handler(self, hstr, parameter):
        return "''%s''" % hstr

    TAG_HANDLERS: ClassVar[dict[str, Callable[..., str]]] = {
        **DescriptionTags.common_handlers(),
        "corrupted": partial(_link_handler, tid="corrupted"),
        "fractured": partial(_link_handler, tid="fractured"),
        "i": _italic_handler,
        "italic": _italic_handler,
    }


class WikiCondition:
    NAME: ClassVar[str | NotImplementedType] = NotImplemented
    INDENT: ClassVar[int] = 33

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
        if not isinstance(self.NAME, str):
            raise NotImplementedError(f"{type(self).__name__} does not name a template")
        return self.NAME

    def render(self) -> str:
        return self.handler(self._get_text(self.data))

    def _handler(self, text: str) -> str:
        return text

    def _get_text(self, data: Mapping[str, object]) -> str:
        return format_result_rows(
            parsed_args=self.cmdargs,
            template_name=self.template_name,
            indent=self.INDENT,
            ordered_dict=data,
        )


def _read_keywords(file_system: FileSystem, specification) -> Table:
    # The keyword renderer only needs one table, not a full relational read.
    path, raw = find_table("KeywordPopups.dat", file_system.get_file, sequel=2)
    dat_file = DatFile("KeywordPopups.dat", specification)
    dat_file.read(file_path_or_raw=raw, x64=table_is_64bit(path), use_dat_value=False)
    reader = dat_file.reader
    if reader is None:
        raise ValueError("KeywordPopups.dat has no parsed reader")
    reader.ensure_index("Id")
    return reader


@lru_cache(maxsize=1)
def _keywords_for_root(root: str) -> Table:
    return DataContext(root, Language("English")).keywords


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
