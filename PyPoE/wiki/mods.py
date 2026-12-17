"""Modifier grants, spawn weights and publication shared by both games."""

from PyPoE.export.options import BuilderOptions
from PyPoE.export.render import ExporterResult
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.columns import ColumnMap, add_weights, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.model import Record
from PyPoE.wiki.parser_base import WikiParser
from PyPoE.wiki.selection import ColumnPattern, TableSelection


class ModBuilder(TableSelection, WikiParser):
    _merge_custom_translations = True
    _COPY_KEYS: ColumnMap

    table_name = "Mods.datc64"

    def by_filter(self, parsed_args: BuilderOptions) -> ExporterResult:
        pattern = ColumnPattern.compile("Id", parsed_args.re_id)
        domain, generation, mode = (
            parsed_args.domain,
            parsed_args.generation_type,
            parsed_args.game_mode,
        )
        mods = [
            mod
            for mod in self.rr[self.table_name]
            if (pattern is None or pattern.matches(mod))
            and (not domain or getattr(mod["Domain"], "name", None) == domain)
            and (not generation or getattr(mod["GenerationType"], "name", None) == generation)
            and (mode in (None, "ALL") or getattr(mod["GameMode"], "name", None) in ("ALL", mode))
        ]
        return self.export(parsed_args, mods)

    def _grants(self, mod, fields, skills):
        extra = mod["BuffTemplate2"] if "BuffTemplate2" in mod.keys() else ()  # noqa: SIM118
        buffs = [buff for buff in (mod["BuffTemplate"], *extra) if buff is not None]
        if len(buffs) > 1 and self.page_issues is not None:
            self.page_issues.append("Multiple granted buffs cannot share one wiki field")
        elif buffs and (definition := buffs[0][self.schema.buff_definition]):
            fields["granted_buff_id"] = game_id(definition)
            fields["granted_buff_value"] = buffs[0]["AuraRadius"]
        if skills:
            fields["granted_skill"] = ", ".join(skills)
        return [stat for buff in buffs for stat in buff["StatsKey"]]

    def _effects(self, mod, record: Record) -> None:
        raise NotImplementedError

    def _weights(self, mod, fields, prices):
        add_weights(fields, "spawn", mod[self.schema.spawn_tags], mod["SpawnWeight_Values"])

    def export(self, parsed_args, mods):
        pages = ExporterResult()
        if not mods:
            console("No modifiers found.", msg=Msg.warning)
            return pages
        console(f"Found {len(mods)} mods. Processing...")
        prices = {}
        for mod in mods:
            record = Record("mod", game_id(mod), project(mod, self._COPY_KEYS))
            self._effects(mod, record)
            self._weights(mod, record.fields, prices)
            record.emit(pages, self.schema, parsed_args)
        return pages
