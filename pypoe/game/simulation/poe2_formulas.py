"""Estimate PoE 2 gem attribute requirements from observed client values."""

import math

_MIN_RAW_REQUIREMENT = 3.5


def gem_stat_requirement(level: int = 0, multi: int = 100) -> int:
    """Estimate the PoE 2 requirement, rounding half up before adding the base four.

    Returns:
        The displayed requirement, or zero when hidden.
    """
    value = (5 + (level - 3) * 1.7) * math.pow(multi / 100, 0.9)
    # The client hides requirements below eight, including all negative inputs.
    return 0 if value < _MIN_RAW_REQUIREMENT else math.floor(value + 0.5) + 4
