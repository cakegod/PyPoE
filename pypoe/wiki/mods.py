"""Modifier grants, spawn weights and publication shared by both games."""

from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import ClassVar, TypeGuard, cast, override

from pypoe.export.render import ExporterResult
from pypoe.game.formats.dat import DatRecord, IndexResult
from pypoe.support.diagnostics import Msg, console
from pypoe.wiki.columns import ColumnMap, add_weights, project
from pypoe.wiki.game_id import game_id
from pypoe.wiki.model import Record
from pypoe.wiki.parser_base import WikiParser
from pypoe.wiki.selection import Row, TableSelection, filter_ids
lazy from pypoe.export.options import BuilderOptions


def _is_object_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _records(value: object) -> list[DatRecord | Mapping[str, object]]:
    if isinstance(value, DatRecord):
        return [value]
    if isinstance(value, Mapping):
        return [cast("Mapping[str, object]", value)]
    if isinstance(value, IndexResult):
        return list(value)
    if _is_object_list(value):
        return [item for item in value if isinstance(item, (DatRecord, Mapping))]
    return []


def _integers(value: object) -> list[int]:
    if isinstance(value, IndexResult):
        return [item for item in cast("Iterable[object]", value) if type(item) is int]
    if _is_object_list(value):
        return [item for item in value if type(item) is int]
    if type(value) is int:
        return [value]
    return []


class ModBuilder(TableSelection, WikiParser):
    _merge_custom_translations: ClassVar[bool] = True
    _COPY_KEYS: ClassVar[ColumnMap]
    table_name: ClassVar[str] = "Mods.datc64"
    page_issues: list[str] | None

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
            if (not bool(domain) or getattr(mod["Domain"], "name", None) == domain)
            and (not bool(generation) or getattr(mod["GenerationType"], "name", None) == generation)
            and (mode in {None, "ALL"} or getattr(mod["GameMode"], "name", None) in {"ALL", mode})
        ]
        return self.export(parsed_args, mods)

    def _grants(self, mod: Row, fields: dict[str, object], skills: Collection[str]) -> list[object]:
        buffs = [*_records(mod["BuffTemplate"]), *_records(mod.get("BuffTemplate2"))]
        if len(buffs) > 1 and self.page_issues is not None:
            self.page_issues.append("Multiple granted buffs cannot share one wiki field")
        if bool(buffs):
            definition = buffs[0].get(self.schema.buff_definition)
            if isinstance(definition, (DatRecord, Mapping)):
                fields["granted_buff_id"] = game_id(cast("object", definition))
                fields["granted_buff_value"] = buffs[0]["AuraRadius"]
        if bool(skills):
            fields["granted_skill"] = ", ".join(skills)
        return [stat for buff in buffs for stat in _records(buff["StatsKey"])]

    def _effects(self, mod: Row, record: Record) -> None:
        del mod, record
        raise NotImplementedError(f"{type(self).__name__} must implement _effects")

    def _weights(
        self, mod: Row, fields: dict[str, object], prices: dict[str, dict[str, object]]
    ) -> None:
        del prices
        tags = _records(mod[self.schema.spawn_tags])
        add_weights(fields, "spawn", tags, _integers(mod["SpawnWeight_Values"]))

    @override
    def export(self, parsed_args: BuilderOptions, mods: Sequence[Row]) -> ExporterResult:
        pages = ExporterResult()
        if not bool(mods):
            console("No modifiers found.", msg=Msg.warning)
            return pages
        console(f"Found {len(mods)} mods. Processing...")
        prices: dict[str, dict[str, object]] = {}
        for mod in mods:
            record = Record("mod", game_id(mod), project(mod, self._COPY_KEYS))
            self.page_issues = record.issues
            self._effects(mod, record)
            self._weights(mod, record.fields, prices)
            record.emit(pages, self.schema, parsed_args)
        return pages
