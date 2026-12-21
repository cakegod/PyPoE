"""Validation helpers for keyword-only option dictionaries."""

from annotationlib import Format, get_annotations
from typing import Protocol
lazy from collections.abc import Mapping


class _KeywordSchema(Protocol):
    __required_keys__: frozenset[str]
    __optional_keys__: frozenset[str]


def validate_options(
    function: str,
    options: Mapping[str, object],
    schema: _KeywordSchema,
    *,
    argument_label: str = "required keyword-only argument",
) -> None:
    """Check keyword names against a TypedDict schema.

    Raises:
        TypeError: A key is unknown or a required key is missing.
    """
    required = schema.__required_keys__
    for key in options:
        if key not in schema.__optional_keys__ and key not in required:
            raise TypeError(f"{function}() got an unexpected keyword argument {key!r}")
    if bool(bool(required) and (missing := required.difference(options))):
        # Only errors need declaration order. Type-only imports can be unavailable.
        ordered = get_annotations(schema, format=Format.STRING)
        plural = "" if len(missing) == 1 else "s"
        names = ", ".join(repr(key) for key in ordered if key in missing)
        raise TypeError(f"{function}() missing {len(missing)} {argument_label}{plural}: {names}")
