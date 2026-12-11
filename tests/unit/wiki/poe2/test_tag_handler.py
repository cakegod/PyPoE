"""The description tag handler is set up once per reader."""

from types import SimpleNamespace

from PyPoE.wiki.poe2 import parser


def test_tag_handler_is_built_once_per_reader(monkeypatch):
    calls = []

    class _FakeTagHandler:
        def __init__(self, rr):
            calls.append(rr)
            self.tag_handlers = {}

    monkeypatch.setattr(parser, "TagHandler", _FakeTagHandler)
    rr = SimpleNamespace()

    first = parser._tag_handler_for(rr)
    second = parser._tag_handler_for(rr)

    assert first is second
    assert calls == [rr]
