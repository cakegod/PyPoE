"""Sectioned UTF-16 game definitions. A child overrides individual fields."""

from __future__ import annotations

import re
import warnings
from collections import OrderedDict
from typing import ClassVar, Generic, TypeVar

from typing_extensions import override

from PyPoE.game.formats.common import (
    AbstractFile,
    ParserError,
    ParserWarning,
    ReadBuffer,
    WriteBuffer,
)
from PyPoE.game.formats.common.cache import AbstractFileCache
from PyPoE.game.storage.filesystem import FileSystem

_HEADER = re.compile(
    r'^version (?P<version>\d+)[\r\n]+(?:(?P<abstract>abstract)[\r\n]+)?extends "(?P<extends>[\w./]+)"'
)
_SECTION = re.compile(r"^(\w+)[\r\n]+^{([^}]*)^}", re.MULTILINE)
_PAIR = re.compile(r'^\s*([^\s=]+)\s*=\s*("[^"]*"|\S+)\s*$', re.MULTILINE)


def _value(text: str) -> object:
    value = text.strip('"')
    if value in ("true", "false"):
        return value == "true"
    for cast in (int, float):
        try:
            return cast(value)
        except ValueError:
            pass
    return value


class Section(dict[str, object]):
    parent: KeyValueFile
    name: str

    def __init__(self, parent: KeyValueFile, name: str) -> None:
        super().__init__()
        self.parent = parent
        self.name = name

    def __setitem__(self, key: str, value: object) -> None:
        field = self.name, key
        if field in self.parent.ORDERED and not isinstance(value, dict):
            target = self.get(key)
            if target is None:
                target = OrderedDict()
                super().__setitem__(key, target)
            if not isinstance(target, OrderedDict):
                msg = f"Ordered field {key!r} must be a mapping"
                raise TypeError(msg)
            target[value] = True
        elif field in self.parent.APPEND and not isinstance(value, list):
            target = self.get(key)
            if target is None:
                target = []
                super().__setitem__(key, target)
            if not isinstance(target, list):
                msg = f"Append field {key!r} must be a list"
                raise TypeError(msg)
            target.append(value)
        else:
            super().__setitem__(key, value)

    def inherit(self, parent: Section) -> None:
        for key, value in parent.items():
            if isinstance(value, dict):
                # Ordered sets keep the child's order, then unseen parent keys.
                existing = self.get(key)
                if existing is None:
                    existing = OrderedDict()
                    super().__setitem__(key, existing)
                if not isinstance(existing, dict):
                    msg = f"Inherited field {key!r} must be a mapping"
                    raise TypeError(msg)
                existing.update(value)
            elif isinstance(value, list):
                current = self.get(key, [])
                if not isinstance(current, list):
                    msg = f"Inherited field {key!r} must be a list"
                    raise TypeError(msg)
                self[key] = value + current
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

    @override
    def _read(
        self,
        buffer: ReadBuffer,
        *_args: object,
        **_kwargs: object,
    ) -> None:
        raw_ancestors = _kwargs.get("ancestors", frozenset())
        if not isinstance(raw_ancestors, frozenset) or not all(
            isinstance(item, str) for item in raw_ancestors
        ):
            msg = "ancestors must be a frozenset of strings"
            raise TypeError(msg)
        ancestors: frozenset[str] = frozenset(raw_ancestors)
        text = buffer.read().decode("utf-16")
        if not (header := _HEADER.match(text)):
            msg = f"File is not a valid {type(self).__name__} file."
            raise ParserError(msg)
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
                msg = f"Cyclic inheritance at {path}"
                raise ParserError(msg)
            parent = type(self)(self.parent)
            parent.read(self.parent.get_file(path), ancestors=ancestors | {path.lower()})
        elif isinstance(self.parent, KeyValueFile):
            parent = self.parent
            if (name := getattr(parent, "name", self.extends)) != self.extends:
                warnings.warn(f"Parent {name} differs from {self.extends}", ParserWarning)
        else:
            msg = f'File extends "{self.extends}", but no parent was supplied.'
            raise ParserError(msg)
        self.merge(parent)

    def merge(self, parent: KeyValueFile) -> None:
        if not isinstance(parent, type(self)):
            msg = "Parent and child must have the same file type"
            raise ValueError(msg)
        for key, values in parent.items():
            self[key].inherit(values)

    @override
    def _write(self, buffer: WriteBuffer) -> None:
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
