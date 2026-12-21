"""Render the class infobox and retain its client ID for matching older articles."""

from collections.abc import Iterable, Mapping
from typing import ClassVar, TypeGuard, override

from pypoe.export.render import ExporterResult
from pypoe.game.formats.dat import DatRecord, IndexResult
from pypoe.wiki.model import Record
from pypoe.wiki.poe2 import parser
from pypoe.wiki.selection import TableSelection
lazy from pypoe.export.options import BuilderOptions


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _cell(row: object, key: str) -> object:
    if isinstance(row, DatRecord):
        return row.get(key)
    if _is_mapping(row):
        return row.get(key)
    if isinstance(row, IndexResult) and len(row) == 1:
        return _cell(row.only(), key)
    return None


class AscendancyParser(TableSelection, parser.BaseParser):
    table_name: ClassVar[str] = "Ascendancy.dat"

    @override
    def export(self, parsed_args: BuilderOptions, ascendancies: Iterable[object]) -> ExporterResult:
        pages = ExporterResult()
        for row in ascendancies:
            raw_name, raw_key = _cell(row, "Name"), _cell(row, "Id")
            name = raw_name if isinstance(raw_name, str) else ""
            key = raw_key if isinstance(raw_key, str) else ""
            raw_text = _cell(row, "FlavourText")
            text = (raw_text if isinstance(raw_text, str) else "").strip()
            if bool(_cell(row, "Disabled")) or (bool(name) and not parser.visible_name(name)):
                continue
            if not bool(key) or not bool(name) or not parser.visible_name(text):
                pages.skipped.append(
                    (name or key or "?", "Missing ascendancy ID, name or usable flavour text")
                )
                continue

            # Before 1.0, the template's name was the character's internal ID.
            flavour = "<br>".join(line.strip() for line in text.splitlines())
            data: dict[str, object] = {
                "name": name if bool(self.specification.poe2_patch) else key,
                "flavour_text": f"''{flavour}''",
            }
            Record("ascendancy", key, data, title=name, file_label=key).emit(
                pages, self.schema, parsed_args
            )
        return pages
