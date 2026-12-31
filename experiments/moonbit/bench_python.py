"""Benchmark and parity driver for the Python JSON writer original.

Runs pypoe.table_export.json.write_tables on the same synthetic fixture as the
MoonBit bench program (experiments/moonbit/bench/main.mbt).

Usage:
  python bench_python.py count <rows>
  python bench_python.py hash <rows>
  python bench_python.py print <rows> <variant 0..7>
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from pypoe.game.schemas.fields import Field, TableSpec, VirtualField
from pypoe.table_export.json import JsonOptions, write_tables
from pypoe.table_export.plan import LoadedTable, TableRequest

FNV_OFFSET = 14695981039346656037
FNV_PRIME = 1099511628211
MASK = (1 << 64) - 1


class _Reader:
    """The reader surface write_tables uses, backed by in-memory rows."""

    def __init__(self, name: str, spec: TableSpec, rows: list[list[object]], record_length: int):
        self.file_name = name
        self.specification = spec
        self._rows = rows
        self.table_rows = len(rows)
        self.table_record_length = record_length

    def iter_values(self):
        yield from self._rows

    def release_rows(self) -> None:
        pass


def make_table(rows_count: int) -> LoadedTable:
    fields = [
        Field("int", name="Id"),
        Field("ref|string", name="Name"),
        Field("double", name="Weight"),
        Field("bool", name="Flag"),
        Field("ref|list|ref|string", name="Tags"),
        Field("uint", name="Big"),
    ]
    virtual_fields = [
        VirtualField("Label", ["Name"], alias=True),
        VirtualField("Pair", ["Id", "Weight"], zip=True),
    ]
    spec = TableSpec(fields, virtual_fields)
    rows: list[list[object]] = []
    for i in range(rows_count):
        rows.append(
            [
                i,
                f"row-{i}-波🌊",
                i * 0.25,
                i % 2 == 0,
                ["tagA", f"tag-{i % 7}", "波"],
                4294967290 + (i % 5),
            ]
        )
    name = f"Rows{rows_count}.dat"
    return LoadedTable(TableRequest(name, name), _Reader(name, spec, rows, 42))


def variant_options(variant: int) -> JsonOptions:
    return JsonOptions(
        compact=variant < 4,
        objects=variant % 4 >= 2,
        ascii=variant % 2 == 1,
        virtual_fields=True,
        record_length=True,
    )


def fnv1a_update(value: int, data: bytes) -> int:
    for byte in data:
        value = ((value ^ byte) * FNV_PRIME) & MASK
    return value


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: bench_python.py count <rows> | hash <rows> | print <rows> <variant>")
        return 2
    mode = sys.argv[1]
    rows_count = int(sys.argv[2])
    table = make_table(rows_count)
    if mode == "print":
        if len(sys.argv) < 4:
            print("usage: bench_python.py print <rows> <variant>")
            return 2
        options = variant_options(int(sys.argv[3]))
        out: list[str] = []
        write_tables(out.append, [table], options)
        sys.stdout.write("".join(out))
        return 0
    options = JsonOptions(
        objects=True,
        virtual_fields=True,
        record_length=True,
    )
    total = [0]
    digest = [FNV_OFFSET]
    use_hash = mode == "hash"

    def sink(text: str) -> None:
        data = text.encode("utf-8")
        total[0] += len(data)
        if use_hash:
            digest[0] = fnv1a_update(digest[0], data)

    start = time.perf_counter()
    write_tables(sink, [table], options)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    line = f"rows={rows_count} bytes={total[0]} writer_ms={elapsed_ms:.3f}"
    if use_hash:
        line += f" fnv1a64={digest[0]:016x}"
    print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
