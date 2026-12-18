"""PoE 2 languages.dat: inline UTF-16 strings, not fixed-width DAT pointers."""

from struct import Struct

from PyPoE.game.schemas.fields import Field, TableSpec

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


def read_languages(raw: bytes) -> list[tuple[int | str, ...]]:
    offset = 0

    def number() -> int:
        nonlocal offset
        if offset + _UINT.size > len(raw):
            msg = "Truncated languages.dat integer"
            raise ValueError(msg)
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
        msg = "Unterminated languages.dat string"
        raise ValueError(msg)

    records: list[tuple[int | str, ...]] = []
    for index in range(number()):
        key = number()
        if key != index:
            msg = f"Unexpected language ID {key} at row {index}"
            raise ValueError(msg)
        records.append((key, text(), text(), text(), text(), number(), number(), number()))
    if offset != len(raw):
        msg = "Unexpected trailing languages.dat bytes"
        raise ValueError(msg)
    return records
