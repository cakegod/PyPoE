"""Shared integer and name lookup for the game enum families."""

from enum import EnumMeta


class NumericEnumMeta(EnumMeta):
    def __getitem__(self, name: str | int):
        if isinstance(name, int):
            return self(name)
        else:
            return super().__getitem__(name)
