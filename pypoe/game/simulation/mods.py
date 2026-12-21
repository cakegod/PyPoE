"""Select stat translations for Mods.dat records from a RelationalReader."""

from typing import Protocol
lazy from collections.abc import Mapping
lazy from enum import Enum

lazy from pypoe.game.formats.dat import DatRecord

__all__ = ["ModConstants", "get_mod_translation_file"]


class ModConstants(Protocol):
    ModGenerationType: type[Enum]
    MOD_TRANSLATION_MAP: Mapping[str, str]


def get_mod_translation_file(mod: DatRecord | Mapping[str, object], constants: ModConstants) -> str:
    """Match names because client builds assign different numbers to the same domain.

    Returns:
        The stat description file name for the modifier.
    """
    domain = getattr(mod["Domain"], "name", None)
    if domain == "DEEPWATER_CHART" and mod["GenerationType"] == getattr(
        constants.ModGenerationType, "DEEPWATER_VOYAGE_PLANNER", None
    ):
        return "deepwater_implicit_stat_descriptions.csd"
    if isinstance(domain, str):
        return constants.MOD_TRANSLATION_MAP.get(domain, "stat_descriptions.csd")
    return "stat_descriptions.csd"
