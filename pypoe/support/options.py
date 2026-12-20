"""Validation helpers for keyword-only option dictionaries."""

from annotationlib import Format, get_annotations
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Mapping


def validate_options(
    function: str,
    options: Mapping[str, object],
    schema: object,
    *,
    argument_label: str = "required keyword-only argument",
) -> None:
    """Reject unknown and missing keys using a TypedDict schema.

    Raises:
        TypeError: A key is unknown or a required key is missing.
    """
    empty_keys: frozenset[str] = frozenset()
    required = cast("frozenset[str]", getattr(schema, "__required_keys__", empty_keys))
    optional = cast("frozenset[str]", getattr(schema, "__optional_keys__", empty_keys))
    # Only the declaration order matters; type-only names may be unavailable at runtime.
    annotations = get_annotations(schema, format=Format.STRING)
    allowed = required | optional
    if extra := [key for key in options if key not in allowed]:
        msg = f"{function}() got an unexpected keyword argument {extra[0]!r}"
        raise TypeError(msg)
    missing = [key for key in annotations if key in required and key not in options]
    if missing:
        plural = "" if len(missing) == 1 else "s"
        names = ", ".join(repr(key) for key in missing)
        msg = f"{function}() missing {len(missing)} {argument_label}{plural}: {names}"
        raise TypeError(msg)
