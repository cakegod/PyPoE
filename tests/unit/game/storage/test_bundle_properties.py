import struct

import pytest
from hypothesis import given
from hypothesis import strategies as st

from PyPoE.game.storage.bundle import ENCODE_TYPES, Bundle, BundleSpan, Index


def _bundle(chunks):
    size = sum(map(len, chunks))
    sizes = struct.pack(f"<{len(chunks)}I", *map(len, chunks))
    return (
        struct.pack("<III", size, size, 48 + len(sizes))
        + struct.pack(
            "<IIQQIIIIII", ENCODE_TYPES.KRAKEN, 0, size, size, len(chunks), 256, 0, 0, 0, 0
        )
        + sizes
        + b"".join(chunks)
    )


def _raw_index(entries):
    return (
        struct.pack("<II4sII", 1, 4, b"test", 256, len(entries))
        + b"".join(
            struct.pack("<QIII", file_hash, 0, offset, size) for file_hash, offset, size in entries
        )
        + struct.pack("<IQIII", 1, 0x07E47507B4A92E53, 0, 0, 0)
        + _bundle([b"paths"])
    )


class _UncompressedIndex(Index):
    def decompress(self, start: int = 0, end: int | None = None) -> bytes:
        # Exercise only the index parser, not the native decoder, with generated data.
        chunks = self.data
        assert isinstance(chunks, dict)
        payload = b"".join(chunks.values())
        self.data = payload
        return payload


_hashes = st.one_of(st.integers(0, 4), st.integers(0, 2**64 - 1), st.just(2**64 - 1))
_u32 = st.integers(0, 2**32 - 1)
_entries = st.lists(st.tuples(_hashes, _u32, _u32), max_size=30)


@given(_entries)
def test_index_records_and_duplicate_hashes(entries):
    index = _UncompressedIndex()
    index.read(_bundle([_raw_index(entries)]))
    assert list(index.files) == [row[0] for row in entries]
    for key, offset, size in {key: (key, offset, size) for key, offset, size in entries}.values():
        record = index.files[key]
        assert (record.hash, record.file_offset, record.file_size) == (key, offset, size)
        assert type(record.hash) is int
        assert type(record.file_offset) is int
        assert type(record.file_size) is int
        assert record.bundle.name == "test"
    missing = next(key for key in range(len(entries) + 1) if key not in [row[0] for row in entries])
    with pytest.raises(KeyError):
        index.files[missing]


@given(_entries.filter(bool), st.data())
def test_index_rejects_truncated_file_record_sections(entries, data):
    cutoff = data.draw(st.integers(20, 20 + 20 * len(entries) - 1))
    index = _UncompressedIndex()
    with pytest.raises(struct.error):
        index.read(_bundle([_raw_index(entries)[:cutoff]]))


@given(st.lists(st.binary(min_size=1, max_size=30), min_size=1, max_size=8), st.data())
def test_bundle_chunk_boundaries_and_truncation(chunks, data):
    raw = _bundle(chunks)
    bundle = Bundle()
    bundle.read(raw)
    assert isinstance(bundle.data, dict)
    assert list(bundle.data.values()) == chunks

    cutoff = data.draw(st.integers(0, len(raw) - 1))
    with pytest.raises(struct.error):
        Bundle().read(raw[:cutoff])


def test_full_final_chunk_uses_the_full_chunk_size(monkeypatch):
    bundle = Bundle()
    block = b"x" * 256
    bundle.read(_bundle([block, block]))
    lengths: list[int] = []

    def decode(chunk: bytes, length: int) -> bytes:
        lengths.append(length)
        return chunk

    monkeypatch.setattr("PyPoE.game.storage.bundle.ooz.decompress", decode)
    assert bundle.decompress() == block * 2
    assert lengths == [256, 256]
    assert bundle.payload == block * 2


def test_extract_decodes_overlapping_chunks_once(monkeypatch):
    chunks = [b"a" * 256, b"b" * 256, b"c" * 8]
    bundle = Bundle()
    bundle.read(_bundle(chunks))
    decoded = []

    def decode(chunk, size):
        decoded.append(chunk)
        assert len(chunk) == size
        return chunk

    monkeypatch.setattr("PyPoE.game.storage.bundle.ooz.decompress", decode)
    assert bundle.extract(BundleSpan(510, 5)) == b"bbccc"
    assert bundle.extract(BundleSpan(512, 3)) == b"ccc"
    assert bundle.extract(BundleSpan(520, 0)) == b""
    assert decoded == chunks[1:]
    with pytest.raises(ValueError, match="past the unpacked bundle"):
        bundle.extract(BundleSpan(519, 2))
    assert bundle.decompress() == b"".join(chunks)
    assert decoded == [chunks[1], chunks[2], chunks[0]]


def test_sparse_index_uses_last_duplicate_and_supports_large_lookups():
    index = _UncompressedIndex(sparse_lookup=True)
    key = 2**64 - 1
    index.read(_bundle([_raw_index([(key, 1, 3), (key, 2, 4)])]))
    assert index._file_lookup is None
    assert index.files[key].file_offset == 2
    for missing in range(129):
        assert missing not in index.files
    assert index._file_lookup is not None
    assert index.files[key].file_offset == 2


def test_local_bundle_retains_only_requested_chunks(tmp_path, monkeypatch):
    chunks = [b"a" * 256, b"b" * 256, b"c" * 10]
    path = tmp_path / "local.bundle.bin"
    path.write_bytes(_bundle(chunks))
    monkeypatch.setattr("PyPoE.game.storage.bundle.ooz.decompress", lambda raw, size: raw)
    bundle = Bundle()
    bundle._open_local(str(path))
    assert bundle.data == {}
    assert bundle.extract(BundleSpan(510, 5)) == b"bbccc"
    assert bundle.data == {1: chunks[1], 2: chunks[2]}
    assert bundle.decompress() == b"".join(chunks)
    path.write_bytes(_bundle(chunks)[:-1])
    with pytest.raises(struct.error):
        Bundle()._open_local(str(path))
