"""Estimate PoE 2 gem attribute requirements from observed client values."""

import math
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum

__all__ = ["GemTypes", "gem_stat_requirement"]


class GemTypes(Enum):
    """
    Attributes
    ----------
    support
        Support Skill Gem
    active
        Active Skill Gem
    meta
        Meta Skill Gem
    """

    support = 1
    active = 2
    meta = 3


def gem_stat_requirement(level=0, multi=100):
    """Estimate the displayed requirement from level and the SkillGems.dat multiplier.

    Round half up and return zero for requirements below the display threshold.
    """

    _level = 5 + (level - 3) * 1.7
    _multi = math.pow(multi / 100, 0.9)
    result = Decimal(_level * _multi)

    result = int(result.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    result = result + 4

    # The client hides attribute requirements below 8.
    return 0 if result < 8 else result
