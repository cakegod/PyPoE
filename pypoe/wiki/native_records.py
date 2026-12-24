"""Draft JSONL records returned by native worker commands."""

from itertools import batched
from typing import TYPE_CHECKING, ClassVar, override

import msgspec

from pypoe.export.draft import Draft
from pypoe.export.result import ExporterResult
from pypoe.game.source import native
from pypoe.support.diagnostics import Msg, console
from pypoe.wiki.game_id import data_title
from pypoe.wiki.parser_base import WikiParser
from pypoe.wiki.selection import TableSelection

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pypoe.export.options import BuilderOptions
    from pypoe.wiki.selection import Row


class DraftRecord(msgspec.Struct, array_like=True):
    row: int
    key: str
    text: str
    reason: str
    unused: bool
    placeholder: bool
    ranges: list[tuple[int, int, int]]


class NativeMonsterRows(TableSelection, WikiParser):
    table_name: ClassVar[str] = "MonsterVarieties.dat64"

    @override
    def export(self, parsed_args: BuilderOptions, monsters: Sequence[Row]) -> ExporterResult:
        pages = ExporterResult()
        if not monsters:
            console("No monsters found for the specified parameters. Quitting.", msg=Msg.warning)
            return pages
        console(f"Found {len(monsters)} monsters, parsing...")
        data = self.data_context
        decoder = msgspec.json.Decoder(DraftRecord)
        for group in batched(monsters, 250, strict=False):
            result = native.run(
                "monster-rows-worker",
                data.base_path,
                data.patch.value if data.patch else "",
                data.language,
                str(self.game),
                "lua" if parsed_args.format == "module" else parsed_args.format,
                *(str(row.rowid) for row in group),
            )
            if result.returncode:
                raise RuntimeError(result.stderr.strip().removeprefix("Error: "))
            records = decoder.decode_lines(result.stdout)
            if len(records) != len(group):
                raise RuntimeError("Incomplete monster export")
            for row, record in zip(group, records, strict=True):
                key = record.key
                if row.rowid != record.row or row["Id"] != key:
                    raise RuntimeError(f"MonsterVarieties.dat64 changed at row {row.rowid}")
                if not record.text:
                    raise RuntimeError(f"Missing draft for monster {key}")
                pages.append(
                    Draft(
                        "monsters",
                        data_title("Monster", key),
                        record.text,
                        game=self.game,
                        internal_name=key or None,
                        out_file=f"monster_{key.replace('/', '_')}.txt",
                        hold=record.reason,
                    )
                )
        return pages
