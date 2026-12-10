"""Shared integer and name lookup for the game enum families."""

from enum import EnumMeta


class NumericEnumMeta(EnumMeta):
    def __getitem__(self, item):
        if isinstance(item, int):
            return self(item)
        else:
            return super().__getitem__(item)
