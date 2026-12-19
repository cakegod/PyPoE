"""Validation failure helpers shared by release modules."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import NoReturn


def invalid_value(message: str) -> NoReturn:
    raise ValueError(message)


def invalid_os(message: str) -> NoReturn:
    raise OSError(message)
