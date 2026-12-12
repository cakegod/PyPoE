"""Declarative projection of game rows onto wiki and Lua fields."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from operator import itemgetter
from typing import Any

id_of = itemgetter("Id")
name_of = itemgetter("Name")
text_of = itemgetter("Text")


def joined_ids(rows):
    return ", ".join(row["Id"] for row in rows)


def positive(value):
    return value > 0


def _identity(value):
    return value


@dataclass(frozen=True, slots=True)
class Column:
    """Read one value, optionally filter it, then format it for the target."""

    source: str
    target: str
    format: Callable = _identity
    when: Callable | None = None

    def write(self, output, value, prefix=""):
        if self.when is None or self.when(value):
            output[prefix + self.target] = self.format(value)


def project(row, columns: Iterable[Column]) -> dict:
    """Keep declaration order and allow one source to supply several fields."""
    result = {}
    for column in columns:
        column.write(result, row[column.source])
    return result


@dataclass(frozen=True, slots=True)
class SkillColumn(Column):
    """Constant stats omit defaults. Changing stats retain explicit breakpoints."""

    default: Any = None
    support_only: bool = False
