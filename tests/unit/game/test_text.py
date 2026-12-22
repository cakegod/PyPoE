"""Tests for pypoe.game.text"""

from functools import partial
from typing import ClassVar

import pytest

from pypoe.game import text

pytestmark = pytest.mark.ported("description.goose")


def sample_parser(*, tag: str, parameter: str | None = None, hstr: str = "") -> str:
    if parameter:
        return f'<{tag} attr="{parameter}">{hstr}</{tag}>'
    return f"<{tag}>{hstr}</{tag}>"


class TestTags:
    sample_strings: ClassVar[list[tuple[str, str, list[str]]]] = [
        (
            "Basic",
            "Basic",
            [],
        ),
        # Basic functionality
        (
            "Test <item:20>{test} part 2 <item>{more test}",
            'Test <item attr="20">test</item> part 2 <item>more test</item>',
            ["item"],
        ),
        # nested values
        (
            "<bold>{<title>{<size:45>{test}}}",
            '<bold><title><size attr="45">test</size></title></bold>',
            ["bold", "title", "size"],
        ),
        (
            "Test <<TEST>>",
            "Test <<TEST>>",
            [],
        ),
        (
            "Format string {0} test",
            "Format string {0} test",
            [],
        ),
    ]

    @staticmethod
    @pytest.mark.parametrize(("source", "expected", "handler_ids"), sample_strings)
    def test_parsing_results(source: str, expected: str, handler_ids: list[str]) -> None:
        handlers = {hid: partial(sample_parser, tag=hid) for hid in handler_ids}

        tag = text.parse_description_tags(source)
        assert tag.handle_tags(handlers=handlers) == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("prefix: {0} {{1}}", "prefix: {0} {{1}}"),
        ("<<literal>>:<a:p>{body: value}", '<<literal>>:<a attr="p">body: value</a>'),
        ("<a:one:two>{x}", '<a attr="two">x</a>'),
        ("<a>{pre <b>{kid} tail", "<a>pre <b>kid</b> tail</a>"),
        ("x<<bad:word>>tail", "x<<bad:word>>tail"),
        ("<a>{{Bonus {0:+d}}}", "<a>{Bonus {0:+d}}</a>"),
        ("<a>{x {0} y}", "<a>x {0} y</a>"),
        ("<a>{x > y: z}", "<a>x > y: z</a>"),
    ],
)
def test_literal_text_and_incomplete_descriptions(source: str, expected: str) -> None:
    handlers = {name: partial(sample_parser, tag=name) for name in ("a", "b")}
    assert text.parse_description_tags(source).handle_tags(handlers) == expected


def test_nested_tag_returns_to_its_parents_parameter() -> None:
    root = text.parse_description_tags("<a:2<b:3>{x}:4>{Z}")
    (outer,) = root.children
    assert isinstance(outer, text.Tag)
    inner, tail = outer.children
    assert isinstance(inner, text.Tag)
    assert (outer.id, outer.parameter, tail) == ("a", "4", "Z")
    assert (inner.id, inner.parameter, inner.children) == ("b", "3", ["x"])
    assert inner.parent is outer
    assert inner.root() is root


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("pre<>{123}", "Empty description tag"),
        ("<missing", "Unclosed description tag"),
        ("<:param>{x}", "Description tag is missing a name"),
        ("x>>ignored <a>{ignored}", "Unmatched closing double angle"),
        ("x<<unterminated", "Unclosed literal double-angle tag"),
        ("<a>{x {0", "Unbalanced opening brace"),
        ("<a:param}", "Unexpected closing brace in description tag"),
        ("<a:{param}>", "Unexpected opening brace in description tag"),
    ],
)
def test_malformed_markup_raises_with_original_text(source: str, message: str) -> None:
    with pytest.raises(ValueError, match=message) as exc:
        assert text.parse_description_tags(source) is not None
    assert str(exc.value) == f"{message} in description text: {source!r}"
