"""Validation helpers for malformed external data."""

from typing import NoReturn


def invalid(error: str) -> NoReturn:
    """Raise ValueError when a value breaks an input contract.

    Raises:
        ValueError: Always, with the supplied message.
    """
    raise ValueError(error)
