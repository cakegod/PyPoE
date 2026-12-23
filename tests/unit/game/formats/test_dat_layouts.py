"""Exercise every installed layout with independent wire encodings, offline."""

import struct
from itertools import product
lazy from collections.abc import Iterator

import pytest

from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER, Table
from pypoe.game.schemas import load, load_for_poe2_patch
lazy from pypoe.game.schemas.fields import Specification


def layout_cases(
    schema: Specification, *, x64: bool
) -> Iterator[tuple[str, bytes, list[list[tuple[bytes, object]]]]]:
    word = "Q" if x64 else "I"
    foreign = "Q8x" if x64 else "I4x"
    null = int.from_bytes(b"\xfe" * (8 if x64 else 4), "little")
    # Three rows per layout vary integer markers, zero and nonzero data.
    samples: dict[str, tuple[str, tuple[int | float, ...]]] = {
        "bool": ("?", (True, False)),
        "short": ("h", (-32768, 32767)),
        "int": ("i", (-16843010, -10, 42)),
        "long": ("q", (4294967297, -4294967297)),
        "uint": ("I", (0xFFFFFFFF, 0, 17)),
        "ushort": ("H", (0, 65535)),
        "byte": ("b", (-128, 127)),
        "ubyte": ("B", (0, 255)),
        "float": ("f", (-16843010.0, 12.25)),
        "ref|out": (foreign, (null, 5, 0)),
        "ref|generic": (word, (null, 2, 0)),
    }

    def encode(kind: str, i: int, payload: bytearray) -> tuple[bytes, object]:
        if kind.startswith("ref|list|"):
            element = kind.removeprefix("ref|list|")
            items = [encode(element, i + j, payload) for j in range(3)]
            pointer = struct.pack("<" + word * 2, len(items), len(payload))
            payload.extend(b"".join(raw for raw, _ in items))
            return pointer, [value for _, value in items]
        if kind == "ref|string":
            pointer = struct.pack("<" + word, len(payload))
            text = f"列-{i}"
            payload.extend(text.encode("utf-16-le") + bytes(4))
            return pointer, text
        code, choices = samples[kind]
        value = choices[i % len(choices)]
        missing = type(value) is int and value in {-16843010, null, 0xFFFFFFFF}
        return struct.pack("<" + code, value), None if missing else value

    for name, layout in schema.items():
        if not layout.fields:
            continue
        payload = bytearray(DAT_FILE_MAGIC_NUMBER)
        rows: list[list[tuple[bytes, object]]] = [
            [encode(field.type, i + j, payload) for j, field in enumerate(layout.fields.values())]
            for i in range(3)
        ]
        data = b"".join(raw for row in rows for raw, _ in row)
        raw = struct.pack("<I", len(rows)) + data + payload
        yield name, raw, rows


@pytest.mark.ported("layouts.goose")
@pytest.mark.slow
@pytest.mark.parametrize("build", ["poe1", None, "1.0.0.1", "1.0.0.4.3", "1.0.0.5.2", "1.0.1.1"])
@pytest.mark.parametrize("x64", [False, True])
def test_every_physical_column_in_all_reader_modes(build: str | None, *, x64: bool) -> None:
    schema = load() if build == "poe1" else load_for_poe2_patch(build)
    for name, raw, rows in layout_cases(schema, x64=x64):
        layout = schema[name]
        for wrapped, deferred in product((False, True), repeat=2):
            table = Table(
                name, specification=schema, x64=x64, use_dat_value=wrapped, defer_cells=deferred
            )
            table.load(raw)
            if deferred and not wrapped:
                values = [[value for _, value in row] for row in rows]
                assert repr(list(table.iter_values())) == repr(values), name
            for row, expected in zip(table, rows, strict=True):
                for key, (_, value) in zip(layout.fields, expected, strict=True):
                    # Equality alone conflates False, 0 and 0.0, including in lists.
                    assert repr(row[key]) == repr(value), (name, key, wrapped, deferred)
            table.release_rows()
