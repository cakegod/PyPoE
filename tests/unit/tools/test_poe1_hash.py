"""Tests for the PoE 1 page gate."""

from collections.abc import Callable, Iterable
from typing import cast

from tools.release import poe1_hash


def test_gate_covers_all_map_outputs() -> None:
    builders = cast(
        "Callable[[], Iterable[tuple[str, object]]]",
        object.__getattribute__(poe1_hash, "_builders"),
    )
    names = {name for name, _ in builders()}

    assert {"maps", "map-series", "atlas-nodes"} <= names
    assert "lua-mercenaries" in names
