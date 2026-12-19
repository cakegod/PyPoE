"""Validation helpers for keyword-only option dictionaries."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Mapping


def validate_options(function: str, options: Mapping[str, object], schema: object) -> None:
    """Reject unknown and missing keys using a TypedDict schema.

    Raises:
        TypeError: A key is unknown or a required key is missing.
    """
    empty: frozenset[str] = frozenset()
    required = cast("frozenset[str]", getattr(schema, "__required_keys__", empty))
    optional = cast("frozenset[str]", getattr(schema, "__optional_keys__", empty))
    allowed = required | optional
    if extra := sorted(options.keys() - allowed):
        msg = f"{function}() got an unexpected keyword argument {extra[0]!r}"
        raise TypeError(msg)
    missing = [key for key in sorted(required) if key not in options]
    if missing:
        plural = "" if len(missing) == 1 else "s"
        names = ", ".join(repr(key) for key in missing)
        msg = f"{function}() missing {len(missing)} required keyword-only argument{plural}: {names}"
        raise TypeError(msg)
