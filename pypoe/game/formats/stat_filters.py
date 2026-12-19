"""Parse skill popup rules from Metadata/StatDescriptions/skillpopup_stat_filters.txt."""

import re
from dataclasses import dataclass

from typing_extensions import override

from pypoe.game.storage.common import AbstractFileReadOnly, ParserError, ReadBuffer


@dataclass(slots=True, eq=False)
class SkillEntry:
    skill_id: str
    translation_file_path: str
    stats: list[str]


def _has_uncommented_content(lines: list[str]) -> bool:
    return any(line.strip() and not line.strip().startswith("//") for line in lines)


def _expand_group(
    name: str,
    stack: tuple[str, ...],
    raw_groups: dict[str, list[str]],
    resolved: dict[str, list[str]],
) -> list[str]:
    if name in resolved:
        return resolved[name]
    if name not in raw_groups:
        raise ParserError(f"Unknown stat filter group {name!r}")
    if name in stack:
        raise ParserError(f"Cyclic stat filter group {' -> '.join((*stack, name))}")
    stats: list[str] = []
    for token in raw_groups[name]:
        if token.startswith("$"):
            stats.extend(_expand_group(token[1:], (*stack, name), raw_groups, resolved))
        else:
            stats.append(token)
    resolved[name] = stats
    return stats


def _resolve_groups(raw_groups: dict[str, list[str]]) -> dict[str, list[str]]:
    resolved: dict[str, list[str]] = {}
    for name in raw_groups:
        resolved[name] = _expand_group(name, (), raw_groups, resolved)
    return resolved


def _resolve_skills(
    raw_skills: list[tuple[str, str, list[str]]], resolved: dict[str, list[str]]
) -> dict[str, SkillEntry]:
    skills: dict[str, SkillEntry] = {}
    for skill, file, contents in raw_skills:
        stats: list[str] = []
        for token in contents:
            if token.startswith("$"):
                name = token[1:]
                if name not in resolved:
                    raise ParserError(f"Unknown stat filter group {name!r}")
                stats.extend(resolved[name])
            else:
                stats.append(token)
        skills[skill] = SkillEntry(skill, file, stats)
    return skills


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
                raise ParserError(f"Malformed stat filter section near line {line}")
            position = section.end()
            contents = re.findall(r"[\w$]+", section["contents"])
            if group := section["group"]:
                raw_groups[group] = contents
            else:
                raw_skills.append((section["skill"], section["file"], contents))
        tail = text[position:]
        if _has_uncommented_content(tail.splitlines()):
            line = text.count("\n", 0, position) + 1
            raise ParserError(f"Malformed stat filter section near line {line}")

        self.groups = _resolve_groups(raw_groups)
        self.skills = _resolve_skills(raw_skills, self.groups)
