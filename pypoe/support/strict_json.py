"""Reject ambiguous JSON before validating typed records."""

import json
from typing import cast


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _invalid_number(token: str) -> None:
    raise ValueError(f"Invalid JSON number: {token}")


def loads(data: str | bytes) -> dict[str, object]:
    value = cast(
        "object", json.loads(data, object_pairs_hook=_object, parse_constant=_invalid_number)
    )
    if not isinstance(value, dict):
        raise TypeError("Expected a JSON object")
    return cast("dict[str, object]", value)
