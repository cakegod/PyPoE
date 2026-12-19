"""Tests for the PoE 1 page gate."""

from tools.release import poe1_hash


def test_gate_covers_all_map_outputs() -> None:
    names = {name for name, _ in poe1_hash._builders()}

    assert {"maps", "map-series", "atlas-nodes"} <= names
    assert "lua-mercenaries" in names
