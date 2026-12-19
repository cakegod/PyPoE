"""Time DAT decoding with the same fixtures across checkouts. Run from the repo root."""

from __future__ import annotations

import gc
import hashlib
import statistics
import struct
import time
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER, Table
from pypoe.game.formats.mat_table import read_mat_table
from pypoe.game.schemas import load, load_for_poe2_patch
from pypoe.game.schemas.fields import Field, Specification, TableSpec

if TYPE_CHECKING:
    from collections.abc import Callable

    from pypoe.game.formats.dat import DatCell

_RUNS = 7
_MATERIAL_PAIRS = 355_758
_MATERIAL_SPANS = 120_114
_MATERIAL_WORDS = 2_218_596


def measure(label: str, count: int, run: Callable[[], object]) -> None:
    result = run()
    digest = hashlib.sha256(repr(result).encode()).hexdigest()
    del result
    times: list[float] = []
    for _ in range(_RUNS):
        _ = gc.collect()
        start = time.process_time_ns()
        for _ in range(count):
            if run() is None:
                raise ValueError(f"{label} produced no benchmark result")
        times.append((time.process_time_ns() - start) / 1e6)
    print(label, count, f"{statistics.median(times):.3f}", digest, flush=True)


def material_data() -> bytes:
    """Synthetic sections with the counts from the 1.0.0.4.3 audit.

    Returns:
        Raw mat_table bytes for benchmarking.
    """
    pairs, spans, words = _MATERIAL_PAIRS, _MATERIAL_SPANS, _MATERIAL_WORDS
    limits = np.arange(spans + 1, dtype="<u8") * words // spans
    index = np.empty(spans, dtype=[("key", "<u8"), ("start", "<u4"), ("size", "<u2")])
    index["key"] = np.arange(spans)
    index["start"] = limits[:-1]
    index["size"] = limits[1:] - limits[:-1]
    return (
        struct.pack("<II", 2, pairs)
        + np.arange(2 * pairs, dtype="<u8").tobytes()
        + struct.pack("<I", spans)
        + index.tobytes()
        + struct.pack("<I", words)
        + np.arange(words, dtype="<u2").tobytes()
    )


def main() -> None:
    current = load_for_poe2_patch("1.0.0.4.3")
    measure(
        "Mods-setup",
        1000,
        lambda: Table("Mods.dat", specification=current, x64=True, use_dat_value=False).cast_size,
    )

    def scan() -> list[int]:
        return [
            Table(name, specification=current, x64=True, use_dat_value=False).cast_size
            for name in current
        ]

    measure("PoE2-scan", 1, scan)
    spec = load()
    raw = Path("tests/fixtures/minimal_data/Data/ItemClasses.datc64").read_bytes()

    def names(*, deferred: bool) -> list[str]:
        table = Table(
            "ItemClasses.dat",
            specification=spec,
            x64=True,
            use_dat_value=False,
            defer_cells=deferred,
        )
        values: list[str] = []
        for row in table.read(raw):
            value = row["Name"]
            if not isinstance(value, str):
                raise TypeError("ItemClasses.Name must be a string")
            values.append(value)
        table.release_rows()
        return values

    measure("ItemClasses-eager", 100, lambda: names(deferred=False))
    measure("ItemClasses-deferred", 100, lambda: names(deferred=True))
    for kind, code in (("float", "f"), ("int", "i"), ("ushort", "H")):
        for size in (2, 64):
            measure(f"{kind}-{size}", 3, numeric_reader(kind, code, size))
    material = material_data()

    def mat() -> object:
        return read_mat_table(material)

    measure("mat_table", 1, mat)


def numeric_reader(kind: str, code: str, size: int) -> Callable[[], list[list[DatCell]]]:
    fields = [Field("ref|list|" + kind, name="Values"), Field("int", name="Missing")]
    spec = Specification(2, {"Test.dat": TableSpec(fields)})
    raw = (
        struct.pack("<I", 2048)
        + struct.pack("<QQi", size, 8, -16843010) * 2048
        + DAT_FILE_MAGIC_NUMBER
        + struct.pack(f"<{size}{code}", *range(size))
    )

    def decode() -> list[list[DatCell]]:
        table = Table("Test.dat", specification=spec, x64=True, use_dat_value=False)
        rows = table.read(raw)
        result = [list(row) for row in rows]
        table.release_rows()
        return result

    return decode


if __name__ == "__main__":
    main()
