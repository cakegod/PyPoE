"""Render once at the record boundary. A failed record cannot become an edit."""

from collections.abc import Iterable, Mapping

from PyPoE.export.catalog import RESOURCES
from PyPoE.export.draft import Draft
from PyPoE.wiki.lua_tokens import format_template_module
from PyPoE.wiki.wikitext import format_template


def render(game: int, kind: str, fields: Mapping[str, object], format: str) -> str:
    if format == "module":
        return format_template_module(fields)
    if format != "template":
        msg = f'Unknown output format "{format}"'
        raise ValueError(msg)
    resource = RESOURCES[kind]
    if game == 2 and resource.template == "Item":
        from PyPoE.wiki.poe2.item_infobox import format_item_infobox

        return format_item_infobox(fields)
    return format_template(fields, resource.template, resource.indent[game - 1])


class ExporterResult(list[Draft]):
    def __init__(self, pages: Iterable[Draft] = ()) -> None:
        super().__init__(pages)
        self.skipped: list[tuple[str, str]] = []
        self.failures: list[tuple[str, str]] = []
