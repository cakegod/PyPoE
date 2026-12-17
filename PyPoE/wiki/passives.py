"""Passive and alternate-passive projection shared by both games."""

import posixpath
import re
import warnings
from functools import cached_property

from PyPoE.export.options import BuilderOptions
from PyPoE.export.render import ExporterResult
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.columns import Column, ColumnMap, add_stat_ranges, project
from PyPoE.wiki.game_id import data_title, game_id
from PyPoE.wiki.images import passive_icon
from PyPoE.wiki.numeric import validate_range
from PyPoE.wiki.parser_base import ParserPrimitives
from PyPoE.wiki.selection import PassiveSelection, index_passive_graph

# Structural nodes can legitimately have no effect text.
_STRUCTURAL = frozenset(
    """is_icon_only is_jewel_socket is_ascendancy_starting_node is_atlas_starting_node
    is_multiple_choice is_multiple_choice_option is_free""".split()
)


FLAVOUR = Column(
    "FlavourText", "flavour_text", lambda v: v.replace("\n", "<br>").replace("\r", ""), when=bool
)


IDENTITY = (Column("Id", "id"), Column("Name", "name", when=bool), FLAVOUR)
REMINDERS = Column(
    "ReminderStrings", "reminder_text", lambda rows: "<br>".join(x["Text"] for x in rows), when=bool
)
BUFFS = Column(
    "PassiveSkillBuffs",
    "buff_id",
    lambda rows: ",".join(game_id(x["BuffDefinitionsKey"]) for x in rows),
    when=bool,
)


def get_translation_file(passive_id: str) -> str:
    return (
        "atlas_stat_descriptions.csd"
        if passive_id.startswith("atlas")
        else "passive_skill_stat_descriptions.csd"
    )


class PassiveBuilder(PassiveSelection[ExporterResult], ParserPrimitives):
    game: int
    table_name = "PassiveSkills.datc64"
    _COPY_KEYS: ColumnMap
    _exclude_prefixes: tuple[str, ...] = ()

    def export(self, parsed_args: BuilderOptions, passives) -> ExporterResult:
        self.parsed_args = parsed_args
        pages = ExporterResult()
        rows = []
        for row in self._apply_filter(parsed_args, passives):
            if self.game == 1 and self.table_name == "AlternatePassiveSkills.datc64":
                rows.append(row)
                continue
            if not row["Id"] or not row["Name"]:
                pages.skipped.append(
                    (row["Id"] or row["Name"] or "?", "Missing passive ID or name")
                )
                continue
            if row["Name"].startswith(("[DNT", "[UNUSED")) or game_id(row).startswith(
                self._exclude_prefixes
            ):
                continue
            if self.game == 1 and row["IsProxyPassive"]:
                continue
            rows.append(row)
        if not rows:
            console("No passives found for the specified parameters. Quitting.", msg=Msg.warning)
            return pages

        console(f"Found {len(rows)} passives, processing...")
        self._image_init(parsed_args)
        increment = max(len(rows) // 100, 100)
        for number, row in enumerate(rows, 1):
            passive_id = game_id(row)
            if number % increment == 0:
                console(f"Processing passive {passive_id} at {number}")
            self.page_issues = [] if self.game == 2 else None
            fields = self._infobox(row)
            if self.page_issues is not None:
                self._validate(fields, self.page_issues)
            pages.add_template(
                self.game,
                "passive",
                fields,
                parsed_args,
                title=data_title("Passive Skill", passive_id),
                out_file=f"passive_skill_{passive_id}.txt",
                hold=". ".join(self.page_issues or ()),
            )
        return pages

    def _infobox(self, passive) -> dict[str, object]:
        raise NotImplementedError

    def _validate(self, fields, issues):
        for key in ("flavour_text", "reminder_text", "stat_text"):
            if any(marker in str(fields.get(key, "")) for marker in ("[DNT", "[UNUSED")):
                issues.append(f"Client marks passive {key} as unfinished or unused")
                del fields[key]
        if not fields.get("stat_text") and _STRUCTURAL.isdisjoint(fields):
            issues.append("No passive description in the client")

    def _check_stat_slots(self, passive, count: int) -> None:
        # The values live in fixed columns, separately from the variable-length
        # list of stat links. Never assign a leftover amount to another stat.
        if self.page_issues is None:
            return
        for key in passive.keys():  # noqa: SIM118 - DatRecord iterates values, not columns.
            slot = re.fullmatch(r"Stat(\d+)(?:Value|Min|Max)", key)
            if slot and int(slot[1]) > count and passive[key]:
                self.page_issues.append(f"{key} is {passive[key]} but has no stat ID")

    def _stat_text(self, stats, values, translation_file):
        return "<br>".join(self._get_stats(stats, values, translation_file=translation_file))

    def _handle_icon(self, infobox: dict[str, object], passive) -> None:
        file_path = passive["Icon_DDSFile"]
        if not file_path:
            if self.page_issues is not None:
                self.page_issues.append("No passive icon in the client")
            else:
                warnings.warn(f"Icon path file not found for {game_id(passive)}: {passive['Name']}")
            return
        icon = passive_icon(file_path)
        infobox["icon"] = icon

        if self.parsed_args.store_images:
            if self.game == 2:
                directory, filename = posixpath.split(file_path)
                try:
                    data = self.file_system.get_file(posixpath.join(directory, "4k", filename))
                except FileNotFoundError:
                    data = self.file_system.get_file(file_path)
            else:
                data = self.file_system.get_file(file_path)
            self._write_dds(
                data, self._img_path / f"{icon} passive skill icon.dds", self.parsed_args
            )

    def _build_psg(self, filename: str):
        return index_passive_graph(self.file_system, filename)

    @cached_property
    def _skill_trees(self):
        return {
            game_id(row): self._build_psg(row["PassiveSkillGraph"] + ".psg")
            for row in self.rr["PassiveSkillTrees.dat64"]
        }

    def _stat_slots(self, passive, fields, prefix="", suffix=""):
        # Linked zeroes consume a slot too; aura stats follow the last link.
        links = passive["Stats" + suffix]
        if self.game == 1:
            links = links[:5]
        self._check_stat_slots(passive, len(links))
        stats, values = [], []
        for slot, link in enumerate(links, 1):
            value = passive[f"Stat{slot}Value{suffix}"]
            fields[f"{prefix}stat{slot}_id"] = stat = game_id(link)
            fields[f"{prefix}stat{slot}_value"] = value
            stats.append(stat)
            values.append(value)
        return stats, values

    def _buffs(self, passive, fields, slot, prefix="", text=""):
        for buff in passive["BuffsHardmode" if prefix else "PassiveSkillBuffs"]:
            if self.game == 1:
                definition = buff["BuffDefinitionsKey"]
                binary = definition["Binary_StatsKeys"]
                stats = [game_id(stat) for stat in binary or definition["StatsKeys"]]
                values = [1] * len(stats) if binary else buff["Buff_StatValues"]
            else:
                stats = [game_id(stat) for stat in buff["BuffDefinition"]["Stats"]]
                values = buff["Buff_StatValues"]
            for stat, value in zip(stats, values, strict=self.game == 2):
                fields[f"{prefix}stat{slot}_id"] = stat
                fields[f"{prefix}stat{slot}_value"] = value
                slot += 1
            line = self._stat_text(stats, values, "passive_skill_aura_stat_descriptions.csd")
            if buff["AuraRadius"]:
                radius = buff["AuraRadius"] / 10
                line = re.sub(r"\[\[Nearby\|?([^]]*)]]", rf"{{{{Radius|\1|{radius}m}}}}", line)
            text = f"{text}<br>{line}" if text else line
        return text


class AlternatePassives(PassiveBuilder):
    table_name = "AlternatePassiveSkills.datc64"

    def _infobox(self, passive) -> dict[str, object]:
        fields = project(passive, self._COPY_KEYS)
        if self.page_issues is not None:
            try:
                if "random_stats_min" not in fields:
                    raise ValueError("Incomplete random_stats range")
                validate_range({k: str(v) for k, v in fields.items()}, "random_stats")
            except ValueError as exc:
                self.page_issues.append(str(exc))
        for size in passive["PassiveType"]:
            if size == self._constants.PASSIVE_SKILL_SIZES.KEYSTONE:
                fields["is_keystone"] = True
            elif size == self._constants.PASSIVE_SKILL_SIZES.NOTABLE:
                fields["is_notable"] = True
        self._handle_icon(fields, passive)

        links = passive["StatsKeys"]
        stats = [game_id(stat) for stat in (links[:2] if self.game == 1 else links)]
        self._check_stat_slots(passive, len(stats))
        values = [
            (passive[f"Stat{i}Min"], passive[f"Stat{i}Max"]) for i in range(1, len(stats) + 1)
        ]
        add_stat_ranges(fields, stats, values)
        file = (
            get_translation_file(game_id(passive))
            if self.game == 1
            else "passive_skill_stat_descriptions.csd"
        )
        text = self._stat_text(stats, values, file)
        if text:
            fields["stat_text"] = text
        return fields
