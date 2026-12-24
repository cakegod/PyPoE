"""Draft JSONL records returned by native worker commands."""

import msgspec


class DraftRecord(msgspec.Struct, array_like=True):
    row: int
    key: str
    text: str
    reason: str
    unused: bool
    placeholder: bool
    ranges: list[tuple[int, int, int]]
