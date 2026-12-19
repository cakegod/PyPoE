"""Shared integer enums whose values agree across both clients."""

from __future__ import annotations

from enum import EnumMeta, IntEnum

from typing_extensions import override


class NumericEnumMeta(EnumMeta):
    """Allow a DAT column to select a member by number as well as by name."""

    @override
    def __getitem__(cls, name: str | int) -> NumericEnum:
        member: object = cls(name) if isinstance(name, int) else super().__getitem__(name)
        if isinstance(member, NumericEnum):
            return member
        msg = f"Unknown enum member {name!r}"
        raise KeyError(msg)


class NumericEnum(IntEnum, metaclass=NumericEnumMeta):
    """Integer codes used in game records."""
