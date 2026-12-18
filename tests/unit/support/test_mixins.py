from collections import OrderedDict

import pytest

from PyPoE.support import mixins


class Repr(mixins.ReprMixin):
    a: int
    _b: int
    extra: int

    def __init__(self, a: int, b: int = 42) -> None:
        self.a = a
        self._b = b
        self.extra = 1337


class TestReprMixin:
    @pytest.fixture
    def r(self) -> Repr:
        return Repr(5)

    def test_defaults(self, r: Repr) -> None:
        assert repr(r) == "Repr<%s>(a=5)" % hex(id(r))

    def test_private(self, r: Repr) -> None:
        r._REPR_PRIVATE_ATTRIBUTES = True
        assert repr(r) == "Repr<%s>(a=5, b=42)" % hex(id(r))

    def test_override(self, r: Repr) -> None:
        r._REPR_ARGUMENTS_TO_ATTRIBUTES = {"b": "extra"}
        assert repr(r) == "Repr<%s>(a=5, b=1337)" % hex(id(r))

    def test_override_missing(self, r: Repr) -> None:
        r._REPR_ARGUMENTS_TO_ATTRIBUTES = {"b": "extra"}
        r._REPR_ARGUMENTS_IGNORE_MISSING = True
        assert repr(r) == "Repr<%s>(b=1337)" % hex(id(r))

    def test_ingore(self, r: Repr) -> None:
        r._REPR_ARGUMENTS_IGNORE = {"a"}
        assert repr(r) == "Repr<%s>()" % hex(id(r))

    def test_extra_attributes(self, r: Repr) -> None:
        r._REPR_EXTRA_ATTRIBUTES = OrderedDict(
            (
                (
                    "b",
                    "_b",
                ),
                ("extra", None),
            )
        )
        assert repr(r) == "Repr<%s>(a=5, b=42, extra=1337)" % hex(id(r))
