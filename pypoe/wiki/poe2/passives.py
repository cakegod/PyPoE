"""Adapt Goose passive records for the remaining batch, artwork and wiki callers."""

import json
import posixpath
from typing import TYPE_CHECKING, ClassVar, override

from pypoe.export.draft import Draft
from pypoe.export.result import ExporterResult
from pypoe.game.source import native
from pypoe.wiki.game_id import data_title
from pypoe.wiki.passives import PassiveBuilder
from pypoe.wiki.poe2 import parser
from pypoe.wiki.selection import filter_ids

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pypoe.export.options import BuilderOptions
    from pypoe.wiki.selection import Row


class PassiveSkillParser(PassiveBuilder, parser.BaseParser):
    _records: dict[int, tuple[str, str, str]] | None = None
    _format: str = ""

    @override
    def _icon_data(self, path: str) -> bytes:
        directory, filename = posixpath.split(path)
        try:
            return super()._icon_data(posixpath.join(directory, "4k", filename))
        except FileNotFoundError:
            return super()._icon_data(path)

    @override
    def export(self, parsed_args: BuilderOptions, passives: Sequence[Row], /) -> ExporterResult:
        self._store_parsed_args(parsed_args)
        if self._records is None or self._format != parsed_args.format:
            data = self.data_context
            result = native.run(
                "passive-worker",
                data.base_path,
                data.patch.value if data.patch else "",
                data.language,
                self.table_name,
                parsed_args.format,
            )
            if result.returncode:
                raise ValueError(result.stderr.strip())
            self._records = {
                row: (key, text, reason)
                for row, key, text, reason in map(json.loads, result.stdout.split("\n")[:-1])
            }
            self._format = parsed_args.format
        pages = ExporterResult()
        self._image_init(parsed_args)
        for row in filter_ids(passives, parsed_args.re_id):
            if not (record := self._records.get(row.rowid)):
                continue
            key, text, reason = record
            if not text:
                pages.skipped.append((key, reason))
                continue
            if row["Id"] != key:
                raise ValueError(f"Passive table changed at row {row.rowid}")
            if parsed_args.store_images:
                self._handle_icon({}, row)
            pages.append(
                Draft(
                    "passives",
                    data_title("Passive Skill", key),
                    text,
                    internal_name=key,
                    out_file=f"passive_skill_{key}.txt",
                    hold=reason,
                )
            )
        return pages


class AlternatePassiveSkillParser(PassiveSkillParser):
    table_name: ClassVar[str] = "AlternatePassiveSkills.datc64"
