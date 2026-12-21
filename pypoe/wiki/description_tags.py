"""Translate client description tags into links and colours for both wikis."""

import re
from collections.abc import Mapping
from functools import cached_property, partial
from typing import ClassVar

from pypoe.game.constants.shared import WORDLISTS
from pypoe.game.formats.dat import DatRecord, RelationalReader
from pypoe.game.text import TagHandler, parse_description_tags
from pypoe.support.diagnostics import Msg, console


def _plain_tag(*, hstr: str, **_: object) -> str:
    return hstr


def _italic_tag(*, hstr: str, **_: object) -> str:
    return f"''{hstr}''"


# Literal opener skips plain text; capture the full payload, the key, then an optional label.
KEYWORD = re.compile(r"\[(?<!\[\[)((?=[^\[\]])([^|\[\]]*)(?:\|([^\[\]]*))?)\](?!\])")


def strip_keywords(text: str) -> str:
    return KEYWORD.sub(lambda match: match[2] if match[3] is None else match[3], text)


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

    rr: RelationalReader

    def __init__(self, rr: RelationalReader) -> None:
        self.rr = rr
        rr["BaseItemTypes.dat64"].ensure_index("Name")
        rr["Words.dat64"].ensure_index("Text")
        self.tag_handlers: dict[str, TagHandler] = {
            name: partial(self._colour, name) for name in (*self.colours, *self.plain, *self.links)
        }
        self.tag_handlers.update(dict.fromkeys(("size", "smaller"), _plain_tag))
        self.tag_handlers.update(dict.fromkeys(self.italics, _italic_tag))

    @cached_property
    def _categories(self) -> set[str]:
        categories: set[str] = set()
        for row in self.rr["ItemClassCategories.dat64"]:
            value = row["Text"]
            if isinstance(value, str):
                categories.add(value)
        return categories

    def _link(self, name: str, *, unique: bool = False) -> str:
        items = self.rr["BaseItemTypes.dat64"].index["Name"].get(name)
        if unique:
            words = self.rr["Words.dat64"].index["Text"].get(name)
            first = next(iter(words), None) if bool(words) else None
            if isinstance(first, (Mapping, DatRecord)):
                word = first.get(self._WORDLIST_COLUMN)
            else:
                word = None
            if word == WORDLISTS.UNIQUE_ITEM:
                # A unique sharing a base item's name needs a plain wiki link.
                return (
                    "[[%s]]" if bool(items) else self.UNIQ_FORMATS.get(name, self._ITEM_LINK)
                ) % name
        if name in self.CUSTOM_LINKS:
            return self.CUSTOM_LINKS[name]
        if name in self._categories or (bool(items) and len(items) > 1):
            return f"[[{name}]]"
        return self._ITEM_LINK % name if bool(items) else name

    def _colour(self, name: str, *, hstr: str, **_: object) -> str:
        colour = self.colours.get(name, name)
        if name in self.links:
            hstr = f"[[{hstr}]]"
        elif colour == "currency" and "x " in hstr:
            count, item = hstr.split("x ", 1)
            hstr = f"{count}x {self._link(item)}"
        elif name not in self.plain:
            hstr = self._link(hstr, unique=colour == "unique")
        return f"{{{{c|{colour}|{hstr}}}}}"

    def render(self, text: str) -> str:
        try:
            return parse_description_tags(text).handle_tags(self.tag_handlers)
        except KeyError as exc:
            console(f"An undefined tag was encountered when parsing tags: {exc}", msg=Msg.error)
            raise
