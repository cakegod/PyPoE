"""Rules shared by the two skill exporters."""

from collections.abc import Iterable, ValuesView
from functools import cached_property

from PyPoE.export.render import ExporterResult
from PyPoE.game.formats.dat import DatRecord
from PyPoE.game.formats.stat_filters import StatFilterFile
from PyPoE.support.diagnostics import console
from PyPoE.wiki.description_tags import strip_keywords
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.model import Record
from PyPoE.wiki.parser_base import WikiParser
from PyPoE.wiki.selection import TableSelection, select_indexed_rows


def unique_effects(effects: Iterable[DatRecord]) -> ValuesView[DatRecord]:
    """Keep the last effect for each Id, in first-seen order."""
    return {game_id(effect): effect for effect in effects}.values()


def load_skill_filters(parser) -> StatFilterFile:
    filters = StatFilterFile()
    filters.read(
        parser.file_system.get_file("Metadata/StatDescriptions/skillpopup_stat_filters.txt")
    )
    return filters


class SkillProjection(WikiParser):
    """Use the same field order for standalone effects and embedded gem skills."""

    skill_stat_filter = cached_property(load_skill_filters)

    def _write_stats(self, fields, pairs, prefix, /):
        for i, (stat, value) in enumerate(pairs, 1):
            fields[f"{prefix}stat{i}_id"] = stat
            fields[f"{prefix}stat{i}_value"] = value

    def _write_block(self, fields, block, prefix=None, *, support=False):
        self.schema.skills.write(fields, block.fields, prefix, support=support)
        if prefix and block.lines:
            fields[prefix + "stat_text"] = strip_keywords(self._format_lines(block.lines))
        self._write_stats(fields, block.values, prefix or "static_")


class SkillBuilder(TableSelection, SkillProjection):
    table_name = "GrantedEffects.dat64"
    standalone_only = False

    def by_name(self, parsed_args):
        active = select_indexed_rows(
            self.rr["ActiveSkills.dat64"], "DisplayedName", parsed_args.name
        )
        index = self._index_for(self.table_name, "ActiveSkill")
        effects = unique_effects(
            effect for row in active if row["DisplayedName"] for effect in index.get(row, ())
        )
        return self.export(parsed_args, list(effects))

    def _project_skill(self, skill, record: Record, parsed_args):
        raise NotImplementedError

    def export(self, parsed_args, skills):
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
        for skill in skills:
            key = "GrantedEffects"
            try:
                skill_id = game_id(skill)
                if not skill_id.strip():
                    msg = f"Missing skill ID at row {skill.rowid}"
                    raise ValueError(msg)
                key = skill_id
                if skill in embedded:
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
                names.discard(record.fields.get("active_skill_name"))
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
