"""Time DAT decoding with the same fixtures across checkouts. Run from the repo root."""

import gc
import hashlib
import statistics
import struct
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER, Table
from PyPoE.game.formats.mat_table import read_mat_table
from PyPoE.game.schemas import load, load_for_poe2_patch
from PyPoE.game.schemas.fields import Field, Specification, TableSpec


def measure(label: str, count: int, run: Callable[[], object]) -> None:
    result = run()
    digest = hashlib.sha256(repr(result).encode()).hexdigest()
    del result
    times = []
    for _ in range(7):
        gc.collect()
        start = time.process_time_ns()
        for _ in range(count):
            run()
        times.append((time.process_time_ns() - start) / 1e6)
    print(label, count, f"{statistics.median(times):.3f}", digest, flush=True)


def material_data() -> bytes:
    """Synthetic sections with the counts from the 1.0.0.4.3 audit."""
    pairs, spans, words = 355_758, 120_114, 2_218_596
    limits = np.arange(spans + 1, dtype="<u8") * words // spans
    index = np.empty(spans, dtype=[("key", "<u8"), ("start", "<u4"), ("size", "<u2")])
    index["key"] = np.arange(spans)
    index["start"] = limits[:-1]
    index["size"] = np.diff(limits)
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

    def names(deferred: bool) -> list[str]:
        table = Table(
            "ItemClasses.dat",
            specification=spec,
            x64=True,
            use_dat_value=False,
            defer_cells=deferred,
        )
        result = [row["Name"] for row in table.read(raw)]
        table.release_rows()
        return result

    measure("ItemClasses-eager", 100, lambda: names(False))
    measure("ItemClasses-deferred", 100, lambda: names(True))
    for kind, code in (("float", "f"), ("int", "i"), ("ushort", "H")):
        for size in (2, 64):
            measure(f"{kind}-{size}", 3, numeric_reader(kind, code, size))
    material = material_data()
    measure("mat_table", 1, lambda: read_mat_table(material))


def numeric_reader(kind: str, code: str, size: int) -> Callable[[], list[list]]:
    fields = [Field("ref|list|" + kind, name="Values"), Field("int", name="Missing")]
    spec = Specification(2, {"Test.dat": TableSpec(fields)})
    raw = (
        struct.pack("<I", 2048)
        + struct.pack("<QQi", size, 8, -16843010) * 2048
        + DAT_FILE_MAGIC_NUMBER
        + struct.pack(f"<{size}{code}", *range(size))
    )

    def decode() -> list[list]:
        table = Table("Test.dat", specification=spec, x64=True, use_dat_value=False)
        rows = table.read(raw)
        result = [list(row) for row in rows]
        table.release_rows()
        return result

    return decode


if __name__ == "__main__":
    main()
