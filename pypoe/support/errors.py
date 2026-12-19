"""Exceptions that preserve compatibility with existing error contracts."""

__all__ = ["InvalidValueTypeError"]


class InvalidValueTypeError(ValueError, TypeError):
    """An invalid value or type, accepted by handlers for either error."""
