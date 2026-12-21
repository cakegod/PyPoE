"""Rules shared by the two skill exporters."""

from collections.abc import Container, Iterable, Mapping, Sequence, ValuesView
from dataclasses import dataclass
from functools import cached_property
from typing import ClassVar, override

from pypoe.export.render import ExporterResult
from pypoe.game.formats.dat import DatRecord
from pypoe.game.formats.stat_filters import StatFilterFile
from pypoe.support.diagnostics import console
from pypoe.wiki.description_tags import strip_keywords
from pypoe.wiki.game_id import game_id
from pypoe.wiki.model import Record
from pypoe.wiki.parser_base import WikiParser
from pypoe.wiki.selection import Row, TableSelection, select_indexed_rows
lazy from pypoe.export.options import BuilderOptions
lazy from pypoe.wiki.skill_progression import StatBlock


def unique_effects(effects: Iterable[DatRecord]) -> ValuesView[DatRecord]:
    """Keep the last effect for each Id, in first-seen order.

    Returns:
        The computed value."""
    return {game_id(effect): effect for effect in effects}.values()


def load_skill_filters(parser: WikiParser) -> StatFilterFile:
    filters = StatFilterFile()
    filters.read(
        parser.file_system.get_file("Metadata/StatDescriptions/skillpopup_stat_filters.txt")
    )
    return filters


@dataclass(slots=True)
class _SkillExportState:
    embedded: Container[object]
    exact: bool
    key: str = "GrantedEffects"
    active_name: str | None = None


class SkillProjection(WikiParser):
    """Use the same field order for standalone effects and embedded gem skills."""

    @cached_property
    def skill_stat_filter(self) -> StatFilterFile:
        return load_skill_filters(self)

    def _write_stats(
        self, fields: dict[str, object], pairs: Iterable[tuple[str, object]], prefix: str, /
    ) -> None:
        self._write_stat_rows(fields, pairs, prefix)

    @staticmethod
    def _write_stat_rows(
        fields: dict[str, object], pairs: Iterable[tuple[str, object]], prefix: str, /
    ) -> None:
        for i, (stat, value) in enumerate(pairs, 1):
            fields[f"{prefix}stat{i}_id"] = stat
            fields[f"{prefix}stat{i}_value"] = value

    def _write_block(
        self,
        fields: dict[str, object],
        block: StatBlock,
        prefix: str | None = None,
        *,
        support: bool = False,
    ) -> None:
        self.schema.skills.write(fields, block.fields, prefix, support=support)
        if bool(bool(prefix) and block.lines):
            fields[prefix + "stat_text"] = strip_keywords(self._format_lines(block.lines))
        self._write_stats(fields, block.values, prefix or "static_")


class SkillBuilder(TableSelection, SkillProjection):
    table_name: ClassVar[str] = "GrantedEffects.dat64"
    standalone_only: ClassVar[bool] = False

    @override
    def by_name(self, parsed_args: BuilderOptions) -> ExporterResult:
        active = select_indexed_rows(
            self.rr["ActiveSkills.dat64"], "DisplayedName", parsed_args.name
        )
        index = self._index_for(self.table_name, "ActiveSkill")
        effects: list[DatRecord] = []
        for row in active:
            if bool(isinstance(row, DatRecord) and row["DisplayedName"]):
                effects.extend(index.get(row, ()))
        return self.export(parsed_args, list(unique_effects(effects)))

    def _project_skill(
        self, skill: DatRecord | Mapping[str, object], record: Record, parsed_args: BuilderOptions
    ) -> None:
        del skill, record, parsed_args
        raise NotImplementedError(f"{type(self).__name__} must implement _project_skill")

    def _export_skill(
        self,
        skill: DatRecord | Mapping[str, object],
        parsed_args: BuilderOptions,
        pages: ExporterResult,
        state: _SkillExportState,
    ) -> bool:
        """Project one candidate; return whether it needs name/id bookkeeping.

        Returns:
            Whether the candidate was projected.

        Raises:
            ValueError: The candidate is malformed or fails an exact projection check.
        """
        skill_id = game_id(skill)
        if not bool(skill_id.strip()):
            where = skill.rowid if isinstance(skill, DatRecord) else type(skill).__name__
            raise ValueError(f"Missing skill ID at row {where}")
        state.key = skill_id
        if bool(state.embedded) and skill in state.embedded:
            pages.skipped.append((skill_id, "Gem effect; use pypoe gem export NAME"))
            return False
        record = Record("skill", skill_id)
        self._project_skill(skill, record, parsed_args)
        if bool(not self.standalone_only and state.exact and record.issues):
            raise ValueError(". ".join(record.issues))
        if "skill_id" not in record.fields and not self.standalone_only and not state.exact:
            pages.skipped.append((skill_id, ". ".join(record.issues) or "Missing skill level data"))
            return False
        if record.fields.get("skill_id") != skill_id:
            raise ValueError("Missing or incorrect skill_id")
        record.emit(pages, self.schema, parsed_args)
        if bool(state.exact and pages.failures):
            raise ValueError(pages.failures[-1][1])
        active_name = record.fields.get("active_skill_name")
        state.active_name = active_name if isinstance(active_name, str) else None
        return True

    @override
    def export(
        self, parsed_args: BuilderOptions, skills: Sequence[Row | Mapping[str, object]]
    ) -> ExporterResult:
        self._image_init(parsed_args=parsed_args)
        console(f"Found {len(skills)} skills, parsing...")
        pages = ExporterResult()
        ids = set(getattr(parsed_args, "id", None) or ())
        names = set(getattr(parsed_args, "name", None) or ())
        exact = bool(names or ids)
        # PoE 1 may select by gem ID rather than the resulting active skill name.
        embedded: Container[object] = (
            self._index_for("GemEffects.dat64", "GrantedEffect")
            if bool(self.standalone_only and skills)
            else ()
        )
        for candidate in skills:
            if not isinstance(candidate, (DatRecord, Mapping)):
                pages.failures.append((str(candidate), "Expected a DAT record"))
                continue
            skill: DatRecord | Mapping[str, object] = candidate
            state = _SkillExportState(embedded=embedded, exact=exact)
            try:
                exported = self._export_skill(skill, parsed_args, pages, state)
            except Exception as exc:
                if exact:
                    raise ValueError(
                        f"Cannot export {state.key}: {exc}. Refusing a partial export."
                    ) from exc
                pages.failures.append((state.key, f"{type(exc).__name__}: {exc}"))
                continue
            if not exported:
                continue
            if state.active_name is not None:
                names.discard(state.active_name)
            ids.discard(state.key)
        # A name may resolve to both a standalone effect and a gem.
        if bool(self.standalone_only and (missing := names | ids)):
            hint = " For gem effects, use pypoe gem export NAME." if bool(pages.skipped) else ""
            raise ValueError(f"No standalone skill for {', '.join(sorted(missing))}.{hint}")
        return pages
