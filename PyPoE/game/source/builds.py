"""Build numbers and cache defaults for the two games."""

import re
from dataclasses import dataclass
from enum import IntEnum

from PyPoE.support.paths import DEFAULT_CACHE_POE1, DEFAULT_CACHE_POE2

__all__ = [
    "DEFAULT_BUILD",
    "DEFAULT_BUILDS",
    "DEFAULT_BUILD_POE1",
    "DEFAULT_CACHE_POE1",
    "DEFAULT_CACHE_POE2",
    "PatchVersion",
    "Sequel",
]


class Sequel(IntEnum):
    """Which Path of Exile game a data source or table path belongs to."""

    POE1 = 1
    POE2 = 2


@dataclass(frozen=True, slots=True)
class PatchVersion:
    value: str

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", self.value):
            msg = f"Invalid patch version {self.value!r}; expected dotted numbers"
            raise ValueError(msg)

    @property
    def sort_key(self) -> tuple[int, ...]:
        return tuple(int(part) for part in self.value.split("."))


DEFAULT_BUILD = PatchVersion("1.0.0.5.2")
DEFAULT_BUILD_POE1 = PatchVersion("3.30.0.9")

DEFAULT_BUILDS = {1: DEFAULT_BUILD_POE1, 2: DEFAULT_BUILD}
