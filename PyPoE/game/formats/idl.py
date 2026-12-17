"""Read the image rectangles in the client's UI atlas (.idl)."""

import codecs
import re
import warnings
from dataclasses import dataclass

from PyPoE.game.formats.common import AbstractFile, ParserWarning, ReadBuffer, WriteBuffer


@dataclass(slots=True)
class IDLRecord:
    destination: str
    source: str
    x1: int
    y1: int
    x2: int
    y2: int

    def __str__(self):
        return f'"{self.destination}" "{self.source}" {self.x1} {self.y1} {self.x2} {self.y2}'

    @property
    def w(self):
        return self.x2 - self.x1

    @property
    def h(self):
        return self.y2 - self.y1


def _record(value) -> IDLRecord:
    if not isinstance(value, IDLRecord):
        raise TypeError("Expected an IDLRecord")
    return value


class IDLFile(AbstractFile, list[IDLRecord]):
    EXTENSION = ".idl"
    _line = re.compile(
        r'^"([\w./ ]+)" +"([\w./ ]+)" +(\d+) +(\d+) +(\d+) +(\d+) *\r?$', re.MULTILINE
    )

    def __init__(self):
        super().__init__()

    def append(self, value, /):
        super().append(_record(value))

    def insert(self, index, value, /):
        super().insert(index, _record(value))

    def extend(self, values, /):
        super().extend([_record(value) for value in values])

    def __iadd__(self, values, /):
        self.extend(values)
        return self

    def __setitem__(self, key, value, /):
        if isinstance(key, slice):
            super().__setitem__(key, [_record(item) for item in value])
        else:
            super().__setitem__(key, _record(value))

    def _read(self, buffer: ReadBuffer) -> None:
        text = buffer.read().decode("utf-16")
        records = []
        for line_number, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("//"):
                continue
            if match := self._line.match(line):
                destination, source, x1, y1, x2, y2 = match.groups()
                records.append(IDLRecord(destination, source, int(x1), int(y1), int(x2), int(y2)))
            else:
                warnings.warn(f"Malformed IDL line {line_number}: {line!r}", ParserWarning)
        self[:] = records

    def _write(self, buffer: WriteBuffer) -> None:
        text = "".join(f"{record}\n" for record in self)
        buffer.write(codecs.BOM_UTF16_LE + text.encode("utf-16le"))

    def as_dict(self):
        return {record.destination: record for record in self}
