import re
from typing import NotRequired, TypedDict

from PyPoE.game.formats.common import AbstractFile, ParserError


class FileSetEntry(TypedDict):
    """One file reference in a room or tile set."""

    file: str
    prefix: NotRequired[list[str]]
    suffix: NotRequired[list[str]]


class FileSet(AbstractFile):
    """
    Representation of a .rs (roomset) or .tst (tileset) file.

    This is the format, not a cache of open files. Its entries are the file
    references the room or tile set declares.
    """

    _re_version = re.compile(r"^\s*version ([0-9]+)$")
    _re_data = re.compile(r'^(?P<prefix>[^"]*)"(?P<file>[^"]*)"(?P<suffix>[^"]*)$')

    def _read(self, buffer, *args, **kwargs):
        lines = buffer.read().decode("utf-16").splitlines()

        version = self._re_version.match(lines[0])
        if version:
            self.version = int(version.group(1))
            lines = lines[1:]

        self.entries: list[FileSetEntry] = []

        for line in lines:
            m = self._re_data.match(line)
            if m:
                v: FileSetEntry = {"file": m.group("file")}
                if m.group("prefix"):
                    v["prefix"] = m.group("prefix").split()
                if m.group("suffix"):
                    v["suffix"] = m.group("suffix").split()
                self.entries.append(v)
            elif not line or line.isspace() or line.startswith("//"):
                pass
            else:
                raise ParserError(f"Unexpected line '{line}'")
