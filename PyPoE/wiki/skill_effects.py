"""Rules shared by the two skill exporters."""

from collections import OrderedDict
from collections.abc import Iterable, ValuesView

from PyPoE.game.formats.dat import DatRecord

__all__ = ["unique_effects"]


def unique_effects(effects: Iterable[DatRecord]) -> ValuesView[DatRecord]:
    """Keep the last effect for each Id, in first-seen order."""
    unique: OrderedDict[str, DatRecord] = OrderedDict()
    for effect in effects:
        unique[effect["Id"]] = effect
    return unique.values()
