"""Render the class infobox and retain its client ID for matching older articles."""

from PyPoE.export.render import ExporterResult
from PyPoE.wiki.model import Record
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.selection import TableSelection


class AscendancyParser(TableSelection[ExporterResult], parser.BaseParser):
    table_name = "Ascendancy.dat"

    def export(self, parsed_args, ascendancies):
        pages = ExporterResult()
        for row in ascendancies:
            name, key = row["Name"], row["Id"]
            if row["Disabled"] or (name and not parser.visible_name(name)):
                continue
            text = (row["FlavourText"] or "").strip()
            if not key or not name or not parser.visible_name(text):
                pages.skipped.append(
                    (name or key or "?", "Missing ascendancy ID, name or usable flavour text")
                )
                continue

            # Before 1.0, the template's name was the character's internal ID.
            flavour = "<br>".join(line.strip() for line in text.splitlines())
            data = {
                "name": name if self.specification.poe2_patch else key,
                "flavour_text": f"''{flavour}''",
            }
            Record("ascendancy", key, data, title=name, file_label=key).emit(
                pages, self.schema, parsed_args
            )
        return pages
