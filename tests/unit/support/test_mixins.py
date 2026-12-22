from collections import OrderedDict

import pytest

from pypoe.support import mixins


class Repr(mixins.ReprMixin):
    a: int
    _b: int
    extra: int

    def __init__(self, a: int, b: int = 42) -> None:
        self.a = a
        self._b = b
        self.extra = 1337


@pytest.fixture
def r() -> Repr:
    return Repr(5)


@pytest.mark.obsolete(
    "The Python object repr mixin reports Python object IDs and dynamic attributes."
)
def test_defaults(r: Repr) -> None:
    assert repr(r) == f"Repr<{hex(id(r))}>(a=5)"


@pytest.mark.obsolete(
    "The Python object repr mixin reports Python object IDs and dynamic attributes."
)
def test_private(r: Repr) -> None:
    vars(r)["_REPR_PRIVATE_ATTRIBUTES"] = True
    assert repr(r) == f"Repr<{hex(id(r))}>(a=5, b=42)"


@pytest.mark.obsolete(
    "The Python object repr mixin reports Python object IDs and dynamic attributes."
)
def test_override(r: Repr) -> None:
    vars(r)["_REPR_ARGUMENTS_TO_ATTRIBUTES"] = {"b": "extra"}
    assert repr(r) == f"Repr<{hex(id(r))}>(a=5, b=1337)"


@pytest.mark.obsolete(
    "The Python object repr mixin reports Python object IDs and dynamic attributes."
)
def test_override_missing(r: Repr) -> None:
    vars(r)["_REPR_ARGUMENTS_TO_ATTRIBUTES"] = {"b": "extra"}
    vars(r)["_REPR_ARGUMENTS_IGNORE_MISSING"] = True
    assert repr(r) == f"Repr<{hex(id(r))}>(b=1337)"


@pytest.mark.obsolete(
    "The Python object repr mixin reports Python object IDs and dynamic attributes."
)
def test_ingore(r: Repr) -> None:
    vars(r)["_REPR_ARGUMENTS_IGNORE"] = {"a"}
    assert repr(r) == f"Repr<{hex(id(r))}>()"


@pytest.mark.obsolete(
    "The Python object repr mixin reports Python object IDs and dynamic attributes."
)
def test_extra_attributes(r: Repr) -> None:
    vars(r)["_REPR_EXTRA_ATTRIBUTES"] = OrderedDict((("b", "_b"), ("extra", None)))
    assert repr(r) == f"Repr<{hex(id(r))}>(a=5, b=42, extra=1337)"
