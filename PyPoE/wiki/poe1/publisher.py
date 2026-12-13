"""Collect PoE 1 export text and its ordered wiki targets."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PyPoE.wiki.poe1.parser import WikiCondition


class ExporterResult(list):
    def add_result(
        self,
        text=None,
        out_file=None,
        wiki_page=None,
        wiki_message="",
        data_pages: list[str] | None = None,
        **extra,
    ):
        data = {
            "text": text,
            "out_file": out_file,
            "wiki_page": wiki_page,
            "wiki_message": wiki_message,
            "data_pages": data_pages,
        }
        data.update(extra)
        self.append(data)

    def add_template(
        self, condition: WikiCondition, *, out_file: str, titles: list[str], wiki_message: str
    ) -> None:
        """Every target must use the same condition that renders the local draft."""
        self.add_result(
            text=condition,
            out_file=out_file,
            wiki_page=[{"page": title, "condition": condition} for title in titles],
            wiki_message=wiki_message,
        )
