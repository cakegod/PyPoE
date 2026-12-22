"""The description tag handler is set up once per reader."""

from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from pypoe.wiki.poe2 import parser
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.mark.shared_native
def test_tag_handler_is_built_once_per_reader(
    native: Native | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[object] = []

    class _FakeTagHandler:
        def __init__(self, rr: object) -> None:
            calls.append(rr)
            self.tag_handlers: dict[str, object] = {}

    monkeypatch.setattr(parser, "TagHandler", _FakeTagHandler)
    if TYPE_CHECKING:
        from pypoe.game.formats.dat import RelationalReader

    rr = cast("RelationalReader", cast("object", SimpleNamespace()))
    tag_handler_for = cast("Callable[[RelationalReader], object]", vars(parser)["_tag_handler_for"])

    first = tag_handler_for(rr)
    second = tag_handler_for(rr)

    assert first is second
    assert calls == [rr]
    if native is not None:
        assert native("item.tag_indexes", [[], []], [0, 0]) == [len(calls), [["Name"], ["Text"]]]


@pytest.mark.ported("links.goose")
def test_keyword_targets_prefer_exact_and_longest_spelling(monkeypatch: pytest.MonkeyPatch) -> None:
    keyword_links = cast("dict[str, object]", vars(parser)["_KEYWORD_LINK_MAP"])
    monkeypatch.setitem(
        keyword_links,
        "Armour",
        {"default": "Armour", "links": [("Arm", "Limb"), ("Armour", "Gear")]},
    )
    text = "[Armour|Armour] [Armour|Armours] [Armour|Arm's] [Armour|Arm guard]"
    assert parser.process_keywords(text) == (
        "[[Armour]] [[Gear|Armours]] [[Armour|Arm's]] [[Armour|Arm guard]]"
    )


@pytest.mark.ported("links.goose")
def test_keyword_terms_suppress_links_and_preserve_existing_markup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    table = SimpleNamespace(index={"Id": {"Buff": [{"Term": "Buff (effect)"}]}})
    monkeypatch.setattr(parser, "get_keywords_rr", lambda: table)
    text = "[Buff]\r\n[Total|Sum] [[Page|Text]] [Missing|Missings]"
    assert (
        parser.process_keywords(text) == "[[Buff (effect)|Buff]]<br>Sum [[Page|Text]] [[Missing]]s"
    )
    assert parser.process_keywords("[DNT] " + text) == "[DNT] " + text
