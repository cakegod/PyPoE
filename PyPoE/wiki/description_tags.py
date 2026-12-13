"""Translate client description tags into links and colours for both wikis."""

from collections.abc import Callable, Mapping
from functools import partial
from typing import ClassVar

from PyPoE.game.constants.shared import WORDLISTS
from PyPoE.game.formats.dat import RelationalReader
from PyPoE.game.text import TagHandler


class DescriptionTags:
    _ITEM_LINK: ClassVar[str]
    _WORDLIST_COLUMN: ClassVar[str]
    _C_FORMAT: ClassVar[str] = "{{c|%s|%s}}"
    UNIQ_FORMATS: ClassVar[dict[str, str]]
    CUSTOM_LINKS: ClassVar[dict[str, str]]

    def __init__(self, rr: RelationalReader, handlers: Mapping[str, Callable[..., str]]) -> None:
        self.rr = rr
        rr["BaseItemTypes.dat64"].ensure_index("Name")
        rr["Words.dat64"].ensure_index("Text")
        self.tag_handlers: dict[str, TagHandler] = {
            key: partial(func, self) for key, func in handlers.items()
        }

    def _check_link(self, string: str) -> str:
        if string in self.CUSTOM_LINKS:
            return self.CUSTOM_LINKS[string]
        if any(category["Text"] == string for category in self.rr["ItemClassCategories.dat64"]):
            return "[[%s]]" % string
        items = self.rr["BaseItemTypes.dat64"].index["Name"][string]
        if not items:
            return string
        return ("[[%s]]" if len(items) > 1 else self._ITEM_LINK) % string

    def _basic_handler(self, hstr: str, parameter: str | None, tid: str) -> str:
        return self._C_FORMAT % (tid, hstr)

    def _default_handler(self, hstr: str, parameter: str | None, tid: str) -> str:
        return self._C_FORMAT % (tid, self._check_link(hstr))

    def _unique_handler(self, hstr: str, parameter: str | None) -> str:
        words = self.rr["Words.dat64"].index["Text"][hstr]
        if words and words[0][self._WORDLIST_COLUMN] == WORDLISTS.UNIQUE_ITEM:
            # A unique sharing a base item's name needs a plain wiki link.
            items = self.rr["BaseItemTypes.dat64"].index["Name"][hstr]
            link = "[[%s]]" if len(items) > 0 else self.UNIQ_FORMATS.get(hstr, self._ITEM_LINK)
            hstr = link % hstr
        else:
            hstr = self._check_link(hstr)
        return self._C_FORMAT % ("unique", hstr)

    def _currency_handler(self, hstr: str, parameter: str | None) -> str:
        if "x " not in hstr:
            return self._default_handler(hstr, parameter, "currency")
        count, name = hstr.split("x ", maxsplit=1)
        return self._C_FORMAT % ("currency", "%sx %s" % (count, self._check_link(name)))

    def _pass_through_handler(self, hstr: str, parameter: str | None) -> str:
        return hstr

    @classmethod
    def common_handlers(cls) -> dict[str, Callable[..., str]]:
        """Build independent dispatch tables so wiki-specific overrides stay local."""
        return {
            "normal": partial(cls._default_handler, tid="normal"),
            "default": partial(cls._default_handler, tid="default"),
            "augmented": partial(cls._default_handler, tid="augmented"),
            "enchanted": partial(cls._default_handler, tid="enchanted"),
            "size": cls._pass_through_handler,
            "smaller": cls._pass_through_handler,
            "gemitem": partial(cls._default_handler, tid="gem"),
            "currencyitem": cls._currency_handler,
            "whiteitem": partial(cls._default_handler, tid="white"),
            "magicitem": partial(cls._default_handler, tid="magic"),
            "rareitem": partial(cls._default_handler, tid="rare"),
            "uniqueitem": cls._unique_handler,
            "divination": partial(cls._default_handler, tid="divination"),
        }
