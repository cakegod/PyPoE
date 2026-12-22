"""Attribute requirements estimated from client rows in both games."""

from pathlib import Path

import pytest

from pypoe.game.simulation import poe1_formulas as poe1formula
from pypoe.game.simulation import poe2_formulas
lazy from tests._native import Native

_CASES = Path(__file__).parents[3] / "fixtures/gem_requirements.tsv"


@pytest.mark.ported("language.goose")
@pytest.mark.parametrize(
    ("level", "gtype", "multi", "expected"),
    [
        (int(level), poe1formula.GemTypes[kind], int(weight), int(expected))
        for _, kind, _, level, weight, expected in (
            row.split("\t") for row in _CASES.read_text(encoding="utf-8").splitlines()[1:]
        )
    ],
)
def test_stat_requirement(
    level: int, gtype: poe1formula.GemTypes, multi: int, expected: int
) -> None:
    result: int = poe1formula.gem_stat_requirement(level, gtype, multi)
    assert result == expected


@pytest.mark.shared_native
def test_stat_requirement_invalid_gtype(native: Native | None) -> None:
    invalid_gtype: object = 5
    with pytest.raises(ValueError, match="Invalid gtype") as caught:
        assert poe1formula.gem_stat_requirement(1, invalid_gtype, 100) is not None
    assert type(caught.value) is ValueError
    if native is not None:
        assert "Invalid gtype" in native.reject("gem.requirement", 1, 5, 100)


@pytest.mark.ported("language.goose")
def test_stat_requirement_invalid_multi() -> None:
    with pytest.raises(ValueError, match="Unsupported multi"):
        assert poe1formula.gem_stat_requirement(1, poe1formula.GemTypes.active, -1) is not None


@pytest.mark.ported("language.goose")
@pytest.mark.parametrize(("level", "expected"), [(2, 0), (3, 9), (8, 18), (18, 35)])
def test_poe2_rounds_half_up_before_threshold(level: int, expected: int) -> None:
    result: int = poe2_formulas.gem_stat_requirement(level)
    assert result == expected
