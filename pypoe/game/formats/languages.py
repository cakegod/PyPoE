"""PoE 2 languages.dat: inline UTF-16 strings, not fixed-width DAT pointers."""

from dataclasses import dataclass
from struct import Struct

from pypoe.game.schemas.fields import Field, TableSpec

LANGUAGE_SPEC = TableSpec(
    [
        Field("uint", name="Id"),
        Field("ref|string", name="Name"),
        Field("ref|string", name="NativeName"),
        Field("ref|string", name="Locale"),
        Field("ref|string", name="ShortCode"),
        # Preserve the three words without inferring their meaning from 0/1.
        *(Field("uint", name=f"Unknown{i}") for i in range(3)),
    ]
)
_UINT = Struct("<I")


@dataclass(frozen=True, slots=True)
class LanguageRecord:
    id: int
    name: str
    native_name: str
    locale: str
    short_code: str
    unknown: tuple[int, int, int]

    def cells(self) -> tuple[int | str, ...]:
        return (self.id, self.name, self.native_name, self.locale, self.short_code, *self.unknown)


def read_languages(raw: bytes) -> list[LanguageRecord]:
    offset = 0

    def number() -> int:
        nonlocal offset
        if offset + _UINT.size > len(raw):
            raise ValueError("Truncated languages.dat integer")
        value = int.from_bytes(raw[offset : offset + _UINT.size], "little")
        offset += _UINT.size
        return value

    def text() -> str:
        nonlocal offset
        start = offset
        while offset + 2 <= len(raw):
            offset += 2
            if raw[offset - 2 : offset] == b"\x00\x00":
                return raw[start : offset - 2].decode("utf-16-le")
        raise ValueError("Unterminated languages.dat string")

    records: list[LanguageRecord] = []
    for index in range(number()):
        key = number()
        if key != index:
            raise ValueError(f"Unexpected language ID {key} at row {index}")
        records.append(
            LanguageRecord(key, text(), text(), text(), text(), (number(), number(), number()))
        )
    if offset != len(raw):
        raise ValueError("Unexpected trailing languages.dat bytes")
    return records
