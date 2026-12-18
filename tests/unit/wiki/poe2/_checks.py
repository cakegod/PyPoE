"""Result checks for test calls whose return value would otherwise be ignored."""

from typing import TypeVar

T = TypeVar("T")


def expect_result(value: T) -> None:
    if value is None:
        msg = "Expected a non-None result from call"
        raise AssertionError(msg)
