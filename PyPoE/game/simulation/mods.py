"""Select stat translations for Mods.dat records from a RelationalReader."""

from collections.abc import Mapping
from enum import Enum
from typing import Protocol

__all__ = ["get_mod_translation_file"]


class _ModConstants(Protocol):
    MOD_GENERATION_TYPE: type[Enum]
    MOD_TRANSLATION_MAP: Mapping[str, str]


def get_mod_translation_file(mod: Mapping[str, object], constants: _ModConstants) -> str:
    """Match names because client builds assign different numbers to the same domain.

    Returns:
        The stat description file name for the modifier.
    """
    domain = getattr(mod["Domain"], "name", None)
    if domain == "DEEPWATER_CHART" and mod["GenerationType"] == getattr(
        constants.MOD_GENERATION_TYPE, "DEEPWATER_VOYAGE_PLANNER", None
    ):
        return "deepwater_implicit_stat_descriptions.csd"
    if isinstance(domain, str):
        return constants.MOD_TRANSLATION_MAP.get(domain, "stat_descriptions.csd")
    return "stat_descriptions.csd"
