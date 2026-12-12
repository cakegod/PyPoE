"""Wikitext and field operations common to both wiki exporters."""

import re
from collections import OrderedDict
from collections.abc import Callable, Mapping, MutableMapping, Sequence
from typing import NewType, NotRequired, TypedDict

from mwparserfromhell import parse
from mwparserfromhell.nodes import Tag, Template, Text
from mwparserfromhell.wikicode import Wikicode

from PyPoE.game.formats.dat import DatRecord, IndexResult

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


class ColumnMapping(TypedDict):
    """How one DAT column is copied into a wiki template field.

    ``default`` and ``skip_active`` are only consulted by the copy loops that
    compare a value against a default or restrict a column to active skills.
    """

    template: str
    condition: NotRequired[Callable[..., bool] | None]
    format: NotRequired[Callable[..., object] | None]
    default: NotRequired[object]
    skip_active: NotRequired[bool]


ColumnMap = tuple[tuple[str, ColumnMapping], ...]


def apply_simple_column_map(
    infobox: MutableMapping[str, object],
    column_map: ColumnMap,
    list_object: DatRecord | Sequence[DatRecord],
) -> None:
    """
    Copy over simple fields from the .dat64

    Parameters
    ----------
    infobox: Dictionary in which values should be added
    column_map: Map to apply
    list_object: File to search for keys
    """
    if not isinstance(list_object, (DatRecord, IndexResult)):
        list_object = list_object[0]

    for k, data in column_map:
        try:
            value = list_object[k]
        except KeyError:
            columns = list_object.keys()
            if k in columns:
                raise
            # The 1.0 schema drops columns that this map still lists.
            continue

        condition = data.get("condition")
        if condition is not None and not condition(value):
            continue

        formatter = data.get("format")
        if formatter is not None:
            value = formatter(value)

        infobox[data["template"]] = value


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


def compile_inter_wiki_rules(
    mapping: Mapping[str, Sequence[tuple[str, Mapping[str, object]]]], max_terms: int
) -> dict[str, list[re.Pattern[str]]]:
    out = {}
    for language, _inter_wiki_mapping in mapping.items():
        out[language] = []
        for i in range(0, (len(_inter_wiki_mapping) // max_terms) + 1):
            id = i * max_terms
            out[language].append(
                re.compile(
                    r"(?![^\[]*\]\])\b(?P<text>%s)\b"
                    % "|".join(
                        ["(%s)" % item[0] for item in _inter_wiki_mapping[id : id + max_terms]]
                    ),
                    re.UNICODE | re.IGNORECASE,
                )
            )
    return out
