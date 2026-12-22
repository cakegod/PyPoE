"""Tests for the PoE 1 page gate."""

from typing import TYPE_CHECKING, cast

from tools.release import poe1_hash

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable


def test_gate_covers_all_map_outputs() -> None:
    builders = cast(
        "Callable[[], Iterable[tuple[str, object]]]",
        vars(poe1_hash)["_builders"],
    )
    names = {name for name, _ in builders()}

    assert {"maps", "map-series", "atlas-nodes"} <= names
    assert "lua-mercenaries" in names
