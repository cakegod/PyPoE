"""Attribute requirements estimated from client rows in both games."""

import pytest

from pypoe.game.simulation import poe1_formulas as poe1formula
from pypoe.game.simulation import poe2_formulas

gems: dict[str, tuple[poe1formula.GemTypes, list[int], list[list[int]]]] = {
    "Herald of Ice": (
        poe1formula.GemTypes.active,
        [60, 40],
        # gem level, level requirement, dex, int
        [
            [20, 70, 98, 68],
            [19, 68, 95, 66],
            [18, 66, 92, 64],
            [17, 64, 90, 62],
            [16, 62, 87, 60],
            [15, 60, 84, 59],
            [14, 58, 82, 57],
            [13, 55, 78, 54],
            [12, 52, 74, 51],
            [11, 49, 70, 48],
            [10, 46, 66, 46],
            [9, 43, 62, 43],
            [8, 40, 58, 40],
            [7, 37, 54, 37],
            [6, 34, 50, 35],
            [5, 31, 46, 32],
            [4, 28, 42, 29],
            [3, 24, 37, 25],
            [2, 20, 31, 22],
            [1, 16, 26, 18],
        ],
    ),
    "Freezing Pulse": (
        poe1formula.GemTypes.active,
        [100],
        # gem level, level requirement, int
        [
            [20, 70, 155],
            [19, 67, 148],
            [18, 64, 142],
            [17, 60, 134],
            [16, 56, 125],
            [15, 52, 117],
            [14, 48, 109],
            [13, 44, 100],
            [12, 40, 92],
            [11, 36, 83],
            [10, 32, 75],
            [9, 28, 67],
            [8, 24, 58],
            [7, 20, 50],
            [6, 16, 41],
            [5, 11, 31],
            [4, 7, 22],
            [3, 4, 16],
            [2, 2, 0],
            [1, 1, 0],
        ],
    ),
    "Additional Accuracy": (
        poe1formula.GemTypes.support,
        [40, 60],
        # gem level, level requirement, str, dex
        [
            [21, 72, 50, 72],
            [20, 70, 48, 70],
            [19, 67, 46, 67],
            [18, 64, 44, 64],
            [17, 61, 43, 61],
            [16, 58, 41, 58],
            [15, 55, 39, 56],
            [14, 52, 37, 53],
            [13, 49, 35, 50],
            [12, 46, 33, 47],
            [11, 43, 31, 44],
            [10, 40, 29, 41],
            [9, 37, 27, 39],
            [8, 33, 24, 35],
            [7, 29, 21, 31],
            [6, 25, 19, 27],
            [5, 21, 16, 23],
            [4, 17, 14, 20],
            [3, 13, 0, 16],
            [2, 10, 0, 0],
            [1, 8, 0, 0],
        ],
    ),
    "Stun": (
        poe1formula.GemTypes.support,
        [100],
        # gem level, level requirement, str
        [
            [21, 72, 114],
            [20, 70, 111],
            [19, 67, 106],
            [18, 64, 102],
            [17, 61, 97],
            [16, 58, 93],
            [15, 55, 88],
            [14, 52, 84],
            [13, 49, 79],
            [12, 46, 75],
            [11, 43, 70],
            [10, 40, 66],
            [9, 37, 61],
            [8, 33, 55],
            [7, 29, 49],
            [6, 25, 43],
            [5, 21, 37],
            [4, 17, 31],
            [3, 13, 25],
            [2, 10, 21],
            [1, 8, 18],
        ],
    ),
}


@pytest.mark.parametrize(
    ("level", "gtype", "multi", "expected"),
    [
        (level, gtype, weight, expected)
        for gtype, weights, rows in gems.values()
        for _, level, *values in rows
        for weight, expected in zip(weights, values, strict=True)
    ],
)
def test_stat_requirement(
    level: int, gtype: poe1formula.GemTypes, multi: int, expected: int
) -> None:
    result: int = poe1formula.gem_stat_requirement(level, gtype, multi)
    assert result == expected


def test_stat_requirement_invalid_gtype() -> None:
    invalid_gtype: object = 5
    with pytest.raises(ValueError, match="Invalid gtype") as caught:
        assert poe1formula.gem_stat_requirement(1, invalid_gtype, 100) is not None
    assert type(caught.value) is ValueError


def test_stat_requirement_invalid_multi() -> None:
    with pytest.raises(ValueError, match="Unsupported multi"):
        assert poe1formula.gem_stat_requirement(1, poe1formula.GemTypes.active, -1) is not None


@pytest.mark.parametrize(("level", "expected"), [(2, 0), (3, 9), (8, 18), (18, 35)])
def test_poe2_rounds_half_up_before_threshold(level: int, expected: int) -> None:
    result: int = poe2_formulas.gem_stat_requirement(level)
    assert result == expected
