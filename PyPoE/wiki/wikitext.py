"""Wikitext and field operations common to both wiki exporters."""

from collections import OrderedDict
from collections.abc import Mapping
from hashlib import sha256
from typing import NewType, TypedDict

from mwparserfromhell import parse
from mwparserfromhell.nodes import Tag, Template, Text
from mwparserfromhell.wikicode import Wikicode

WikitextPlaceholder = NewType("WikitextPlaceholder", str)
"""Temporary text that marks a removed template in a parsed page."""


class TemplateMatch(TypedDict):
    texts: list[str]
    args: list[list[str]]
    kwargs: OrderedDict[str, str]


_INCLUDE_TAGS: frozenset[str] = frozenset({"includeonly", "noinclude", "onlyinclude"})


def find_template(wikitext: str, template_name: str) -> TemplateMatch:
    """Split the original page around matching infoboxes and collect their parameters.

    Search the page body and include-tag contents, not comments, literal markup,
    or another template's parameters. Matches are visited in source order; as
    before, the last named parameter with a given name wins across matches.
    """
    code = parse(wikitext)
    placeholder = WikitextPlaceholder("\0pypoe-template:")
    while placeholder in wikitext:
        placeholder = WikitextPlaceholder(placeholder + ":")
    positional: list[list[str]] = []
    named: OrderedDict[str, str] = OrderedDict()

    def separate_matches(body: Wikicode) -> None:
        for index, node in enumerate(body.nodes):
            if isinstance(node, Template) and node.name.matches(template_name):
                for parameter in node.params:
                    value = str(parameter.value).strip(" \n\t")
                    if parameter.showkey:
                        named[str(parameter.name).strip(" \n\t")] = value
                    elif value:
                        positional.append([value])
                body.nodes[index] = Text(placeholder)
            elif isinstance(node, Tag) and not node.self_closing:
                if str(node.tag).casefold() in _INCLUDE_TAGS:
                    separate_matches(node.contents)

    separate_matches(code)
    return {"texts": str(code).split(placeholder), "args": positional, "kwargs": named}


def format_template(
    ordered_dict: Mapping[str, object],
    template_name: str,
    indent: int,
    *,
    parameter_indent: int = 0,
    break_before: set[str] | None = None,
) -> str:
    out = ["{{%s\n" % template_name]
    for k, v in ordered_dict.items():
        if v is not None:
            v = str(v)
            if "{{" not in v and "[[" not in v:
                v = v.replace("|", "{{!}}")
            if break_before and k in break_before:
                out.append("\n")
            key = f"|{k} =" if indent == 0 else f"|{k:<{indent}}="
            space = "" if v.startswith("\n") else " "
            out.append(f"{' ' * parameter_indent}{key}{space}{v}\n")
    out.append("}}")
    return "".join(out)


def content_digest(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()
