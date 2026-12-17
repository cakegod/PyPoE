"""Parse skill popup rules from Metadata/StatDescriptions/skillpopup_stat_filters.txt."""

import re
from dataclasses import dataclass

from PyPoE.game.formats.common import AbstractFileReadOnly, ReadBuffer


@dataclass(slots=True, eq=False)
class SkillEntry:
    skill_id: str
    translation_file_path: str
    stats: list[str]


class StatFilterFile(AbstractFileReadOnly[None]):
    """Expand $group references in client display order."""

    _section = re.compile(
        r'^(?:group (?P<group>\w+)|(?P<skill>\w+) "(?P<file>[\w/.]+)")[\r\n]+'
        r"^{(?P<contents>[^}]*)^}",
        re.MULTILINE,
    )

    groups: dict[str, list[str]]
    skills: dict[str, SkillEntry]

    def _read(self, buffer: ReadBuffer) -> None:
        self.groups = {}
        self.skills = {}
        for section in self._section.finditer(buffer.read().decode("utf-16")):
            contents = re.findall(r"[\w$]+", section["contents"])
            if group := section["group"]:
                self.groups[group] = contents
                continue
            stats = []
            for stat in contents:
                if stat.startswith("$"):
                    stats.extend(self.groups[stat[1:]])
                else:
                    stats.append(stat)
            skill = section["skill"]
            self.skills[skill] = SkillEntry(skill, section["file"], stats)
