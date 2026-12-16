"""Load PoE 1 data and format tagged text for wiki page builders."""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping, MutableMapping
from functools import partial
from pathlib import Path
from typing import ClassVar, Protocol, runtime_checkable

from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats.dat import RelationalReader
from PyPoE.game.formats.it import ITFileCache
from PyPoE.game.formats.ot import OTFileCache
from PyPoE.game.formats.translation_quantifiers import install_data_dependant_quantifiers
from PyPoE.game.formats.translations import (
    TranslationFile,
    TranslationFileCache,
    TranslationResult,
    get_custom_translation_file,
)
from PyPoE.game.schemas import load
from PyPoE.game.schemas.fields import Specification
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.game.text import parse_description_tags
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.arguments import BuilderOptions
from PyPoE.wiki.description_tags import DescriptionTags
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.parser_base import (
    ParserPrimitives,
    format_result_rows,
    get_language,
    wiki_reader,
)
from PyPoE.wiki.poe1.inter_wiki import link_english
from PyPoE.wiki.selection import Row
from PyPoE.wiki.wikitext import TemplateMatch, find_template

__all__ = [
    "BaseParser",
    "TagHandler",
    "WikiCondition",
    "find_template",
    "format_result_rows",
    "make_inter_wiki_links",
    "process_keywords",
    "strip_keywords",
]


class BaseParser(ParserPrimitives):
    _constants = constants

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
        self.specification = load()
        self.base_path = Path(base_path)
        root = getattr(parsed_args, "data_root", None) or resolve_data_root(poe2=False)
        self.file_system = FileSystem(root_path=str(root), sparse_lookup=True)
        self.lang = get_language()
        self.rr = wiki_reader(self.file_system, self.specification, self.lang)
        install_data_dependant_quantifiers(self.rr)
        self.tc = TranslationFileCache(
            path_or_file_system=self.file_system,
            language=self.lang,
            share_includes=True,
            merge_with_custom_file=self._merge_custom_translations,
        )
        self.ot = OTFileCache(path_or_file_system=self.file_system)
        self.it = ITFileCache(path_or_file_system=self.file_system)
        self.custom = get_custom_translation_file()

    def _export_skill_icon(
        self, active: Row, parsed_args: BuilderOptions, *, fallback: Callable[[], str]
    ) -> tuple[str, str]:
        """Transfigured skills reuse their base name only when the artwork matches."""
        name = active["DisplayedName"]
        base = active["TransfigureBase"]
        base_name = base["DisplayedName"] if base else name
        icon = active["Icon_DDSFile"]
        icon_name = base_name if base and icon == base["Icon_DDSFile"] else name
        if parsed_args.store_images and icon:
            self._write_dds(
                data=self.file_system.get_file(icon),
                out_path=os.path.join(self._img_path, f"{icon_name or fallback()} skill icon.dds"),
                parsed_args=parsed_args,
            )
        return name, icon_name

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
        found = {stat for match in result.matches for stat in match.translation.ids}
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


class TagHandler(DescriptionTags):
    _ITEM_LINK = "{{iil|%s}}"
    _WORDLIST_COLUMN = "WordlistsKey"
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

    def __init__(self, rr: RelationalReader) -> None:
        super().__init__(rr, self._HANDLERS)

    _HANDLERS: ClassVar[Mapping[str, Callable[..., str]]] = {
        **DescriptionTags.common_handlers(),
        "corrupted": partial(DescriptionTags._default_handler, tid="corrupted"),
        "fractured": partial(DescriptionTags._default_handler, tid="fractured"),
        "brequelmutated": partial(DescriptionTags._default_handler, tid="foulborn"),
        "legiondivergent": partial(DescriptionTags._default_handler, tid="vestigial"),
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
    """Add wiki links in languages with known link rules."""
    return link_english(string) if get_language() == "English" else string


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
