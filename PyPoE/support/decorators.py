"""Combine documentation for file readers and their common interfaces."""

from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def _text(source: object) -> str:
    if isinstance(source, str):
        return source
    return getattr(source, "__doc__", "") or ""


def doc(*, prepend: object = "", append: object = "", doc: object = None) -> Callable[[T], T]:
    """Reuse a class or method docstring without wrapping the decorated object.

    Returns:
        The computed value.
    """

    def decorate(target: T) -> T:
        source = target if doc is None else doc
        text = _text(prepend) + _text(source) + _text(append)
        if text:
            obj = getattr(target, "__func__", target)
            obj.__doc__ = text
        return target

    return decorate
