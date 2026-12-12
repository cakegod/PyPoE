"""Select game-specific constants by schema version and client distributor."""

from PyPoE.game.constants import poe1 as poe1constants
from PyPoE.game.constants import poe2 as poe2constants
from PyPoE.game.constants.shared import NumericEnum

__all__ = ["DISTRIBUTOR", "VERSION", "sequel"]


def sequel(version):
    return poe1constants if version == 1 else poe2constants


class VERSION(NumericEnum):
    """Client and schema versions. Values also serve as installation search flags."""

    STABLE = 1
    BETA = 2
    ALPHA = 4
    GENERATED = 8
    POE2 = 16
    POE2_STABLE = 32

    ALL = STABLE | BETA | ALPHA | GENERATED

    DEFAULT = STABLE


class DISTRIBUTOR(NumericEnum):
    """Distributors to include when searching for a local installation."""

    GGG = 1
    STEAM = 2
    GARENA = 4

    INTERNATIONAL = GGG | STEAM

    ALL = GGG | STEAM | GARENA

    DEFAULT = ALL
