"""Reject ambiguous JSON before validating typed records."""

import json


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _invalid_number(token: str) -> None:
    raise ValueError(f"Invalid JSON number: {token}")


def loads(data: str | bytes) -> dict:
    value = json.loads(data, object_pairs_hook=_object, parse_constant=_invalid_number)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value
