"""Load PoE 1 data and format tagged text for wiki page builders."""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping
from functools import partial
from pathlib import Path
from typing import ClassVar

from PyPoE.export.context import DataContext
from PyPoE.export.options import BuilderOptions
from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats.dat import RelationalReader
from PyPoE.game.formats.it import ITFileCache
from PyPoE.game.formats.ot import OTFileCache
from PyPoE.game.formats.translations import (
    TranslationFile,
    TranslationResult,
)
from PyPoE.game.schemas.fields import Specification
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.game.text import parse_description_tags
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.description_tags import DescriptionTags
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.parser_base import (
    ParserPrimitives,
    get_language,
)
from PyPoE.wiki.poe1.inter_wiki import link_english
from PyPoE.wiki.selection import Row
from PyPoE.wiki.wikitext import find_template

__all__ = [
    "BaseParser",
    "TagHandler",
    "find_template",
    "make_inter_wiki_links",
    "process_keywords",
    "strip_keywords",
]


def skill_icon_name(active: Row) -> str:
    """Transfigured skills reuse their base name only when the artwork matches."""
    base = active["TransfigureBase"]
    if base and active["Icon_DDSFile"] == base["Icon_DDSFile"]:
        return base["DisplayedName"]
    return active["DisplayedName"]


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
        *,
        context: DataContext | None = None,
    ) -> None:
        self.parsed_args = parsed_args
        self.base_path = Path(base_path)
        if context is None:
            root = getattr(parsed_args, "data_dir", None) or resolve_data_root(poe2=False)
            language = getattr(parsed_args, "language", None) or get_language()
            context = DataContext(str(root), language, getattr(parsed_args, "patch", None), game=1)
        elif context.game != 1:
            raise ValueError("PoE 1 exporter requires a PoE 1 source")
        self._bind(context)

    def _export_skill_icon(
        self, active: Row, parsed_args: BuilderOptions, *, fallback: Callable[[], str]
    ) -> tuple[str, str]:
        name, icon_name = active["DisplayedName"], skill_icon_name(active)
        icon = active["Icon_DDSFile"]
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
