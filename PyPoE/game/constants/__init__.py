"""Select game-specific constants by schema version and client distributor."""

from types import ModuleType

from PyPoE.game.constants import poe1 as poe1constants
from PyPoE.game.constants import poe2 as poe2constants
from PyPoE.support.enums import NumericEnum
from PyPoE.support.distributor import DISTRIBUTOR

__all__ = ["DISTRIBUTOR", "VERSION", "sequel"]


def sequel(version: int) -> ModuleType:
    return poe1constants if version == 1 else poe2constants


class VERSION(NumericEnum):
    """Built-in DAT layouts. Use load_for_poe2_patch to select a PoE 2 build."""

    GENERATED = 8
    POE2 = 16
    DEFAULT = GENERATED


