"""Rules shared by the two skill exporters."""

from collections.abc import Iterable, Mapping, Sequence, ValuesView
from functools import cached_property
from typing import ClassVar

from typing_extensions import override

from PyPoE.export.options import BuilderOptions
from PyPoE.export.render import ExporterResult
from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.formats.stat_filters import StatFilterFile
from PyPoE.support.diagnostics import console
from PyPoE.wiki.description_tags import strip_keywords
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.model import Record
from PyPoE.wiki.parser_base import WikiParser
from PyPoE.wiki.selection import Row, TableSelection, select_indexed_rows
from PyPoE.wiki.skill_progression import StatBlock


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
        if prefix and block.lines:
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
            if isinstance(row, DatRecord) and row["DisplayedName"]:
                effects.extend(index.get(row, ()))
        return self.export(parsed_args, list(unique_effects(effects)))

    def _project_skill(
        self, skill: DatRecord | Mapping[str, object], record: Record, parsed_args: BuilderOptions
    ) -> None:
        del skill, record, parsed_args
        raise NotImplementedError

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
        embedded = (
            self._index_for("GemEffects.dat64", "GrantedEffect")
            if self.standalone_only and skills
            else ()
        )
        for candidate in skills:
            key = "GrantedEffects"
            if not isinstance(candidate, (DatRecord, Mapping)):
                pages.failures.append((str(candidate), "Expected a DAT record"))
                continue
            skill: DatRecord | Mapping[str, object] = candidate
            try:
                skill_id = game_id(skill)
                if not skill_id.strip():
                    where = skill.rowid if isinstance(skill, DatRecord) else type(skill).__name__
                    msg = f"Missing skill ID at row {where}"
                    raise ValueError(msg)
                key = skill_id
                if embedded and skill in embedded:
                    pages.skipped.append((key, "Gem effect; use pypoe gem export NAME"))
                    continue
                record = Record("skill", key)
                self._project_skill(skill, record, parsed_args)
                if not self.standalone_only and exact and record.issues:
                    raise ValueError(". ".join(record.issues))
                if "skill_id" not in record.fields and not self.standalone_only and not exact:
                    pages.skipped.append(
                        (key, ". ".join(record.issues) or "Missing skill level data")
                    )
                    continue
                if record.fields.get("skill_id") != key:
                    msg = "Missing or incorrect skill_id"
                    raise ValueError(msg)
                record.emit(pages, self.schema, parsed_args)
                if exact and pages.failures:
                    raise ValueError(pages.failures[-1][1])
                active_name = record.fields.get("active_skill_name")
                if isinstance(active_name, str):
                    names.discard(active_name)
                ids.discard(key)
            except Exception as exc:
                if exact:
                    msg = f"Cannot export {key}: {exc}. Refusing a partial export."
                    raise ValueError(msg) from exc
                pages.failures.append((key, f"{type(exc).__name__}: {exc}"))
        # A name may resolve to both a standalone effect and a gem.
        if self.standalone_only and (missing := names | ids):
            hint = " For gem effects, use pypoe gem export NAME." if pages.skipped else ""
            msg = f"No standalone skill for {', '.join(sorted(missing))}.{hint}"
            raise ValueError(msg)
        return pages
