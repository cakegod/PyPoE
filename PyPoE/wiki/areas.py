"""Project playable world areas and their client-specific map annotations."""

from PyPoE.export.render import ExporterResult
from PyPoE.wiki.columns import ColumnMap, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.model import Record
from PyPoE.wiki.parser_base import WikiParser
from PyPoE.wiki.selection import TableSelection


class AreaBuilder(TableSelection[ExporterResult], WikiParser):
    table_name = "WorldAreas.datc64"
    _COPY_KEYS: ColumnMap

    def _available(self, area, key, pages):
        raise NotImplementedError

    def _annotate(self, area, record: Record):
        raise NotImplementedError

    def export(self, parsed_args, areas):
        pages = ExporterResult()
        for area in areas:
            key = game_id(area)
            if self._available(area, key, pages):
                record = Record("area", key, project(area, self._COPY_KEYS))
                self._annotate(area, record)
                record.emit(pages, self.schema, parsed_args)
        return pages
