"""Select PoE 1 modifier rows for the native draft worker."""

from itertools import batched
from typing import TYPE_CHECKING, override

import msgspec

from pypoe.export.draft import Draft
from pypoe.export.result import ExporterResult
from pypoe.game.source import native
from pypoe.support.diagnostics import Msg, console
from pypoe.wiki.game_id import data_title
from pypoe.wiki.mods import ModBuilder
from pypoe.wiki.native_records import DraftRecord
from pypoe.wiki.poe1 import parser

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pypoe.export.options import BuilderOptions
    from pypoe.wiki.selection import Row


class ModParser(ModBuilder, parser.BaseParser):
    @override
    def export(self, parsed_args: BuilderOptions, mods: Sequence[Row], /) -> ExporterResult:
        self._store_parsed_args(parsed_args)
        pages = ExporterResult()
        if not mods:
            console("No modifiers found.", msg=Msg.warning)
            return pages
        console(f"Found {len(mods)} mods. Processing...")
        data = self.data_context
        decoder = msgspec.json.Decoder(DraftRecord)
        for group in batched(mods, 250, strict=False):
            result = native.run(
                "mod-rows-worker",
                data.base_path,
                data.patch.value if data.patch else "",
                data.language,
                "lua" if parsed_args.format == "module" else parsed_args.format,
                *(str(row.rowid) for row in group),
            )
            if result.returncode:
                raise RuntimeError(result.stderr.strip().removeprefix("Error: "))
            records = decoder.decode_lines(result.stdout)
            if len(records) != len(group):
                raise RuntimeError("Incomplete modifier export")
            for row, record in zip(group, records, strict=True):
                key = record.key
                if row.rowid != record.row or row["Id"] != key:
                    raise RuntimeError(f"Mods.datc64 changed at row {row.rowid}")
                if not record.text:
                    raise RuntimeError(f"Missing draft for modifier {key}")
                pages.append(
                    Draft(
                        "mods",
                        data_title("Modifier", key),
                        record.text,
                        game=1,
                        internal_name=key,
                        out_file=f"mod_{key}.txt",
                        hold=record.reason,
                    )
                )
        return pages
