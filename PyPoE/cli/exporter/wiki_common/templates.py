"""Shared MediaWiki template rendering and preservation of hand-edited fields."""

import re
from collections import OrderedDict
from dataclasses import dataclass
from typing import Callable, ClassVar

import mwparserfromhell

from PyPoE.poe.file.dat import DatRecord, IndexResult

DEFAULT_INDENT = 32


@dataclass(frozen=True)
class WikiTemplate:
    """Render a fresh page or merge an existing template without mutating export data."""

    data: dict
    format: str = "template"

    COPY_KEYS = ()
    COPY_MATCH = None
    COPY_CONDITIONS: ClassVar[dict[str, Callable[[str, str], bool]]] = {}
    NAME = NotImplemented
    MATCH = None
    INDENT = 33
    ADD_INCLUDE = False

    def _find(self, source):
        code = mwparserfromhell.parse(source)
        name = self.MATCH or re.escape(self.NAME)
        for template in code.ifilter_templates():
            if re.fullmatch(name, template.name.strip()):
                return code, template
        return None

    def render(self, source: str | None = None) -> str | None:
        """Replace just the matching template, keeping surrounding wikitext intact."""
        if source is None:
            return self._get_text()
        match = self._find(source)
        return self._merge(source, match) if match else None

    def _merge(self, source, match):
        code, template = match
        data = self.data.copy()
        existing = _named_parameters(template)
        for key in self.COPY_KEYS:
            if key in existing:
                data[key] = existing[key]
        if self.COPY_MATCH:
            data.update((k, v) for k, v in existing.items() if self.COPY_MATCH.match(k))
        for key, condition in self.COPY_CONDITIONS.items():
            if key in existing and condition(existing[key], data.get(key)):
                data[key] = existing[key]

        code.replace(template, self._get_text(data))
        prefix = "<onlyinclude></onlyinclude>"
        return (prefix if self.ADD_INCLUDE and prefix not in source else "") + str(code)

    def _get_text(self, data=None):
        return _format_rows(
            self.format, self.data if data is None else data, self.NAME, self.INDENT
        )

    @staticmethod
    def tagsets_equal(page_value: str, new_value: str):
        return new_value and set(page_value.split(", ")) == set(new_value.split(", "))


class WikiCondition(WikiTemplate):
    """Compatibility for extensions using the old predicate-then-render API."""

    def __init__(self, data, cmdargs, handler=None):
        super().__init__(data, cmdargs.format)
        self.cmdargs = cmdargs
        self.handler = handler or self._handler
        self.template_arguments = None

    def _handler(self, text):
        return text

    def render(self, source=None):
        text = super().render(source)
        return self.handler(text) if text is not None else None

    def __call__(self, *args, page=None, **kwargs):
        if page is None:
            return self.render()
        if self.template_arguments is None:
            self.template_arguments = self._find(page.text())
            return self.template_arguments is not None
        template = self.template_arguments
        self.template_arguments = None
        return self.handler(self._merge(page.text(), template))


def format_result_rows(parsed_args, ordered_dict, template_name, indent=DEFAULT_INDENT):
    """Format a template or module from the legacy argparse interface."""
    return _format_rows(parsed_args.format, ordered_dict, template_name, indent)


def _format_rows(output_format, ordered_dict, template_name, indent):
    if output_format == "template":
        out = ["{{%s\n" % template_name]
        for k, v in ordered_dict.items():
            if v is not None:
                v = str(v)
                if "{{" not in v and "[[" not in v:
                    v = v.replace("|", "{{!}}")
                out.append(("|{0: <%s}= {1}\n" % indent).format(k, v))
        out.append("}}")
    elif output_format == "module":
        ordered_dict = {**ordered_dict, "debug_id": 1}
        out = ["{"]
        for k, v in ordered_dict.items():
            if v is not None:
                out.append('{0} = "{1}", '.format(k, v))
        out[-1] = out[-1].strip(", ")
        out.append("}")
    else:
        raise ValueError(f"Unknown output format: {output_format}")
    return "".join(out)


def _named_parameters(template):
    return OrderedDict(
        (param.name.strip(), param.value.strip()) for param in template.params if param.showkey
    )


def find_template(wikitext, template_name):
    """Expose the historical split-text API using the same MediaWiki parser."""
    texts = []
    args = []
    kwargs = OrderedDict()
    remaining = wikitext
    for template in mwparserfromhell.parse(wikitext).ifilter_templates():
        if not re.fullmatch(template_name, template.name.strip()):
            continue
        before, separator, after = remaining.partition(str(template))
        if separator:
            texts.append(before)
            remaining = after
            args.extend([param.value.strip()] for param in template.params if not param.showkey)
            kwargs.update(_named_parameters(template))
    return {"texts": [*texts, remaining], "args": args, "kwargs": kwargs}


def apply_simple_column_map(
    infobox, column_map: tuple[tuple[str, dict], ...], list_object: DatRecord | list[DatRecord]
):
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
        value = list_object[k]

        if data.get("condition") and not data["condition"](value):
            continue

        if data.get("format"):
            value = data["format"](value)

        infobox[data["template"]] = value
