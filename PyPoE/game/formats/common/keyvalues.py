"""Sectioned UTF-16 game definitions. A child overrides individual fields."""

from __future__ import annotations

import re
import warnings
from collections import OrderedDict
from typing import ClassVar, Generic, TypeVar

from PyPoE.game.formats.common import AbstractFile, ParserError, ParserWarning
from PyPoE.game.formats.common.cache import AbstractFileCache
from PyPoE.game.storage.filesystem import FileSystem

_HEADER = re.compile(
    r'^version (?P<version>\d+)[\r\n]+(?:(?P<abstract>abstract)[\r\n]+)?extends "(?P<extends>[\w./]+)"'
)
_SECTION = re.compile(r"^(\w+)[\r\n]+^{([^}]*)^}", re.MULTILINE)
_PAIR = re.compile(r'^\s*([^\s=]+)\s*=\s*("[^"]*"|\S+)\s*$', re.MULTILINE)


def _value(text: str):
    value = text.strip('"')
    if value in ("true", "false"):
        return value == "true"
    for cast in (int, float):
        try:
            return cast(value)
        except ValueError:
            pass
    return value


class Section(dict):
    def __init__(self, parent: KeyValueFile, name: str):
        super().__init__()
        self.parent = parent
        self.name = name

    def __setitem__(self, key, value):
        field = self.name, key
        if field in self.parent.ORDERED and not isinstance(value, dict):
            self.setdefault(key, OrderedDict())[value] = True
        elif field in self.parent.APPEND and not isinstance(value, list):
            self.setdefault(key, []).append(value)
        else:
            super().__setitem__(key, value)

    def inherit(self, parent: Section) -> None:
        for key, value in parent.items():
            if isinstance(value, dict):
                # Ordered sets keep the child's order, then unseen parent keys.
                self.setdefault(key, OrderedDict()).update(value)
            elif isinstance(value, list):
                self[key] = value + self.get(key, [])
            else:
                self.setdefault(key, value)


class KeyValueFile(AbstractFile, dict[str, Section]):
    EXTENSION = ""
    ORDERED: ClassVar[set[tuple[str, str]]] = {("Base", "tag"), ("Mods", "enable_rarity")}
    APPEND: ClassVar[set[tuple[str, str]]] = set()

    def __init__(
        self,
        parent_or_file_system: KeyValueFile | FileSystem | None = None,
        version: int | None = None,
        extends: str | None = None,
        abstract: bool = False,
    ):
        super().__init__()
        self.version = version
        self.extends = extends
        self.abstract = abstract
        self.parent = parent_or_file_system

    def __missing__(self, key: str) -> Section:
        self[key] = section = Section(self, key)
        return section

    def _read(self, buffer, *, ancestors: frozenset[str] = frozenset()):
        text = buffer.read().decode("utf-16")
        if not (header := _HEADER.match(text)):
            raise ParserError(f"File is not a valid {type(self).__name__} file.")
        self.clear()
        self.version = int(header["version"])
        self.abstract = header["abstract"] is not None
        self.extends = None if header["extends"] == "nothing" else header["extends"]
        for match in _SECTION.finditer(text, header.end()):
            section = self[match[1]]
            for key, value in _PAIR.findall(match[2]):
                section[key] = _value(value)

        if not self.extends:
            return
        if isinstance(self.parent, FileSystem):
            path = self.extends + self.EXTENSION
            if path.lower() in ancestors:
                raise ParserError(f"Cyclic inheritance at {path}")
            parent = type(self)(self.parent)
            parent.read(self.parent.get_file(path), ancestors=ancestors | {path.lower()})
        elif isinstance(self.parent, KeyValueFile):
            parent = self.parent
            if (name := getattr(parent, "name", self.extends)) != self.extends:
                warnings.warn(f"Parent {name} differs from {self.extends}", ParserWarning)
        else:
            raise ParserError(f'File extends "{self.extends}", but no parent was supplied.')
        self.merge(parent)

    def merge(self, parent: KeyValueFile) -> None:
        if not isinstance(parent, type(self)):
            raise ValueError("Parent and child must have the same file type")
        for key, values in parent.items():
            self[key].inherit(values)

    def _write(self, buffer):
        """Write effective settings as a standalone file, including inherited values."""
        lines = [f"version {self.version}"]
        if self.abstract:
            lines.append("abstract")
        lines.append('extends "nothing"')
        for name, section in self.items():
            lines.extend(("", name, "{"))
            for key, value in section.items():
                for item in value if isinstance(value, (list, dict)) else (value,):
                    text = str(item).lower() if isinstance(item, bool) else str(item)
                    lines.append(f'\t{key} = "{text}"')
            lines.append("}")
        buffer.write("\n".join(lines).encode("utf-16le"))


FileType = TypeVar("FileType", bound=KeyValueFile)


class KeyValueCache(Generic[FileType], AbstractFileCache[FileType, FileType]):
    def __getitem__(self, item: str) -> FileType:
        return self.get_file(item)

    def _get_file_instance_args(self, file_name: str) -> dict[str, object]:
        return super()._get_file_instance_args(file_name) | {
            "parent_or_file_system": self.file_system
        }
