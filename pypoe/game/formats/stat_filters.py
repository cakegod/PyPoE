"""Parse the client's skill popup groups, skill blocks and copy directives."""

import re
from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from typing import override
lazy from collections.abc import Iterator

from pypoe.game.storage.common import AbstractFileReadOnly, ParserError, ReadBuffer


@dataclass(slots=True)
class SkillEntry:
    skill_id: str
    translation_file_path: str
    stats: list[str]


def _block(lines: Iterator[tuple[int, str]], start: int) -> list[str]:
    if next(lines, (0, ""))[1] != "{":
        raise ParserError(f"Expected stat filter block after line {start}")
    stats: list[str] = []
    for number, line in lines:
        if line == "}":
            return stats
        # A stat ID can contain operators such as +%. Only $ denotes a group.
        for token in line.split():
            if not bool(re.fullmatch(r"\$\w+|[#@]?[\w+%.-]+", token)):
                raise ParserError(f"Malformed stat filter token {token!r} at line {number}")
            stats.append(token)
    raise ParserError(f"Unclosed stat filter block at line {start}")


def _order(links: dict[str, list[str]], kind: str) -> tuple[str, ...]:
    try:
        return tuple(TopologicalSorter(links).static_order())
    except CycleError as exc:
        raise ParserError(f"Cyclic stat filter {kind}: {exc}") from exc


def _expand(tokens: list[str], groups: dict[str, list[str]]) -> list[str]:
    result: list[str] = []
    for token in tokens:
        if token.startswith("$"):
            name = token[1:]
            if name not in groups:
                raise ParserError(f"Unknown stat filter group {name!r}")
            result.extend(groups[name])
        else:
            result.append(token)
    return result


def _resolve(
    groups: dict[str, list[str]], skills: dict[str, SkillEntry], copies: dict[str, str]
) -> None:
    links = {k: [t[1:] for t in v if t.startswith("$")] for k, v in groups.items()}
    for name in _order(links, "group"):
        if name not in groups:
            raise ParserError(f"Unknown stat filter group {name!r}")
        groups[name] = _expand(groups[name], groups)
    for entry in skills.values():
        entry.stats = _expand(entry.stats, groups)
    for name in _order({key: [source] for key, source in copies.items()}, "copy"):
        if name in skills:
            continue
        if name not in copies:
            raise ParserError(f"Unknown stat filter skill {name!r}")
        base = skills[copies[name]]
        skills[name] = SkillEntry(name, base.translation_file_path, base.stats.copy())


class StatFilterFile(AbstractFileReadOnly[None]):
    """Expand references in dependency order, preserving client stat order."""

    def __init__(self) -> None:
        super().__init__()
        self.groups: dict[str, list[str]] = {}
        self.skills: dict[str, SkillEntry] = {}

    @override
    def _read(self, buffer: ReadBuffer, *args: object, **kwargs: object) -> None:
        del args, kwargs
        groups: dict[str, list[str]] = {}
        skills: dict[str, SkillEntry] = {}
        copies: dict[str, str] = {}
        text = buffer.read().decode("utf-16")
        lines = (
            (i, line)
            for i, raw in enumerate(text.splitlines(), 1)
            if (bool(line := raw.partition("//")[0].strip()))
        )
        for number, header in lines:
            if bool(group := re.fullmatch(r"group\s+(\w+)", header)):
                if group[1] in groups:
                    raise ParserError(f"Duplicate stat filter group {group[1]!r} at line {number}")
                groups[group[1]] = _block(lines, number)
            elif bool(skill := re.fullmatch(r'(\w+)\s+"([\w/.-]+)"', header)):
                name, path = skill.groups()
                if name in skills:
                    raise ParserError(f"Duplicate stat filter skill {name!r} at line {number}")
                skills[name] = SkillEntry(name, path, _block(lines, number))
            elif bool(alias := re.fullmatch(r"copy\s+(\w+)\s+(\w+)", header)):
                name, source = alias.groups()
                # The client repeats some identical copy directives.
                if copies.setdefault(name, source) != source:
                    raise ParserError(f"Conflicting stat filter copy {name!r}")
            else:
                raise ParserError(f"Malformed stat filter section at line {number}")
        if bool(duplicates := copies.keys() & skills.keys()):
            raise ParserError(f"Conflicting stat filter copy {min(duplicates)!r}")
        _resolve(groups, skills, copies)
        self.groups, self.skills = groups, skills
