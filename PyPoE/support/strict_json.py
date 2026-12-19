"""Reject ambiguous JSON before validating typed records."""

import json
from typing import cast


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            msg = f"Duplicate JSON key: {key!r}"
            raise ValueError(msg)
        result[key] = value
    return result


def _invalid_number(token: str) -> None:
    msg = f"Invalid JSON number: {token}"
    raise ValueError(msg)


def loads(data: str | bytes) -> dict[str, object]:
    value = cast(
        "object", json.loads(data, object_pairs_hook=_object, parse_constant=_invalid_number)
    )
    if not isinstance(value, dict):
        msg = "Expected a JSON object"
        raise TypeError(msg)
    return cast("dict[str, object]", value)
