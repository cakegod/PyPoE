"""Shared integer enums whose values agree across both clients."""

from __future__ import annotations

from enum import Enum, EnumMeta, IntEnum
from typing import Self

from typing_extensions import override


class NumericEnumMeta(EnumMeta):
    """Allow a DAT column to select a member by number as well as by name."""

    @override
    def __getitem__(cls, name: str | int) -> Enum:
        member: object = cls(name) if isinstance(name, int) else super().__getitem__(name)
        if isinstance(member, Enum):
            return member
        raise KeyError(f"Unknown enum member {name!r}")


class NumericEnum(IntEnum, metaclass=NumericEnumMeta):
    """Integer codes used in game records."""


class NamedEnum(Enum, metaclass=NumericEnumMeta):
    """Integer DAT codes with labels that need not match the Python member name."""

    def __new__(cls, identifier: int, *_metadata: str) -> Self:
        member = object.__new__(cls)
        member._value_ = identifier
        return member

    def __init__(self, identifier: int, lower: str) -> None:
        self.id = identifier
        self.name_lower = lower
