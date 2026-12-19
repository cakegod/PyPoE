"""Parse skill popup rules from Metadata/StatDescriptions/skillpopup_stat_filters.txt."""

import re
from dataclasses import dataclass

from typing_extensions import override

from PyPoE.game.storage.common import AbstractFileReadOnly, ParserError, ReadBuffer


@dataclass(slots=True, eq=False)
class SkillEntry:
    skill_id: str
    translation_file_path: str
    stats: list[str]


def _has_uncommented_content(lines: list[str]) -> bool:
    return any(line.strip() and not line.strip().startswith("//") for line in lines)


class StatFilterFile(AbstractFileReadOnly[None]):
    """Expand $group references in client display order."""

    _section: re.Pattern[str] = re.compile(
        r'^(?:group (?P<group>\w+)|(?P<skill>\w+) "(?P<file>[\w/.]+)")[\r\n]+^{(?P<contents>[^}]*)^}',
        re.MULTILINE,
    )

    groups: dict[str, list[str]]
    skills: dict[str, SkillEntry]

    def __init__(self) -> None:
        super().__init__()
        self.groups = {}
        self.skills = {}

    @override
    def _read(self, buffer: ReadBuffer, *args: object, **kwargs: object) -> None:
        del args, kwargs
        text = buffer.read().decode("utf-16")
        raw_groups: dict[str, list[str]] = {}
        raw_skills: list[tuple[str, str, list[str]]] = []
        position = 0
        for section in self._section.finditer(text):
            gap = text[position : section.start()]
            if _has_uncommented_content(gap.splitlines()):
                line = text.count("\n", 0, position) + 1
                msg = f"Malformed stat filter section near line {line}"
                raise ParserError(msg)
            position = section.end()
            contents = re.findall(r"[\w$]+", section["contents"])
            if group := section["group"]:
                raw_groups[group] = contents
            else:
                raw_skills.append((section["skill"], section["file"], contents))
        tail = text[position:]
        if _has_uncommented_content(tail.splitlines()):
            line = text.count("\n", 0, position) + 1
            msg = f"Malformed stat filter section near line {line}"
            raise ParserError(msg)

        resolved: dict[str, list[str]] = {}

        def expand(name: str, stack: tuple[str, ...]) -> list[str]:
            if name in resolved:
                return resolved[name]
            if name not in raw_groups:
                msg = f"Unknown stat filter group {name!r}"
                raise ParserError(msg)
            if name in stack:
                msg = f"Cyclic stat filter group {' -> '.join((*stack, name))}"
                raise ParserError(msg)
            stats: list[str] = []
            for token in raw_groups[name]:
                if token.startswith("$"):
                    stats.extend(expand(token[1:], (*stack, name)))
                else:
                    stats.append(token)
            resolved[name] = stats
            return stats

        for name in raw_groups:
            resolved[name] = expand(name, ())
        self.groups = resolved
        self.skills = {}
        for skill, file, contents in raw_skills:
            stats: list[str] = []
            for token in contents:
                if token.startswith("$"):
                    name = token[1:]
                    if name not in resolved:
                        msg = f"Unknown stat filter group {name!r}"
                        raise ParserError(msg)
                    stats.extend(resolved[name])
                else:
                    stats.append(token)
            self.skills[skill] = SkillEntry(skill, file, stats)
