"""Sectioned UTF-16 game definitions. A child overrides individual fields."""

from __future__ import annotations

import re
import warnings
from collections import OrderedDict
from typing import ClassVar, Generic, TypeGuard, TypeVar

from typing_extensions import override

from PyPoE.game.storage.cache import AbstractFileCache
from PyPoE.game.storage.common import (
    AbstractFile,
    ParserError,
    ParserWarning,
    ReadBuffer,
    WriteBuffer,
)
from PyPoE.game.storage.filesystem import FileSystem

_HEADER = re.compile(
    r'^version (?P<version>\d+)[\r\n]+(?:(?P<abstract>abstract)[\r\n]+)?extends "(?P<extends>[\w./]+)"'
)
_SECTION = re.compile(r"^(\w+)[\r\n]+^{([^}]*)^}", re.MULTILINE)
_PAIR = re.compile(r'^\s*([^\s=]+)\s*=\s*("[^"]*"|\S+)\s*$', re.MULTILINE)


def _value(text: str) -> object:
    value = text.strip('"')
    if value in {"true", "false"}:
        return value == "true"
    for cast in (int, float):
        try:
            return cast(value)
        except ValueError:
            pass
    return value


def _read_ancestors(raw_ancestors: object) -> frozenset[str]:
    if not isinstance(raw_ancestors, frozenset):
        msg = "ancestors must be a frozenset of strings"
        raise TypeError(msg)
    ancestors = frozenset(item for item in raw_ancestors if isinstance(item, str))
    if len(ancestors) != len(raw_ancestors):
        msg = "ancestors must be a frozenset of strings"
        raise TypeError(msg)
    return ancestors


def _is_dict(value: object) -> TypeGuard[dict[object, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _is_ordered(value: object) -> TypeGuard[OrderedDict[object, object]]:
    return isinstance(value, OrderedDict)


class Section(dict[str, object]):
    parent: KeyValueFile
    name: str

    def __init__(self, parent: KeyValueFile, name: str) -> None:
        super().__init__()
        self.parent = parent
        self.name = name

    @override
    def __setitem__(self, key: str, value: object) -> None:
        field = self.name, key
        if field in self.parent.ORDERED and not _is_dict(value):
            current = self.get(key)
            target: OrderedDict[object, object]
            if current is None:
                target = OrderedDict()
                super().__setitem__(key, target)
            elif _is_ordered(current):
                target = current
            else:
                msg = f"Ordered field {key!r} must be a mapping"
                raise TypeError(msg)
            target[value] = True
        elif field in self.parent.APPEND and not _is_list(value):
            current = self.get(key)
            target_list: list[object]
            if current is None:
                target_list = []
                super().__setitem__(key, target_list)
            elif _is_list(current):
                target_list = current
            else:
                msg = f"Append field {key!r} must be a list"
                raise TypeError(msg)
            target_list.append(value)
        else:
            super().__setitem__(key, value)

    def inherit(self, parent: Section) -> None:
        for key, value in parent.items():
            if _is_dict(value):
                # Ordered sets keep the child's order, then unseen parent keys.
                existing = self.get(key)
                mapping: dict[object, object]
                if existing is None:
                    mapping = OrderedDict()
                    super().__setitem__(key, mapping)
                elif _is_dict(existing):
                    mapping = existing
                else:
                    msg = f"Inherited field {key!r} must be a mapping"
                    raise TypeError(msg)
                mapping.update(value)
            elif _is_list(value):
                current = self.get(key)
                sequence: list[object]
                if current is None:
                    sequence = []
                elif _is_list(current):
                    sequence = current
                else:
                    msg = f"Inherited field {key!r} must be a list"
                    raise TypeError(msg)
                self[key] = value + sequence
            elif key not in self:
                self[key] = value


class KeyValueFile(AbstractFile, dict[str, Section]):
    EXTENSION: ClassVar[str] = ""
    ORDERED: ClassVar[set[tuple[str, str]]] = {("Base", "tag"), ("Mods", "enable_rarity")}
    APPEND: ClassVar[set[tuple[str, str]]] = set()
    version: int | None
    extends: str | None
    abstract: bool
    parent: KeyValueFile | FileSystem | None

    def __init__(
        self,
        parent_or_file_system: KeyValueFile | FileSystem | None = None,
        version: int | None = None,
        extends: str | None = None,
        *,
        abstract: bool = False,
    ) -> None:
        super().__init__()
        self.version = version
        self.extends = extends
        self.abstract = abstract
        self.parent = parent_or_file_system

    def __missing__(self, key: str) -> Section:
        self[key] = section = Section(self, key)
        return section

    def _resolve_parent(self, extends: str, ancestors: frozenset[str]) -> KeyValueFile:
        if isinstance(self.parent, FileSystem):
            path = extends + self.EXTENSION
            if path.lower() in ancestors:
                msg = f"Cyclic inheritance at {path}"
                raise ParserError(msg)
            parent = type(self)(self.parent)
            parent.read(self.parent.get_file(path), ancestors=ancestors | {path.lower()})
            return parent
        if isinstance(self.parent, KeyValueFile):
            parent = self.parent
            if (name := getattr(parent, "name", extends)) != extends:
                warnings.warn(f"Parent {name} differs from {extends}", ParserWarning, stacklevel=2)
            return parent
        msg = f'File extends "{extends}", but no parent was supplied.'
        raise ParserError(msg)

    @override
    def _read(
        self,
        buffer: ReadBuffer,
        *args: object,
        **kwargs: object,
    ) -> None:
        del args
        raw_ancestors = kwargs.get("ancestors", frozenset[str]())
        ancestors = _read_ancestors(raw_ancestors)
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
            for pair in _PAIR.finditer(match[2]):
                section[pair[1]] = _value(pair[2])

        extends = self.extends
        if extends:
            self.merge(self._resolve_parent(extends, ancestors))

    def merge(self, parent: KeyValueFile) -> None:
        if not isinstance(parent, type(self)):
            msg = "Parent and child must have the same file type"
            raise TypeError(msg)
        for key, values in parent.items():
            self[key].inherit(values)

    @override
    def _write(self, buffer: WriteBuffer) -> None:
        """Write effective settings as a standalone file, including inherited values.

        Raises:
            OSError: Raised when the operation cannot complete.
        """
        lines = [f"version {self.version}"]
        if self.abstract:
            lines.append("abstract")
        lines.append('extends "nothing"')
        for name, section in self.items():
            lines.extend(("", name, "{"))
            for key, value in section.items():
                items: list[object]
                items = list(value) if _is_list(value) or _is_dict(value) else [value]
                for item in items:
                    text = str(item).lower() if isinstance(item, bool) else str(item)
                    lines.append(f'\t{key} = "{text}"')
            lines.append("}")
        data = "\n".join(lines).encode("utf-16le")
        if buffer.write(data) != len(data):
            msg = "Short write for KeyValue file"
            raise OSError(msg)


FileType = TypeVar("FileType", bound=KeyValueFile)


class KeyValueCache(AbstractFileCache[FileType, FileType], Generic[FileType]):
    @override
    def __getitem__(self, item: str) -> FileType:
        return self.get_file(item)

    @override
    def _get_file_instance_args(self, file_name: str) -> dict[str, object]:
        return super()._get_file_instance_args(file_name) | {
            "parent_or_file_system": self.file_system
        }
