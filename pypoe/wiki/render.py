"""Render one wiki record from its fields."""

lazy from collections.abc import Mapping

from pypoe.export.catalog import RESOURCES
from pypoe.wiki.item_infobox import format_item_infobox
from pypoe.wiki.lua_tokens import format_template_module
from pypoe.wiki.wikitext import format_template

_POE2 = 2


def render(game: int, kind: str, fields: Mapping[str, object], output_format: str) -> str:
    if output_format == "module":
        return format_template_module(fields)
    if output_format != "template":
        raise ValueError(f'Unknown output format "{output_format}"')
    resource = RESOURCES[kind]
    if game == _POE2 and resource.template == "Item":
        return format_item_infobox(fields)
    return format_template(fields, resource.template, resource.indent[game - 1])
