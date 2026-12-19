"""Shared helpers for raising validated errors outside guarded clauses."""

from typing import NoReturn


def raise_error(error: BaseException | type[BaseException]) -> NoReturn:
    """Raise a prepared error from a validation helper."""
    raise error
