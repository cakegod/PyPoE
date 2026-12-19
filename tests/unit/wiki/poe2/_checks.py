"""Result checks for test calls whose return value would otherwise be ignored."""


def expect_result(value: object) -> None:
    if value is None:
        msg = "Expected a non-None result from call"
        raise AssertionError(msg)
