"""Project playable world areas and their client-specific map annotations."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from typing_extensions import override

from pypoe.export.render import ExporterResult
from pypoe.wiki.columns import ColumnMap, project
from pypoe.wiki.game_id import game_id
from pypoe.wiki.model import Record
from pypoe.wiki.parser_base import WikiParser
from pypoe.wiki.selection import Row, TableSelection

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pypoe.export.options import BuilderOptions


class AreaBuilder(TableSelection, WikiParser):
    table_name: ClassVar[str] = "WorldAreas.datc64"
    _COPY_KEYS: ClassVar[ColumnMap]

    def _available(self, area: Row, key: str, pages: ExporterResult) -> bool:
        del self, area, key, pages
        raise NotImplementedError

    def _annotate(self, area: Row, record: Record) -> None:
        del self, area, record
        raise NotImplementedError

    @override
    def export(self, parsed_args: BuilderOptions, areas: Sequence[Row]) -> ExporterResult:
        pages = ExporterResult()
        for area in areas:
            key = game_id(area)
            if self._available(area, key, pages):
                record = Record("area", key, project(area, self._COPY_KEYS))
                self._annotate(area, record)
                record.emit(pages, self.schema, parsed_args)
        return pages
