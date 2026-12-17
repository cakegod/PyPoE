"""Estimate PoE 2 gem attribute requirements from observed client values."""

import math


def gem_stat_requirement(level=0, multi=100):
    """Estimate the PoE 2 requirement, rounding half up before adding the base four."""
    value = (5 + (level - 3) * 1.7) * math.pow(multi / 100, 0.9)
    # The client hides requirements below eight, including all negative inputs.
    return 0 if value < 3.5 else math.floor(value + 0.5) + 4
