"""Estimate PoE 1 gem attribute requirements from observed client values."""

from enum import Enum

from pypoe.support.errors import InvalidValueTypeError

__all__ = ["GemTypes", "gem_stat_requirement"]


_MIN_REQUIREMENT = 14


class GemTypes(Enum):
    support = 1
    active = 2


# Linear fits (slope, intercept) measured for each client attribute weight.
_FITS: dict[GemTypes, dict[int, tuple[float, float]]] = {
    GemTypes.active: {100: (2.1, 7.75), 75: (1.62, 6), 60: (1.325, 4.8), 40: (0.924, 3.2)},
    GemTypes.support: {250: (3.39, 15), 100: (1.495, 6), 60: (0.945, 3.6), 40: (0.6575, 2.4)},
}


def gem_stat_requirement(
    level: int | None, gtype: object = GemTypes.support, multi: int = 100
) -> int:
    """Estimate the displayed requirement. The client hides values below 14.

    Returns:
        The displayed requirement, or zero when hidden.

    Raises:
        InvalidValueTypeError: The gem type is not a GemTypes value.
        ValueError: The attribute weight is unsupported.
    """
    if not isinstance(gtype, GemTypes):
        raise InvalidValueTypeError(f"Invalid gtype {gtype!r}")
    try:
        slope, intercept = _FITS[gtype][multi]
    except KeyError:
        raise ValueError(f"Unsupported multi '{multi}'") from None
    result = round(level * slope + intercept) if level is not None else 0
    return result if result >= _MIN_REQUIREMENT else 0
