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
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping, MutableMapping
from functools import partial
from pathlib import Path
from typing import ClassVar, Protocol, runtime_checkable

from PyPoE.cli.console import Msg, console
from PyPoE.cli.data_paths import resolve_data_root
from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats.dat import RelationalReader
from PyPoE.game.formats.it import ITFileCache
from PyPoE.game.formats.ot import OTFileCache
from PyPoE.game.formats.translations import (
    TranslationFile,
    TranslationFileCache,
    TranslationOptions,
    TranslationResult,
    get_custom_translation_file,
    install_data_dependant_quantifiers,
)
from PyPoE.game.schemas import load
from PyPoE.game.schemas.fields import Specification
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.game.text import parse_description_tags
from PyPoE.wiki.arguments import BuilderOptions
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.parser_base import (
    ParserPrimitives,
    format_result_rows,
    get_game_version,
    get_language,
)
from PyPoE.wiki.poe1.inter_wiki import INTER_WIKI_MAP, INTER_WIKI_RE, MAX_RE
from PyPoE.wiki.selection import Row
from PyPoE.wiki.wikitext import (
    TemplateMatch,
    apply_simple_column_map,
    find_template,
)

__all__ = [
    "BaseParser",
    "TagHandler",
    "WikiCondition",
    "apply_simple_column_map",
    "find_template",
    "format_result_rows",
    "make_inter_wiki_links",
    "process_keywords",
    "strip_keywords",
]


class TagHandlerCallable(Protocol):
    """A bound handler for one description tag."""

    def __call__(self, *, hstr: str, parameter: str | None) -> str: ...


# A tag handler receives the contained string and the tag's parameter.
TagHandlerFunc = TagHandlerCallable


class BaseParser(ParserPrimitives):
    _constants = constants
    _files: ClassVar[list[str]] = []
    _translations: ClassVar[list[str]] = []
    _TC_KWARGS: ClassVar[TranslationOptions] = {}

    specification: Specification
    ot: OTFileCache
    it: ITFileCache
    custom: TranslationFile
    lang: str

    def __init__(
        self,
        base_path: str | os.PathLike[str],
        parsed_args: BuilderOptions | None = None,
    ) -> None:
        self.parsed_args = parsed_args
        # Make sure to load the appropriate version of the specification
        version = getattr(parsed_args, "dat_version", None) or get_game_version()
        self.specification = load(version=version)

        self.base_path = Path(base_path)
        self.file_system = FileSystem(
            root_path=getattr(parsed_args, "data_root", None)
            or str(resolve_data_root(poe2=False, version=version))
        )

        opt = {
            "use_dat_value": False,
            "auto_build_index": True,
            "x64": True,
        }

        # Load rr and translations which will be undoubtedly be needed for
        # parsing
        self.rr = RelationalReader(
            path_or_file_system=self.file_system,
            files=self._files,
            read_options=opt,
            specification=self.specification,
            raise_error_on_missing_relation=False,
            language=get_language(),
        )
        install_data_dependant_quantifiers(self.rr)
        self.tc = TranslationFileCache(path_or_file_system=self.file_system, **self._TC_KWARGS)
        for file_name in self._translations:
            self.tc[file_name]

        self.ot = OTFileCache(
            path_or_file_system=self.file_system,
        )

        self.it = ITFileCache(
            path_or_file_system=self.file_system,
        )

        self.custom = get_custom_translation_file()

        self.lang = get_language()

    # Format translation result
    def _format_tr(self, tr: TranslationResult) -> str:
        return make_inter_wiki_links(self._format_lines(tr.lines))

    def _format_description_tags(self, text: str, tag_handler: TagHandler | None = None) -> str:
        tag_handler = tag_handler or TagHandler(self.rr)
        try:
            text = parse_description_tags(text).handle_tags(tag_handler.tag_handlers)
        except KeyError as e:
            console("An undefined tag was encountered when parsing tags: %s" % e, msg=Msg.error)
            raise
        return text

    def _stat_markup(self, text: str, *, hidden: bool = False, veiled: str | None = None) -> str:
        if veiled is not None:
            text = "{{Veiled|%s|%s}}" % (veiled, text)
        return make_inter_wiki_links(text if hidden else process_keywords(text))

    def _granted_effect(self, mod: Row, result: TranslationResult) -> str | None:
        effects = mod["GrantedEffectsPerLevelKeys"]
        if not effects or not effects[0]:
            return None
        found = {stat for translation in result.found for stat in translation.ids}
        if not any(
            key.startswith("local_display_")
            and key not in found
            and result.source_values[key] == (0, 0)
            for key in result.source_ids
        ):
            return None

        granted = effects[0]["GrantedEffect"]
        skill = game_id(granted)
        link = "{{sl|id=%s}}" % skill
        if granted["IsSupport"]:
            message = "ModGrantsSupportEffectWithLevel"
            if name := granted["SupportName"]:
                link = "{{sl|id=%s|name=%s}}" % (skill, name)
        else:
            message = (
                "ModGrantsEffect" if granted["CannotBeSupported"] else "ModGrantsEffectWithLevel"
            )
        strings = self._index_for("ClientStrings.dat64", "Id")
        return strings[message]["Text"].format(link, effects[0]["Level"])


class TagHandler:
    """
    Provides tag handlers for use with :func:`parse_description_tags`

    Parameters
    ----------
    tag_handlers : dict[str, callable]
        dictionary containing tags and a callable function for passing to
        :func:`parse_description_tags`
    """

    _IL_FORMAT: ClassVar[str] = "{{il|%s|html=}}"
    _IIL_FORMAT: ClassVar[str] = "{{iil|%s}}"
    _C_FORMAT: ClassVar[str] = "{{c|%s|%s}}"

    # Language should not be necessary as we are checking Words.dat['Text'],
    # while the translated name is in Text2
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

    rr: RelationalReader
    tag_handlers: dict[str, TagHandlerFunc]

    def __init__(self, rr: RelationalReader) -> None:
        """
        Parameters
        ----------
        rr : RelationalReader
            RelationalReader instance to use when looking up whether items are
            'real' for linking purposes
        """
        self.rr = rr
        self.rr["BaseItemTypes.dat64"].ensure_index("Name")
        self.rr["Words.dat64"].ensure_index("Text")

        self.tag_handlers = {}
        for key, func in self._HANDLERS.items():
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
                string = self._IIL_FORMAT % string
        return string

    def _basic_handler(self, hstr: str, parameter: str | None, tid: str) -> str:
        return self._C_FORMAT % (tid, hstr)

    def _default_handler(self, hstr: str, parameter: str | None, tid: str) -> str:
        return self._C_FORMAT % (tid, self._check_link(hstr))

    def _unique_handler(self, hstr: str, parameter: str | None) -> str:
        words = self.rr["Words.dat64"].index["Text"][hstr]
        if words and words[0]["WordlistsKey"] == constants.WORDLISTS.UNIQUE_ITEM:
            # Check whether unique item name clashes with base item name
            items = self.rr["BaseItemTypes.dat64"].index["Name"][hstr]
            if len(items) > 0:
                hstr = "[[%s]]" % hstr
            elif hstr in self.UNIQ_FORMATS:
                hstr = self.UNIQ_FORMATS[hstr] % hstr
            else:
                hstr = self._IIL_FORMAT % hstr
        else:
            hstr = self._check_link(hstr)
        return self._C_FORMAT % ("unique", hstr)

    def _currency_handler(self, hstr: str, parameter: str | None) -> str:
        if "x " in hstr:
            s = hstr.split("x ", maxsplit=1)
            return self._C_FORMAT % ("currency", "%sx %s" % (s[0], self._check_link(s[1])))
        else:
            return self._default_handler(hstr, parameter, "currency")

    def _pass_through_handler(self, hstr: str, parameter: str | None) -> str:
        return hstr

    _HANDLERS: ClassVar[Mapping[str, Callable[..., str]]] = {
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
        "corrupted": partial(_default_handler, tid="corrupted"),
        "fractured": partial(_default_handler, tid="fractured"),
        "brequelmutated": partial(_default_handler, tid="foulborn"),
        "legiondivergent": partial(_default_handler, tid="vestigial"),
    }


class WikiCondition:
    COPY_KEYS: tuple[str, ...] = ()
    COPY_MATCH: ClassVar[re.Pattern[str] | None] = None
    COPY_CONDITIONS: ClassVar[dict[str, Callable[..., bool]]] = {}

    NAME: ClassVar[str] = ""
    MATCH: ClassVar[str | None] = None
    INDENT: ClassVar[int] = 33
    ADD_INCLUDE: ClassVar[bool] = False

    data: MutableMapping[str, object]
    cmdargs: BuilderOptions
    handler: Callable[[str], str]
    template_arguments: TemplateMatch | None

    def __init__(
        self,
        data: MutableMapping[str, object],
        cmdargs: BuilderOptions,
        handler: Callable[[str], str] | None = None,
    ) -> None:
        self.data = data
        self.cmdargs = cmdargs
        self.handler = self._handler if handler is None else handler
        self.template_arguments = None

    def __call__(self, *args: object, **kwargs: object) -> str | bool:
        page = kwargs.get("page")

        if page is not None:
            # Abuse this so it can be called as "text" and "condition"
            if self.template_arguments is None:
                self.template_arguments = find_template(_page_text(page), self.MATCH or self.NAME)
                if len(self.template_arguments["texts"]) == 1:
                    self.template_arguments = None
                    return False

                return True

            for k in self.COPY_KEYS:
                try:
                    self.data[k] = self.template_arguments["kwargs"][k]
                except KeyError:
                    pass

            if self.COPY_MATCH:
                for k, v in self.template_arguments["kwargs"].items():
                    if self.COPY_MATCH.match(k):
                        self.data[k] = v

            for k, condition in self.COPY_CONDITIONS.items():
                if k in self.template_arguments["kwargs"] and condition(
                    self.template_arguments["kwargs"][k], self.data.get(k, None)
                ):
                    self.data[k] = self.template_arguments["kwargs"][k]

            prefix = ""
            if self.ADD_INCLUDE and "<onlyinclude></onlyinclude>" not in _page_text(page):
                prefix = "<onlyinclude></onlyinclude>"

            return self.handler(
                prefix
                + self.template_arguments["texts"][0]
                + self._get_text()
                + "".join(self.template_arguments["texts"][1:])
            )
        else:
            return self.handler(self._get_text())

    def _handler(self, text: str) -> str:
        return text

    def _get_text(self) -> str:
        return format_result_rows(
            parsed_args=self.cmdargs,
            template_name=self.NAME,
            indent=self.INDENT,
            ordered_dict=self.data,
        )

    def tagsets_equal(page_value: str, new_value: str) -> bool:
        return bool(new_value) and set(page_value.split(", ")) == set(new_value.split(", "))


@runtime_checkable
class PageText(Protocol):
    """A wiki page that can render its current wikitext."""

    def text(self) -> str: ...


def _page_text(page: object) -> str:
    if not isinstance(page, PageText):
        raise TypeError("Wiki page does not support reading its text")
    return page.text()


def make_inter_wiki_links(string: str) -> str:
    """
    Formats the given string according to the predefined inter wiki formatting
    rules and returns it.

    Parameters
    ----------
    string : str
        String to format

    Returns
    -------
    str
        String formatted with inter wiki links
    """

    language = get_language()
    _inter_wiki = INTER_WIKI_RE.get(language)
    if _inter_wiki is None:
        return string

    mapping = INTER_WIKI_MAP[language]

    for i, regex in enumerate(_inter_wiki):
        out = []
        last_index = 0
        for match in regex.finditer(string):
            text = match.group("text")
            # Offset by 1 to account for text group
            index = match.groups().index(text, 1) - 1
            data = mapping[i * MAX_RE + index][1]
            link = data["link"].format(text=text)  # Replace {text} placeholder in link with text
            out.append(string[last_index : match.start("text")])
            if link == text:
                out.append("[[%s]]" % link)
            else:
                out.append("[[%s|%s]]" % (link, text))

            last_index = match.end("text")

        out.append(string[last_index:])
        string = "".join(out)

    return string


def strip_keywords(text: str) -> str:
    def replace(match: re.Match[str]) -> str:
        content = match.group(1)
        return content.split("|", 1)[-1] if "|" in content else content

    return re.sub(r"(?<!\[)\[([^\[\]]+?)\]", replace, text)


def process_keywords(text: str) -> str:
    if "[DNT" in text or "[UNUSED" in text:
        # Don't treat these tags as keywords
        return text

    def replace(match: re.Match[str]) -> str:
        content = match.group(1)
        if "|" in content:
            key, display = content.split("|", 1)
        else:
            key = content
            display = content
        if key == display:
            return f"{{{{keyword|{key}}}}}"
        return f"{{{{keyword|{key}|{display}}}}}"

    return re.sub(r"(?<!\[)\[([^\[\]]+?)\]", replace, text)
