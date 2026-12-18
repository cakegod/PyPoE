"""Merge generated template arguments without reserializing an editor's article."""

from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache

from mwparserfromhell import parse, parser
from mwparserfromhell.nodes import Template
from mwparserfromhell.nodes.extras import Parameter
from mwparserfromhell.parser import tokens
from mwparserfromhell.wikicode import Wikicode

# Presentation-only aliases that editors occasionally duplicate. MediaWiki
# renders the last value, and an item edit collapses the stale copy.
_REPEATABLE_PARAMS = {"Item": frozenset({"inventory_icon"})}


@dataclass(slots=True)
class ArticleTemplate:
    code: Wikicode
    template: Template
    params: dict[str, Parameter]

    @classmethod
    def read(cls, text: str, name: str = "Item") -> "ArticleTemplate":
        code = parse(text)
        nodes = [
            node
            for node in code.filter_templates()
            if node.name.matches((name, f"Template:{name}"))
        ]
        if len(nodes) != 1 or not any(node is nodes[0] for node in code.nodes):
            msg = f"Expected exactly one top-level {name} template"
            raise ValueError(msg)
        repeatable = _REPEATABLE_PARAMS.get(name, frozenset())
        params = {}
        for param in nodes[0].params:
            key = str(param.name).strip()
            if not param.showkey or not key or (key in params and key not in repeatable):
                msg = f"Ambiguous {name} parameter {key!r}"
                raise ValueError(msg)
            params[key] = param
        return cls(code, nodes[0], params)

    @classmethod
    def generated(cls, text: str, name: str = "Item") -> "ArticleTemplate":
        """An export owns exactly one infobox. Surrounding text belongs to the article."""
        block = cls.read(text, name)
        if str(block.template) != text.strip():
            msg = "Generated page is not a single infobox"
            raise ValueError(msg)
        return block

    @property
    def fields(self) -> dict[str, str]:
        return {key: str(param.value).strip() for key, param in self.params.items()}

    def merge(self, source: "ArticleTemplate", owned: set[str], *, regroup: bool = False) -> str:
        """Replace one complete group, including stale keys, in generated order."""
        before, after = self.fields, source.fields
        changed = {key for key in owned if before.get(key) != after.get(key)}
        if not changed:
            return str(self.code)
        for key in changed & self.params.keys():
            value = self.params[key].value
            if not value.filter_comments():
                continue
            # A commented-out parameter on the following line belongs to the
            # preceding value in the syntax tree. Leave the entire node intact
            # only if the generated value already matches exactly.
            if not regroup and after.get(key):
                content = before[key]
                for comment in reversed(value.filter_comments(recursive=False)):
                    content = content.removesuffix(str(comment)).rstrip()
                if content == after[key]:
                    changed.remove(key)
                    continue
            msg = f"Field {key} contains an editor comment"
            raise ValueError(msg)
        if not regroup:
            for key in changed & self.params.keys() & source.params.keys():
                replace_value(self.params[key], after[key])
            self.template.params[:] = [
                param for key, param in self.params.items() if key not in owned or key in after
            ] + [
                param for key, param in source.params.items() if key in owned and key not in before
            ]
            return str(self.code)
        group = [param for key, param in source.params.items() if key in owned]
        kept = []
        for key, param in self.params.items():
            if key not in owned:
                kept.append(param)
            elif group:
                kept.extend(group)
                group = []
        self.template.params[:] = kept + group
        return str(self.code)


def replace_value(param: Parameter, value: str) -> None:
    original = str(param.value)
    leading = original[: len(original) - len(original.lstrip())]
    trailing = original[len(original.rstrip()) :] if original.strip() else ""
    param.value = leading + value + trailing


def article_fields(text: str) -> dict[str, str]:
    return ArticleTemplate.read(text).fields


def _named_fields(text: str, name: str, generated: bool) -> dict[str, str] | None:
    """Project a leading infobox using the same tokenizer as the editable tree.

    Most parameters are one literal token. Build only structured values, leave
    article prose alone and fall back for any non-standard template or key.
    """
    if not parser.use_c or parser.CTokenizer is None or not text.startswith("{{" + name):
        return None
    stream = parser.CTokenizer().tokenize(text)
    if len(stream) < 3 or type(stream[0]) is not tokens.TemplateOpen:
        return None
    values = {}
    depth = 0
    key = ""
    start = end = 0
    for i, token in enumerate(stream):
        kind = type(token)
        if kind is tokens.TemplateOpen:
            # A second match even inside another template is ambiguous.
            if (
                i + 2 >= len(stream)
                or type(stream[i + 1]) is not tokens.Text
                or type(stream[i + 2]) not in (tokens.TemplateParamSeparator, tokens.TemplateClose)
            ):
                return None
            title = stream[i + 1]["text"].strip().replace("_", " ")
            title = title[:1].upper() + title[1:]
            if (title in (name, f"Template:{name}")) != (i == 0):
                return None
            depth += 1
        elif not end and kind in (tokens.TemplateParamSeparator, tokens.TemplateClose):
            if depth == 1:
                if key:
                    value = stream[start:i]
                    if len(value) == 1 and type(value[0]) is tokens.Text:
                        values[key] = value[0]["text"].strip()
                    else:
                        values[key] = str(parser.Builder().build(value)).strip()
                if kind is tokens.TemplateClose:
                    end = i + 1
                else:
                    if (
                        i + 2 >= len(stream)
                        or type(stream[i + 1]) is not tokens.Text
                        or type(stream[i + 2]) is not tokens.TemplateParamEquals
                    ):
                        return None
                    key = stream[i + 1]["text"].strip()
                    if not key or (key in values and key not in _REPEATABLE_PARAMS.get(name, ())):
                        return None
                    start = i + 3
            if kind is tokens.TemplateClose:
                depth -= 1
    if not end or (
        generated and any(type(t) is not tokens.Text or t["text"].strip() for t in stream[end:])
    ):
        return None
    return values


@lru_cache(maxsize=8192)
def _comparison_fields(text: str, name: str, generated: bool) -> dict[str, str]:
    if (values := _named_fields(text, name, generated)) is not None:
        return values
    read = ArticleTemplate.generated if generated else ArticleTemplate.read
    return read(text, name).fields


prepared_items: ContextVar[dict[str, dict[str, str]] | None] = ContextVar(
    "prepared_items", default=None
)
prepared_drafts: ContextVar[dict[str, dict[str, str]] | None] = ContextVar(
    "prepared_drafts", default=None
)


def comparison_fields(text: str, name: str = "Item", *, generated: bool = False) -> dict[str, str]:
    """Share only exact-text read results. Editors always get a fresh tree."""
    items = prepared_drafts.get() if generated else prepared_items.get()
    if name == "Item" and items and text in items:
        return items[text].copy()
    return _comparison_fields(text, name, generated).copy()
