"""Select rows from one Goose rendering per table and format, across batch windows."""

from typing import TYPE_CHECKING, ClassVar, override

import msgspec

from pypoe.export.catalog import RESOURCES
from pypoe.export.draft import Draft
from pypoe.export.result import ExporterResult
from pypoe.game.source import native
from pypoe.wiki.game_id import data_title
from pypoe.wiki.poe2 import parser
from pypoe.wiki.selection import TableSelection, filter_ids

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pypoe.export.options import BuilderOptions
    from pypoe.wiki.selection import Row


class _Record(msgspec.Struct, array_like=True):
    row: int
    key: str
    text: str
    reason: str
    unused: bool
    placeholder: bool
    ranges: list[tuple[int, int, int]]


class NativeRows(TableSelection, parser.BaseParser):
    kind: ClassVar[str]
    _records: dict[int, _Record] | None = None
    _format: str = ""
    inactive_ranges: dict[str, dict[str, tuple[int, int]]]
    placeholder_names: list[str]

    def _render(self, output_format: str) -> dict[int, _Record]:
        data = self.data_context
        result = native.run(
            "draft-worker",
            data.base_path,
            data.patch.value if data.patch else "",
            data.language,
            self.table_name,
            output_format,
        )
        if result.returncode:
            raise RuntimeError(result.stderr.strip())
        decoder = msgspec.json.Decoder(_Record)
        records = {record.row: record for record in decoder.decode_lines(result.stdout)}
        if self.kind == "mod" and len(records) != self.rr[self.table_name].table_rows:
            raise RuntimeError("Incomplete modifier export")
        self.inactive_ranges = {}
        self.placeholder_names = []
        self._format = output_format
        return records

    def _save_icon(self, row: Row) -> None:
        del row
        raise ValueError(f"No icon export for {self.kind}")

    @override
    def export(self, parsed_args: BuilderOptions, rows: Sequence[Row], /) -> ExporterResult:
        self._store_parsed_args(parsed_args)
        if self._records is None or self._format != parsed_args.format:
            self._records = self._render(parsed_args.format)
        pages = ExporterResult()
        self._image_init(parsed_args)
        resource = RESOURCES[self.kind]
        stem = resource.file_stem or self.kind
        for row in filter_ids(rows, parsed_args.re_id):
            if not (record := self._records.get(row.rowid)):
                continue
            key = record.key
            if not record.text:
                pages.skipped.append((key, record.reason))
                continue
            if row["Id"] != key:
                raise ValueError(f"{self.table_name} changed at row {row.rowid}")
            if record.placeholder:
                self.placeholder_names.append(key)
            if record.ranges:
                self.inactive_ranges[key] = {f"Stat{i}": (lo, hi) for i, lo, hi in record.ranges}
            if parsed_args.store_images:
                self._save_icon(row)
            suffix = " - unused" if record.unused else ""
            pages.append(
                Draft(
                    resource.topic,
                    data_title(resource.namespace, key),
                    record.text,
                    internal_name=key,
                    out_file=f"{stem}_{key}{suffix}.txt",
                    hold=record.reason,
                    local_only="Client marks this modifier [DNT-UNUSED]" if record.unused else "",
                )
            )
        return pages
