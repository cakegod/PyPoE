"""Shared base for the PoE 2 item parser and its component mixins."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pypoe.wiki.items import ItemBuilder

if TYPE_CHECKING:
    from pypoe.export.draft import ItemHelp


class ItemParserBase(ItemBuilder):
    """Item builder base that owns shared item issue handling."""

    _item_help: ItemHelp

    def _item_issue(self, reason: str) -> None:
        if self.page_issues is None:
            raise ValueError(reason)
        self.page_issues.append(reason)
