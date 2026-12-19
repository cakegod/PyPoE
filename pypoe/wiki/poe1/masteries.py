"""Parses out masteries into formats that are useful for the wiki"""

from __future__ import annotations

import posixpath
import warnings
from typing import TYPE_CHECKING, ClassVar, TypeGuard, cast

from typing_extensions import override

from pypoe.export.render import ExporterResult
from pypoe.game.formats.dat import DatRecord, IndexResult
from pypoe.support.diagnostics import Msg, console
from pypoe.wiki.game_id import game_id
from pypoe.wiki.model import Record
from pypoe.wiki.passives import add_stat_slots
from pypoe.wiki.poe1 import parser
from pypoe.wiki.poe1.parser import (
    as_row,
    index_rows,
    row_field,
    row_records,
    row_text,
)
from pypoe.wiki.selection import TableSelection, filter_ids, select_indexed_rows

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pypoe.export.options import BuilderOptions
    from pypoe.wiki.selection import Row

__all__ = []


_STAT_PAIR_SIZE = 2


def _stat_value(value: object) -> TypeGuard[int | tuple[int, int]]:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if not isinstance(value, tuple):
        return False
    items = cast("tuple[object, ...]", value)
    return len(items) == _STAT_PAIR_SIZE and isinstance(items[0], int) and isinstance(items[1], int)


class MasteryParser(TableSelection, parser.BaseParser):
    table_name: ClassVar[str] = "PassiveSkillMasteryGroups.datc64"
    _PASSIVES_FILE_NAME: ClassVar[str] = "PassiveSkills.datc64"
    _parsed_args: BuilderOptions | None = None

    def _handle_icon(self, infobox: dict[str, object], mastery: Row) -> None:
        art = as_row(row_field(mastery, "Art"))
        file_path = row_text(art, "InactiveIcon") if art is not None else ""
        if not art or not file_path:
            warnings.warn(
                f"Missing mastery icon for {infobox['id']} ({infobox['name']})", stacklevel=2
            )
            return

        infobox["icon"] = icon = posixpath.basename(file_path).removesuffix(".dds")
        if self.parsed_args.store_images:
            self._write_dds(
                self.file_system.get_file(file_path),
                self._img_path / f"{icon} mastery icon.dds",
                self.parsed_args,
            )

    @override
    def by_name(self, parsed_args: BuilderOptions) -> ExporterResult:
        table = self.rr[self._PASSIVES_FILE_NAME]
        passives = select_indexed_rows(table, "Name", parsed_args.name)
        groups: dict[str, Row] = {}
        for row in passives:
            group = row_field(row, "MasteryGroup")
            if isinstance(group, (DatRecord, IndexResult)):
                groups[game_id(group)] = group
        return self.export(parsed_args, list(groups.values()))

    @override
    def export(self, parsed_args: BuilderOptions, masteries: Sequence[Row], /) -> ExporterResult:
        r = ExporterResult()
        if parsed_args.re_id:
            masteries = list(filter_ids(masteries, parsed_args.re_id))

        if not masteries:
            console(
                "No masteries found for the specified parameters. Quitting.",
                msg=Msg.warning,
            )
            return r

        by_group = self._index_for(self._PASSIVES_FILE_NAME, "MasteryGroup")
        console(f"Found {len(masteries)} masteries, processing...")

        self._parsed_args = parsed_args
        self._image_init(parsed_args)

        for mastery in masteries:
            key = game_id(mastery)
            passives = index_rows(by_group, mastery)
            if not passives:
                r.skipped.append((key, "No linked passive skill"))
                continue
            infobox: dict[str, object] = {"id": key, "name": row_text(passives[0], "Name")}
            self._handle_icon(infobox, mastery)

            for index, effect in enumerate(row_records(mastery, "MasteryEffects"), 1):
                prefix = f"effect{index}_"
                infobox[prefix + "id"] = game_id(effect)
                stats, raw_values = add_stat_slots(
                    effect, infobox, row_records(effect, "Stats"), prefix
                )
                values: list[int | tuple[int, int]] = [
                    value for value in raw_values if _stat_value(value)
                ]
                infobox[prefix + "stat_text"] = "<br>".join(
                    self._get_stats(
                        stats, values, translation_file="passive_skill_stat_descriptions.csd"
                    )
                )

            Record("mastery", key, infobox).emit(r, self.schema, parsed_args)

        return r
