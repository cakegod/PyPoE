"""Compare equal amounts of offline work with one and four threads (see CONTRIBUTING)."""

import sys
import sysconfig
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from time import perf_counter
lazy from collections.abc import Callable

import ooz

from pypoe.game.formats.dat import Table
from pypoe.game.schemas import load
from pypoe.game.simulation.poe2_formulas import gem_stat_requirement

_FILE = Path(__file__).parents[1] / "tests/fixtures/minimal_data/Data/ItemClasses.datc64"
_DATA = _FILE.read_bytes()
_SPEC = load()


def _decode(_: int) -> int:
    total = 0
    for _run in range(32):
        table = Table(_FILE.name, specification=_SPEC, x64=True, use_dat_value=False)
        rows = table.read(_DATA)
        total += sum(len(str(row["Id"])) for row in rows)
    return total


def _blocks(start: int) -> int:
    # A run-length encoded Kraken block, no game download required.
    raw = bytes.fromhex("8c0607ffff") + bytes([start])
    size = 256 * 1024
    expected = bytes([start]) * size
    for _run in range(128):
        if ooz.decompress(raw, size) != expected:
            raise RuntimeError("Wrong decompressed bytes")
    return size


def _gems(start: int) -> int:
    return sum(gem_stat_requirement(i % 40 + 1, i % 101) for i in range(start, start + 100_000))


def _measure(label: str, work: Callable[[int], int]) -> None:
    tasks = range(16)
    expected = list(map(work, tasks))
    print(label, "checksum", sum(expected))
    for workers in (1, 4):
        samples: list[float] = []
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for _run in range(3):
                start = perf_counter()
                actual = list(pool.map(work, tasks))
                samples.append(perf_counter() - start)
                if actual != expected:
                    raise RuntimeError("Threaded results differ from sequential results")
        print(f"{workers} threads: {median(samples):.3f}s")


if __name__ == "__main__":
    gil = sys._is_gil_enabled()  # pyright: ignore[reportPrivateUsage] - CPython runtime API.  # ruff: ignore[private-member-access] - CPython runtime probe, not just build flags.
    jit = sys._jit.is_enabled()  # pyright: ignore[reportPrivateUsage] - CPython runtime API.  # ruff: ignore[private-member-access] - CPython JIT status is build dependent.
    print(sys.version, "GIL:", gil, "JIT:", jit)
    if gil and sysconfig.get_config_var("Py_GIL_DISABLED"):
        raise RuntimeError("An extension re-enabled the GIL")
    if not getattr(ooz, "RELEASES_GIL", False):
        raise RuntimeError("Install the pinned decoder using tools/ci/runtime.sh")
    _measure("Kraken RLE", _blocks)
    _measure("DAT", _decode)
    _measure("Gems", _gems)
