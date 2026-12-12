"""Rules shared by the two skill exporters."""

from collections.abc import Iterable, ValuesView

from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.formats.stat_filters import StatFilterFile
from PyPoE.wiki.game_id import game_id

__all__ = ["load_skill_filters", "unique_effects"]


def unique_effects(effects: Iterable[DatRecord]) -> ValuesView[DatRecord]:
    """Keep the last effect for each Id, in first-seen order."""
    return {game_id(effect): effect for effect in effects}.values()


def load_skill_filters(parser) -> StatFilterFile:
    filters = StatFilterFile()
    filters.read(
        parser.file_system.get_file("Metadata/StatDescriptions/skillpopup_stat_filters.txt")
    )
    return filters
