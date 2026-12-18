"""Read the image rectangles in the client's UI atlas (.idl)."""

import codecs
import re
import warnings
from collections.abc import Iterable
from dataclasses import dataclass
from typing import ClassVar, Self, SupportsIndex, overload

from typing_extensions import override

from PyPoE.game.formats.common import AbstractFile, ParserWarning, ReadBuffer, WriteBuffer


@dataclass(slots=True)
class IDLRecord:
    destination: str
    source: str
    x1: int
    y1: int
    x2: int
    y2: int

    @override
    def __str__(self) -> str:
        return f'"{self.destination}" "{self.source}" {self.x1} {self.y1} {self.x2} {self.y2}'

    @property
    def w(self) -> int:
        return self.x2 - self.x1

    @property
    def h(self) -> int:
        return self.y2 - self.y1


def _record(value: object) -> IDLRecord:
    if not isinstance(value, IDLRecord):
        msg = "Expected an IDLRecord"
        raise TypeError(msg)
    return value


class IDLFile(AbstractFile, list[IDLRecord]):
    EXTENSION: ClassVar[str] = ".idl"
    _line: ClassVar[re.Pattern[str]] = re.compile(
        r'^"([\w./ ]+)" +"([\w./ ]+)" +(\d+) +(\d+) +(\d+) +(\d+) *\r?$', re.MULTILINE
    )

    def __init__(self) -> None:
        super().__init__()

    @override
    def append(self, value: object, /) -> None:
        super().append(_record(value))

    @override
    def insert(self, index: SupportsIndex, value: object, /) -> None:
        super().insert(index, _record(value))

    @override
    def extend(self, values: Iterable[IDLRecord], /) -> None:
        super().extend([_record(value) for value in values])

    @override
    def __iadd__(self, values: Iterable[IDLRecord], /) -> Self:
        self.extend(values)
        return self

    @overload
    def __setitem__(self, key: SupportsIndex, value: IDLRecord, /) -> None: ...

    @overload
    def __setitem__(self, key: slice, value: Iterable[IDLRecord], /) -> None: ...

    @override
    def __setitem__(
        self, key: SupportsIndex | slice, value: IDLRecord | Iterable[IDLRecord], /
    ) -> None:
        if isinstance(key, slice):
            if isinstance(value, IDLRecord):
                msg = "Slice assignment requires a sequence of IDLRecord"
                raise TypeError(msg)
            super().__setitem__(key, [_record(item) for item in value])
        else:
            super().__setitem__(key, _record(value))

    @override
    def _read(self, buffer: ReadBuffer, *_args: object, **_kwargs: object) -> None:
        text = buffer.read().decode("utf-16")
        records: list[IDLRecord] = []
        for line_number, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("//"):
                continue
            if match := self._line.match(line):
                destination, source, x1, y1, x2, y2 = match.groups()
                records.append(IDLRecord(destination, source, int(x1), int(y1), int(x2), int(y2)))
            else:
                warnings.warn(
                    f"Malformed IDL line {line_number}: {line!r}", ParserWarning, stacklevel=2
                )
        self[:] = records

    @override
    def _write(self, buffer: WriteBuffer) -> None:
        text = "".join(f"{record}\n" for record in self)
        data = codecs.BOM_UTF16_LE + text.encode("utf-16le")
        if buffer.write(data) != len(data):
            msg = "Short write for IDL file"
            raise OSError(msg)

    def as_dict(self) -> dict[str, IDLRecord]:
        return {record.destination: record for record in self}
