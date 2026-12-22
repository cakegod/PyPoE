"""Combine documentation for file readers and their common interfaces."""

lazy from collections.abc import Callable


def _text(source: object) -> str:
    if isinstance(source, str):
        return source
    return text if isinstance(text := getattr(source, "__doc__", None), str) else ""


def doc[T](*, prepend: object = "", append: object = "", doc: object = None) -> Callable[[T], T]:
    """Reuse a class or method docstring without wrapping the decorated object.

    Returns:
        The computed value.
    """

    def decorate(target: T) -> T:
        text = _text(prepend) + _text(target if doc is None else doc) + _text(append)
        if text:
            obj = getattr(target, "__func__", target)
            obj.__doc__ = text
        return target

    return decorate
