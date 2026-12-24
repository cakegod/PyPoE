"""Select modifier rows from either game for native projection."""

from typing import ClassVar, override

from pypoe.wiki.parser_base import WikiParser
from pypoe.wiki.selection import Row, TableSelection, filter_ids
lazy from pypoe.export.options import BuilderOptions
lazy from pypoe.export.result import ExporterResult


class ModBuilder(TableSelection, WikiParser):
    _merge_custom_translations: ClassVar[bool] = True
    table_name: ClassVar[str] = "Mods.datc64"

    @override
    def by_filter(self, parsed_args: BuilderOptions) -> ExporterResult:
        domain, generation, mode = (
            parsed_args.domain,
            parsed_args.generation_type,
            parsed_args.game_mode,
        )
        mods: list[Row] = [
            mod
            for mod in filter_ids(self.rr[self.table_name], parsed_args.re_id)
            if (not domain or getattr(mod["Domain"], "name", None) == domain)
            and (not generation or getattr(mod["GenerationType"], "name", None) == generation)
            and (mode in {None, "ALL"} or getattr(mod["GameMode"], "name", None) in {"ALL", mode})
        ]
        return self.export(parsed_args, mods)
