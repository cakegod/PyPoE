"""Translate client description tags into links and colours for both wikis."""

import re
from functools import cached_property, partial
from typing import ClassVar

from PyPoE.game.constants.shared import WORDLISTS
from PyPoE.game.formats.dat import RelationalReader
from PyPoE.game.text import TagHandler, parse_description_tags
from PyPoE.support.diagnostics import Msg, console

# Match client keywords, not already-rendered [[wiki links]].
KEYWORD = re.compile(r"(?<!\[)\[([^\[\]]+)\](?!\])")


def strip_keywords(text: str) -> str:
    return KEYWORD.sub(lambda match: match[1].split("|", 1)[-1], text)


class DescriptionTags:
    _ITEM_LINK: ClassVar[str]
    _WORDLIST_COLUMN: ClassVar[str]
    UNIQ_FORMATS: ClassVar[dict[str, str]] = {}
    CUSTOM_LINKS: ClassVar[dict[str, str]] = {}
    colours: ClassVar[dict[str, str]] = {
        **{key: key for key in ("normal", "default", "augmented", "enchanted", "divination")},
        **{key + "item": key for key in ("white", "magic", "rare", "gem")},
        "uniqueitem": "unique",
        "currencyitem": "currency",
    }
    plain: ClassVar[tuple[str, ...]] = ()
    links: ClassVar[tuple[str, ...]] = ()
    italics: ClassVar[tuple[str, ...]] = ()

    def __init__(self, rr: RelationalReader) -> None:
        self.rr = rr
        rr["BaseItemTypes.dat64"].ensure_index("Name")
        rr["Words.dat64"].ensure_index("Text")
        self.tag_handlers: dict[str, TagHandler] = {
            name: partial(self._colour, name) for name in (*self.colours, *self.plain, *self.links)
        }
        self.tag_handlers.update(dict.fromkeys(("size", "smaller"), lambda hstr, parameter: hstr))
        self.tag_handlers.update(dict.fromkeys(self.italics, lambda hstr, parameter: f"''{hstr}''"))

    @cached_property
    def _categories(self) -> set[str]:
        return {row["Text"] for row in self.rr["ItemClassCategories.dat64"]}

    def _link(self, name: str, *, unique: bool = False) -> str:
        items = self.rr["BaseItemTypes.dat64"].index["Name"].get(name)
        if unique:
            words = self.rr["Words.dat64"].index["Text"].get(name)
            if words and words[0][self._WORDLIST_COLUMN] == WORDLISTS.UNIQUE_ITEM:
                # A unique sharing a base item's name needs a plain wiki link.
                return ("[[%s]]" if items else self.UNIQ_FORMATS.get(name, self._ITEM_LINK)) % name
        if name in self.CUSTOM_LINKS:
            return self.CUSTOM_LINKS[name]
        if name in self._categories or (items and len(items) > 1):
            return f"[[{name}]]"
        return self._ITEM_LINK % name if items else name

    def _colour(self, name: str, hstr: str, parameter: str | None) -> str:
        colour = self.colours.get(name, name)
        if name in self.links:
            hstr = f"[[{hstr}]]"
        elif colour == "currency" and "x " in hstr:
            count, item = hstr.split("x ", 1)
            hstr = f"{count}x {self._link(item)}"
        elif name not in self.plain:
            hstr = self._link(hstr, unique=colour == "unique")
        return "{{c|%s|%s}}" % (colour, hstr)

    def render(self, text: str) -> str:
        try:
            return parse_description_tags(text).handle_tags(self.tag_handlers)
        except KeyError as exc:
            console(f"An undefined tag was encountered when parsing tags: {exc}", msg=Msg.error)
            raise
