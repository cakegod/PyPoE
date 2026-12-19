"""Client distributors searched for a local installation."""

from PyPoE.support.enums import NumericEnum


class DISTRIBUTOR(NumericEnum):
    """Distributors to include when searching for a local installation."""

    GGG = 1
    STEAM = 2
    GARENA = 4

    INTERNATIONAL = GGG | STEAM

    ALL = GGG | STEAM | GARENA

    DEFAULT = ALL
