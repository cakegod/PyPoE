"""Parser for skillpopup_stat_filters.txt

Parser for Metadata/StatDescriptions/skillpopup_stat_filters.txt

Public API
-------------------------------------------------------------------------------

.. autoclass:: StatFilterFile

.. autoclass:: SkillEntry
"""

import re
from collections.abc import Sequence

from PyPoE.game.formats.common import AbstractFileReadOnly, ReadBuffer
from PyPoE.support.mixins import ReprMixin

__all__ = []


class SkillEntry(ReprMixin):
    """

    Attributes
    ----------
    skill_id : str
        Id from ActiveSkills.dat
    translation_file_path : str
        Path to the translation file that should be used for this skill id.
        Path is relative to content.ggpk
    stats : list[str]
        Order in which to display stats
    """

    __slots__ = ["skill_id", "translation_file_path", "stats"]

    skill_id: str
    translation_file_path: str
    stats: list[str]

    def __init__(self, skill_id: str, translation_file_path: str, stats: Sequence[str]) -> None:
        self.skill_id = skill_id
        self.translation_file_path = translation_file_path
        self.stats = list(stats)


class StatFilterFile(AbstractFileReadOnly[None]):
    """
    Parser for Metadata/skillpopup_stat_filters.txt

    Attributes
    ----------
    groups : dict[str, list[str]]
        Dictionary containing stat groups with the id as key, and the list of
        stats as value
    skills : dict[str, SkillEntry]
        Dictionary mapping the active skill id (as key) to a the respective
        :class:`SkillEntry` instance as value.
    """

    _re_find_sections = re.compile(
        # header
        r"^(?:"
        r"group (?P<group>[\w]+)|"
        r'(?P<skill_id>[\w]+) "(?P<file>[\w/\.]+)"'
        r")[\r\n]+"
        # contents
        r"^{"
        r"(?P<contents>[^}]*)"
        r"^}",
        re.UNICODE | re.MULTILINE,
    )

    _re_find_contents = re.compile(
        r"[\w$]+",
        re.UNICODE | re.MULTILINE,
    )

    groups: dict[str, list[str]]
    """Stat group id to the stats it contains, in display order."""

    skills: dict[str, SkillEntry]
    """Active skill id to the :class:`SkillEntry` parsed for it."""

    def _read(self, buffer: ReadBuffer) -> None:
        data = buffer.read().decode("utf-16")

        self.groups = {}
        self.skills = {}

        for match in self._re_find_sections.finditer(data):
            contents = self._re_find_contents.findall(match.group("contents"))
            group_id = match.group("group")
            skill_id = match.group("skill_id")
            if group_id is not None:
                self.groups[group_id] = contents
            elif skill_id is not None:
                stats: list[str] = []
                for stat in contents:
                    if stat.startswith("$"):
                        stats.extend(self.groups[stat[1:]])
                    else:
                        stats.append(stat)
                file_name = match.group("file")
                if file_name is None:
                    raise ValueError(f'Skill "{skill_id}" has no translation file specified')
                self.skills[skill_id] = SkillEntry(
                    skill_id=skill_id,
                    translation_file_path=file_name,
                    stats=stats,
                )
