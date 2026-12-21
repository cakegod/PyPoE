"""Merge generated template arguments without reserializing an editor's article."""

from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Protocol, cast

from mwparserfromhell import parse, parser
from mwparserfromhell.parser import tokens
from mwparserfromhell.parser.builder import Builder
lazy from mwparserfromhell.nodes import Template
lazy from mwparserfromhell.nodes.extras import Parameter
lazy from mwparserfromhell.wikicode import Wikicode

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

# Presentation-only aliases that editors occasionally duplicate. MediaWiki
# renders the last value, and an item edit collapses the stale copy.
_REPEATABLE_PARAMS = {"Item": frozenset({"inventory_icon"})}
_MIN_TEMPLATE_TOKENS = 3


class _Tokenizer(Protocol):
    def tokenize(self, text: str) -> list[Mapping[str, object]]: ...


class _Builder(Protocol):
    def build(self, tokenlist: list[Mapping[str, object]]) -> object:
        del self, tokenlist
        raise NotImplementedError


class _TemplateFilter(Protocol):
    def filter_templates(self) -> list[Template]: ...


class _CommentFilter(Protocol):
    def filter_comments(self, *, recursive: bool = ...) -> Sequence[object]: ...


_USE_C = cast("bool", getattr(parser, "use_c", False))
_CTOKENIZER = cast("type[_Tokenizer] | None", getattr(parser, "CTokenizer", None))
_BUILDER = cast("type[_Builder]", Builder)
_TEMPLATE_OPEN = cast("type[object]", tokens.TemplateOpen)
_TEMPLATE_CLOSE = cast("type[object]", tokens.TemplateClose)
_TEMPLATE_PARAM_SEPARATOR = cast("type[object]", tokens.TemplateParamSeparator)
_TEMPLATE_PARAM_EQUALS = cast("type[object]", tokens.TemplateParamEquals)
_TEXT = cast("type[object]", tokens.Text)


@dataclass(slots=True)
class ArticleTemplate:
    code: Wikicode
    template: Template
    params: dict[str, Parameter]

    @classmethod
    def read(cls, text: str, name: str = "Item") -> ArticleTemplate:
        code = parse(text)
        nodes = [
            node
            for node in cast("_TemplateFilter", code).filter_templates()
            if node.name.matches((name, f"Template:{name}"))
        ]
        if len(nodes) != 1 or not any(node is nodes[0] for node in code.nodes):
            raise ValueError(f"Expected exactly one top-level {name} template")
        repeatable = _REPEATABLE_PARAMS.get(name, frozenset())
        params: dict[str, Parameter] = {}
        for param in nodes[0].params:
            key = str(param.name).strip()
            if not param.showkey or not bool(key) or (key in params and key not in repeatable):
                raise ValueError(f"Ambiguous {name} parameter {key!r}")
            params[key] = param
        return cls(code, nodes[0], params)

    @classmethod
    def generated(cls, text: str, name: str = "Item") -> ArticleTemplate:
        """
        An export owns exactly one infobox. Surrounding text belongs to the article.

        Returns:
            The computed value.

        Raises:
            ValueError: If the input is invalid.
        """
        block = cls.read(text, name)
        if str(block.template) != text.strip():
            raise ValueError("Generated page is not a single infobox")
        return block

    @property
    def fields(self) -> dict[str, str]:
        return {key: str(param.value).strip() for key, param in self.params.items()}

    def merge(self, source: ArticleTemplate, owned: set[str], *, regroup: bool = False) -> str:
        """
        Replace one complete group, including stale keys, in generated order.

        Returns:
            The computed value.
        """
        before, after = self.fields, source.fields
        changed = {key for key in owned if before.get(key) != after.get(key)}
        if not bool(changed):
            return str(self.code)
        changed = _uncommented_fields(self.params, changed, before, after, regroup=regroup)
        if not regroup:
            for key in changed & self.params.keys() & source.params.keys():
                replace_value(self.params[key], after[key])
            self.template.params[:] = [
                param for key, param in self.params.items() if key not in owned or key in after
            ] + [
                param for key, param in source.params.items() if key in owned and key not in before
            ]
            return str(self.code)
        group: list[Parameter] = [param for key, param in source.params.items() if key in owned]
        kept: list[Parameter] = []
        for key, param in self.params.items():
            if key not in owned:
                kept.append(param)
            elif bool(group):
                kept.extend(group)
                group = []
        self.template.params[:] = kept + group
        return str(self.code)


def _uncommented_fields(
    params: Mapping[str, Parameter],
    changed: set[str],
    before: Mapping[str, str],
    after: Mapping[str, str],
    *,
    regroup: bool,
) -> set[str]:
    kept: set[str] = set()
    for key in changed:
        if key not in params:
            kept.add(key)
            continue
        value = params[key].value
        comments = cast("_CommentFilter", value).filter_comments()
        if not bool(comments):
            kept.add(key)
            continue
        # A commented-out parameter on the following line belongs to the
        # preceding value in the syntax tree. Leave the entire node intact
        # only if the generated value already matches exactly.
        if bool(not regroup and after.get(key)):
            content = before[key]
            for comment in reversed(cast("_CommentFilter", value).filter_comments(recursive=False)):
                content = content.removesuffix(str(comment)).rstrip()
            if content == after[key]:
                continue
        raise ValueError(f"Field {key} contains an editor comment")
    return kept


def replace_value(param: Parameter, value: str) -> None:
    original = str(param.value)
    leading = original[: len(original) - len(original.lstrip())]
    trailing = original[len(original.rstrip()) :] if bool(original.strip()) else ""
    param.value = leading + value + trailing


def article_fields(text: str) -> dict[str, str]:
    return ArticleTemplate.read(text).fields


def _template_title(stream: list[Mapping[str, object]], i: int, name: str) -> str | None:
    if (
        i + 2 >= len(stream)
        or type(stream[i + 1]) is not _TEXT
        or type(stream[i + 2]) not in {_TEMPLATE_PARAM_SEPARATOR, _TEMPLATE_CLOSE}
    ):
        return None
    title = str(stream[i + 1]["text"]).strip().replace("_", " ")
    title = title[:1].upper() + title[1:]
    return title if (title in {name, f"Template:{name}"}) == (i == 0) else None


def _param_key(
    stream: list[Mapping[str, object]], i: int, name: str, values: Mapping[str, str]
) -> str | None:
    if (
        i + 2 >= len(stream)
        or type(stream[i + 1]) is not _TEXT
        or type(stream[i + 2]) is not _TEMPLATE_PARAM_EQUALS
    ):
        return None
    key = str(stream[i + 1]["text"]).strip()
    if not bool(key) or (key in values and key not in _REPEATABLE_PARAMS.get(name, ())):
        return None
    return key


def _param_value(value: list[Mapping[str, object]]) -> str:
    if len(value) == 1 and type(value[0]) is _TEXT:
        return str(value[0]["text"]).strip()
    return str(_BUILDER().build(value)).strip()


@dataclass(slots=True)
class _NamedFieldScanner:
    stream: list[Mapping[str, object]]
    name: str
    values: dict[str, str]
    depth: int = 0
    key: str = ""
    start: int = 0
    end: int = 0

    def scan(self) -> bool:
        if len(self.stream) < _MIN_TEMPLATE_TOKENS or type(self.stream[0]) is not _TEMPLATE_OPEN:
            return False
        for i, token in enumerate(self.stream):
            if not self._step(i, token):
                return False
        return self.end > 0

    def _step(self, i: int, token: Mapping[str, object]) -> bool:
        kind = type(token)
        if kind is _TEMPLATE_OPEN:
            # A second match even inside another template is ambiguous.
            if _template_title(self.stream, i, self.name) is None:
                return False
            self.depth += 1
        elif not bool(self.end) and kind in {_TEMPLATE_PARAM_SEPARATOR, _TEMPLATE_CLOSE}:
            return self._argument_boundary(i, kind)
        return True

    def _argument_boundary(self, i: int, kind: type[object]) -> bool:
        if self.depth == 1:
            if bool(self.key):
                self.values[self.key] = _param_value(self.stream[self.start : i])
            if kind is _TEMPLATE_CLOSE:
                self.end = i + 1
            else:
                next_key = _param_key(self.stream, i, self.name, self.values)
                if next_key is None:
                    return False
                self.key = next_key
                self.start = i + 3
        if kind is _TEMPLATE_CLOSE:
            self.depth -= 1
        return True

    def valid_tail(self, *, generated: bool) -> bool:
        return not generated or not any(
            type(token) is not _TEXT or str(token["text"]).strip()
            for token in self.stream[self.end :]
        )


def _named_fields(text: str, name: str, *, generated: bool) -> dict[str, str] | None:
    """Project a leading infobox using the same tokenizer as the editable tree.

    Most parameters are one literal token. Build only structured values, leave
    article prose alone and fall back for any non-standard template or key.

    Returns:
        The computed value.
    """
    if not _USE_C or _CTOKENIZER is None or not text.startswith("{{" + name):
        return None
    stream = _CTOKENIZER().tokenize(text)
    scanner = _NamedFieldScanner(stream, name, {})
    if not scanner.scan() or not scanner.valid_tail(generated=generated):
        return None
    return scanner.values


@lru_cache(maxsize=8192)
def _comparison_fields(text: str, name: str, *, generated: bool) -> dict[str, str]:
    if (values := _named_fields(text, name, generated=generated)) is not None:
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
    """
    Share only exact-text read results. Editors always get a fresh tree.

    Returns:
        The computed value.
    """
    items = prepared_drafts.get() if generated else prepared_items.get()
    if name == "Item" and bool(items) and text in items:
        return items[text].copy()
    return _comparison_fields(text, name, generated=generated).copy()
