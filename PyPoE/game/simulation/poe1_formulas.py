"""Estimate PoE 1 gem attribute requirements from observed client values."""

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
    """

    support = 1
    active = 2


def gem_stat_requirement(level, gtype=GemTypes.support, multi=100):
    """Estimate the displayed requirement from level, gem type and stat multiplier.

    Each supported combination uses a separate linear fit to client values.
    An unsupported type or multiplier raises ValueError. Return zero when
    the level is missing or the client would hide the requirement.
    """
    if gtype == GemTypes.active:
        b = 8 * multi / 100
        if multi == 100:
            a = 2.1
            # can't find a good a for 8
            b = 7.75
        elif multi == 75:
            a = 1.62
        elif multi == 60:
            a = 1.325
        elif multi == 40:
            a = 0.924
        else:
            raise ValueError("Unsupported multi '%s'" % multi)
    elif gtype == GemTypes.support:
        b = 6 * multi / 100
        if multi == 250:
            a = 3.39
        elif multi == 100:
            a = 1.495
        elif multi == 60:
            a = 0.945  # 1.575*0.6
        elif multi == 40:
            a = 0.6575  # 1.64375 * 0.6
        else:
            raise ValueError("Unsupported multi '%s'" % multi)
    else:
        raise ValueError("Invalid gtype '%s'. Valid types are:\n%s" % (gtype, GemTypes))

    if level is None:
        return 0
    result = round(level * a + b)
    # The client hides attribute requirements below 14.
    return 0 if result < 14 else result
