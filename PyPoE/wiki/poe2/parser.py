"""Share PoE 2 data and keyword translations across builders in one export."""

import os
import re
from functools import cached_property

from PyPoE.export import context as export_context
from PyPoE.export.options import BuilderOptions
from PyPoE.game.constants import poe2 as constants
from PyPoE.game.formats.dat import Table
from PyPoE.game.formats.identity import Language
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.game.text import parse_description_tags
from PyPoE.support.diagnostics import console
from PyPoE.wiki.description_tags import KEYWORD, DescriptionTags, strip_keywords
from PyPoE.wiki.model import POE2
from PyPoE.wiki.parser_base import WikiParser, get_language
from PyPoE.wiki.poe2.keyword_links import KEYWORD_LINKS as _KEYWORD_LINK_MAP
from PyPoE.wiki.poe2.keyword_links import KeywordLink as KeywordLink

__all__ = [
    "BaseParser",
    "TagHandler",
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


class BaseParser(WikiParser):
    schema = POE2
    _constants = constants

    def _source(self, options):
        language = getattr(options, "language", None) or get_language()
        root = _get_poe2_data_path(self.base_path, options)
        if options is not None:
            console(f"PoE 2 data: {root}")
        return export_context.DataContext(root, language, getattr(options, "patch", None))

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

    @property
    def _tags(self):
        return _tag_handler_for(self.rr)


class TagHandler(DescriptionTags):
    _ITEM_LINK = "{{il|html=|%s}}"
    _WORDLIST_COLUMN = "Wordlist"
    links = ("corrupted", "fractured")
    italics = ("i", "italic")


def get_keywords_rr() -> Table:
    context = export_context.active_data()
    if context is not None:
        return context.keywords
    return export_context.DataContext(_get_poe2_data_path(None), Language("English")).keywords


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
    return KEYWORD.sub(_keyword_markup, text)


def visible_name(name: str | None) -> bool:
    """Skip unnamed and disabled rows when selecting named wiki pages."""
    return bool(name and not name.startswith(("[DNT", "[UNUSED")))


def _tag_handler_for(rr):
    """Reuse one TagHandler for an immutable RelationalReader."""
    handler = getattr(rr, "_pypoe_tag_handler", None)
    if handler is None:
        handler = TagHandler(rr)
        rr._pypoe_tag_handler = handler
    return handler


def parse_and_handle_description_tags(rr, text):
    return (
        parse_description_tags(text)
        .handle_tags(_tag_handler_for(rr).tag_handlers)
        .replace("{0}", "#")  # Numerical placeholder
        .replace("\n", "<br>")
        .replace("\r", "")
    )
