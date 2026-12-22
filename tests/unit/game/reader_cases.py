"""Deterministic binary inputs shared by Python and the native reader test."""

from pathlib import Path
from random import Random
from struct import error, pack, pack_into

import pytest

from pypoe.game.storage import LocalSpan
from pypoe.game.storage.bundle import Bundle, Index, fnv1a_64
from pypoe.game.storage.ggpk import GGPKFile
from tests.unit.game.formats.test_dat_properties import check_list, list_sample
from tests.unit.game.storage.examples import make_archive, make_bundle, make_raw_index


def stored_bundle(data: bytes) -> bytes:
    """Wrap each block as a raw Kraken chunk.

    Returns:
        The encoded bundle with decoded lengths in the header.
    """
    chunks = [b"\x4c\x06" + data[i : i + 256] for i in range(0, len(data), 256)]
    encoded = bytearray(make_bundle(chunks))
    pack_into("<I", encoded, 0, len(data))
    pack_into("<Q", encoded, 20, len(data))
    return bytes(encoded)


def _lists(root: Path, rng: Random) -> None:
    with (root / "lists.bin").open("wb") as out:
        for i in range(200):
            x64, padded = bool(i & 1), bool(i & 2)
            numbers = [0, 0xFEFEFEFE, 0xFFFFFFFF, 0xFEFEFEFEFEFEFEFE, 2**64 - 1, 2**63]
            numbers.extend(rng.getrandbits(64) for _ in range(26))
            rng.shuffle(numbers)
            numbers = numbers[: (i // 4) % 33]
            excess = (0, 0, 1, 0xFFFFFFFF)[(i // 4) % 4]
            raw, expected = list_sample(numbers, excess, x64=x64, padded=padded)
            check_list(raw, expected, x64=x64, padded=padded, truncated=bool(excess))
            _ = out.write(
                pack("<IBBBB", len(raw), 8 if x64 else 4, padded, bool(excess), len(expected))
            )
            _ = out.write(raw)
            for n in expected:
                _ = out.write(pack("<BQ", n is None, n or 0))


def _archive(case: Path, data: bytes, i: int) -> None:
    # Duplicate disk entries must select the last record, not the first.
    version = 4 if i % 2 else 2
    raw = make_archive({"Data": {"a": b"first", "b": data}}, version)
    codec = "utf-32le" if i % 2 else "utf-16le"
    name = "b\0".encode(codec)
    assert raw[-16 - len(data) - len(name) : -16 - len(data)] == name
    at = len(raw) - 16 - len(data) - len(name)
    _ = (case / "Content.ggpk").write_bytes(raw[:at] + "a\0".encode(codec) + raw[at + len(name) :])
    archive = GGPKFile()
    archive.read((case / "Content.ggpk").read_bytes())
    assert archive.file("Data/a").extract().read() == data


def _index(case: Path, rng: Random, i: int) -> None:
    rows = [(rng.getrandbits(64), j, 1) for j in range(1 + i % 30)]
    key = fnv1a_64(b"data/a++")
    rows[0] = (key, 0, 1)
    rows.append((key, i, 2))
    # The truncated copy ends inside the final file record, not its outer container.
    cutoff = 20 + 20 * len(rows) - 1 - i % 20
    raw = make_raw_index(rows)
    for folder, payload in ((case / "valid", raw), (case, raw[:cutoff])):
        bundles = folder / "Bundles2"
        bundles.mkdir(parents=True, exist_ok=True)
        encoded = stored_bundle(payload)
        _ = (bundles / "_.index.bin").write_bytes(encoded)
        index = Index()
        if payload == raw:
            index.read(encoded)
            assert index.files[key].file_offset == i
        else:
            with pytest.raises(error, match="Truncated bundle index"):
                index.read(encoded)


def generate(root: Path) -> None:
    """Use a fixed seed so case numbers in native failures are reproducible."""
    rng = Random(202606)  # ruff: ignore[suspicious-non-cryptographic-random-usage] - reproducible test vectors
    root.mkdir(exist_ok=True, parents=True)
    _lists(root, rng)
    for i in range(100):
        case = root / str(i)
        _index(case, rng, i)
        # Each span has neighbours: an overread cannot be hidden by EOF.
        data = rng.randbytes(256 * (1 + i % 8) + (0, 1, 17, 255)[(i // 8) % 4])
        _ = (case / "container").write_bytes(b"prefix" + stored_bundle(data) + b"following")
        _ = (case / "payload").write_bytes(data)
        path = case / "container"
        bundle = Bundle()
        bundle.open_local(LocalSpan(str(path), 6, path.stat().st_size - 15))
        assert bundle.decompress() == data
        _archive(case, data, i)
    cache = root / "cache" / "Bundles2"
    cache.mkdir(parents=True, exist_ok=True)
    _ = (cache / "test.bundle.bin").write_bytes(
        stored_bundle(b"".join(bytes([i]) * 256 for i in range(24)))
    )


if __name__ == "__main__":
    generate(Path(".cache/goose/reader-cases"))
