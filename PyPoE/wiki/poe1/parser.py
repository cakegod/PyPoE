"""Load PoE 1 data and format tagged text for wiki page builders."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from functools import cached_property
from typing import ClassVar

from PyPoE.export.context import DataContext
from PyPoE.export.options import BuilderOptions
from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats.translations import TranslationResult
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.wiki.description_tags import KEYWORD, DescriptionTags, strip_keywords
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.model import POE1
from PyPoE.wiki.parser_base import WikiParser, get_language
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


class BaseParser(WikiParser):
    schema = POE1
    _constants = constants

    def _source(self, _options: BuilderOptions | None) -> DataContext:
        language = getattr(_options, "language", None) or get_language()
        root = getattr(_options, "data_dir", None) or resolve_data_root(poe2=False)
        return DataContext(str(root), language, getattr(_options, "patch", None), game=self.game)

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
        return make_inter_wiki_links(super()._format_tr(tr))

    @cached_property
    def _tags(self) -> TagHandler:
        return TagHandler(self.rr)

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

    colours: ClassVar[dict[str, str]] = DescriptionTags.colours | {
        "corrupted": "corrupted",
        "fractured": "fractured",
        "brequelmutated": "foulborn",
        "legiondivergent": "vestigial",
    }


def make_inter_wiki_links(string: str) -> str:
    """Add wiki links in languages with known link rules."""
    return link_english(string) if get_language() == "English" else string


def process_keywords(text: str) -> str:
    if "[DNT" in text or "[UNUSED" in text:
        # Don't treat these tags as keywords
        return text

    def replace(match: re.Match[str]) -> str:
        key, _, label = match[1].partition("|")
        return "{{keyword|" + (key if key == label else match[1]) + "}}"

    return KEYWORD.sub(replace, text)
