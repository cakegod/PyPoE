"""The description tag handler is set up once per reader."""

from types import SimpleNamespace

import pytest

from PyPoE.wiki.poe2 import parser


def test_tag_handler_is_built_once_per_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[object] = []

    class _FakeTagHandler:
        def __init__(self, rr: object) -> None:
            calls.append(rr)
            self.tag_handlers: dict[str, object] = {}

    monkeypatch.setattr(parser, "TagHandler", _FakeTagHandler)
    rr = SimpleNamespace()

    first = parser._tag_handler_for(rr)
    second = parser._tag_handler_for(rr)

    assert first is second
    assert calls == [rr]


def test_keyword_targets_prefer_exact_and_longest_spelling(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        parser._KEYWORD_LINK_MAP,
        "Armour",
        {"default": "Armour", "links": [("Arm", "Limb"), ("Armour", "Gear")]},
    )
    text = "[Armour|Armour] [Armour|Armours] [Armour|Arm's] [Armour|Arm guard]"
    assert parser.process_keywords(text) == (
        "[[Armour]] [[Gear|Armours]] [[Armour|Arm's]] [[Armour|Arm guard]]"
    )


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
