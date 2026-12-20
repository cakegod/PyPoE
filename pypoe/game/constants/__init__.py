"""Select game-specific constants by schema version and client distributor."""

lazy from types import ModuleType

from pypoe.game.constants import poe1 as poe1constants
from pypoe.game.constants import poe2 as poe2constants
from pypoe.support.distributor import DISTRIBUTOR
from pypoe.support.enums import NumericEnum

__all__ = ["DISTRIBUTOR", "VERSION", "sequel"]


def sequel(version: int) -> ModuleType:
    return poe1constants if version == 1 else poe2constants


class VERSION(NumericEnum):
    """Built-in DAT layouts. Use load_for_poe2_patch to select a PoE 2 build."""

    GENERATED = 8
    POE2 = 16
    DEFAULT = GENERATED
