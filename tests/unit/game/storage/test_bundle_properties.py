import struct
from typing import cast, override
lazy from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
lazy from hypothesis.strategies import DataObject

from pypoe.game.storage import LocalSpan
from pypoe.game.storage.bundle import (
    HASH_ALGORITHM,
    PATH_TYPES,
    Bundle,
    BundleSpan,
    Index,
    fnv1a_64,
)

from .examples import make_bundle, make_raw_index

IndexEntry = tuple[int, int, int]
_DUPLICATE_OFFSET = 2
_KNOWN_FILE_OFFSET = 7
_SECOND_FILE_OFFSET = 3
_LARGE_KEY_OFFSET = 9
_ABSENT_KEY = 131077
_LAST_ENTRY_INDEX = 24
_VERIFIED_SIZE = 273


def _identity_decompress(raw: bytes, size: int) -> bytes:
    del size
    return raw


def _upper_decompress(raw: bytes, size: int) -> bytes:
    del size
    return raw.upper()


def _identity_unpack(index: int, raw: bytes) -> bytes:
    del index
    return raw


def _truncating_unpack(index: int, raw: bytes) -> bytes:
    del index
    return raw[:-1]


class _UncompressedIndex(Index):
    @override
    def _unpack(self, index: int, raw: bytes) -> bytes:
        # Exercise only the index parser, not the native decoder, with generated data.
        return raw


_hashes = st.one_of(st.integers(0, 4), st.integers(0, 2**64 - 1), st.just(2**64 - 1))
_u32 = st.integers(0, 2**32 - 1)
_entries = st.lists(st.tuples(_hashes, _u32, _u32), max_size=30)


@given(_entries)
def test_index_records_and_duplicate_hashes(entries: list[IndexEntry]) -> None:
    index = _UncompressedIndex()
    index.read(make_bundle([make_raw_index(entries)]))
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


@pytest.mark.ported("reader_properties.goose")
@given(_entries.filter(bool), st.data())
def test_index_rejects_truncated_file_record_sections(
    entries: list[IndexEntry], data: DataObject
) -> None:
    cutoff = data.draw(st.integers(20, 20 + 20 * len(entries) - 1))
    index = _UncompressedIndex()
    with pytest.raises(struct.error):
        index.read(make_bundle([make_raw_index(entries)[:cutoff]]))


@pytest.mark.ported("reader_properties.goose")
@given(st.lists(st.binary(min_size=1, max_size=30), min_size=1, max_size=8), st.data())
def test_bundle_chunk_boundaries_and_truncation(chunks: list[bytes], data: DataObject) -> None:
    raw = make_bundle(chunks)
    bundle = Bundle()
    bundle.read(raw)
    assert isinstance(bundle.data, dict)
    assert list(bundle.data.values()) == chunks

    cutoff = data.draw(st.integers(0, len(raw) - 1))
    with pytest.raises(struct.error):
        Bundle().read(raw[:cutoff])


def test_path_hash_normalizes_case_and_detects_directories() -> None:
    index = Index()
    index.hash_algorithm = HASH_ALGORITHM.FNV1A64
    assert index.get_hash("Data/") == index.get_hash(b"Data", PATH_TYPES.DIR) == fnv1a_64(b"Data++")
    assert (
        index.get_hash("Data/", PATH_TYPES.FILE) == index.get_hash(b"DATA") == fnv1a_64(b"data++")
    )
    index.hash_algorithm = HASH_ALGORITHM.MURMURHASH64A
    assert index.get_hash("Data/") == index.get_hash(b"data") == index.get_hash(b"DATA")


@pytest.mark.parametrize("local", [False, True])
def test_decode_returns_only_requested_chunks_and_opens_local_spans_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    local: bool,
) -> None:
    bundle = Bundle()
    blocks = [b"a" * 256, b"b" * 256, b"c" * 5]
    raw = make_bundle(blocks)
    if local:
        path = tmp_path / "archive"
        assert path.write_bytes(b"prefix" + raw + b"suffix") is not None
        bundle.open_local(LocalSpan(str(path), 6, len(raw)))
    else:
        bundle.read(raw)
    opens: list[int] = []
    original = LocalSpan.open

    def track(source: LocalSpan, offset: int = 0) -> object:
        opens.append(offset)
        return original(source, offset)

    monkeypatch.setattr(LocalSpan, "open", track)
    monkeypatch.setattr("pypoe.game.storage.bundle.ooz.decompress", _upper_decompress)
    assert bundle.decompress(1, 3) == (blocks[1] + blocks[2]).upper()
    assert bundle.decompress(2) == blocks[2].upper()
    assert bundle.decompress(1, 1) == b""
    assert len(opens) == int(local)
    assert not bundle.is_decompressed
    assert bundle.decompress() == b"".join(blocks).upper()
    assert bundle.decompress(1, 2) == blocks[1].upper()
    for start, end in [(-1, 1), (2, 1), (0, 4)]:
        with pytest.raises(ValueError, match="range"):
            assert bundle.decompress(start, end) is not None
    with pytest.raises(ValueError, match="span"):
        assert BundleSpan(-1, 1) is not None


@pytest.mark.ported("reader_properties.goose")
def test_full_final_chunk_uses_the_full_chunk_size(monkeypatch: pytest.MonkeyPatch) -> None:
    bundle = Bundle()
    block = b"x" * 256
    bundle.read(make_bundle([block, block]))
    lengths: list[int] = []

    def decode(chunk: bytes, length: int) -> bytes:
        lengths.append(length)
        return chunk

    monkeypatch.setattr("pypoe.game.storage.bundle.ooz.decompress", decode)
    assert bundle.decompress() == block * 2
    assert lengths == [256, 256]
    assert bundle.payload == block * 2


@pytest.mark.ported("reader_properties.goose")
def test_extract_decodes_overlapping_chunks_once(monkeypatch: pytest.MonkeyPatch) -> None:
    chunks = [b"a" * 256, b"b" * 256, b"c" * 8]
    bundle = Bundle()
    bundle.read(make_bundle(chunks))
    decoded: list[bytes] = []

    def decode(chunk: bytes, size: int) -> bytes:
        decoded.append(chunk)
        assert len(chunk) == size
        return chunk

    monkeypatch.setattr("pypoe.game.storage.bundle.ooz.decompress", decode)
    assert bundle.extract(BundleSpan(510, 5)) == b"bbccc"
    assert bundle.extract(BundleSpan(512, 3)) == b"ccc"
    assert bundle.extract(BundleSpan(520, 0)) == b""
    assert decoded == chunks[1:]
    with pytest.raises(ValueError, match="past the unpacked bundle"):
        assert bundle.extract(BundleSpan(519, 2)) is not None
    assert bundle.decompress() == b"".join(chunks)
    assert decoded == [chunks[1], chunks[2], chunks[0]]


def test_sparse_index_uses_last_duplicate_and_supports_large_lookups() -> None:
    index = _UncompressedIndex(sparse_lookup=True)
    key = 2**64 - 1
    index.read(make_bundle([make_raw_index([(key, 1, 3), (key, _DUPLICATE_OFFSET, 4)])]))
    assert cast("object", vars(index)["_file_lookup"]) is None
    assert index.files[key].file_offset == _DUPLICATE_OFFSET
    for missing in range(129):
        assert missing not in index.files
    assert cast("object", vars(index)["_file_lookup"]) is not None
    assert index.files[key].file_offset == _DUPLICATE_OFFSET


def test_hash_bucket_checks_the_whole_key_and_preserves_input_order() -> None:
    entries = [
        (5, 1, 2),
        (65541, _SECOND_FILE_OFFSET, 4),
        (5, _KNOWN_FILE_OFFSET, 8),
        (2**63 + 5, _LARGE_KEY_OFFSET, 10),
    ]
    index = _UncompressedIndex()
    index.read(make_bundle([make_raw_index(entries)]))
    assert list(index.files) == [key for key, _, _ in entries]
    assert index.files[5].file_offset == _KNOWN_FILE_OFFSET
    assert index.files[65541].file_offset == _SECOND_FILE_OFFSET
    assert index.files[2**63 + 5].file_offset == _LARGE_KEY_OFFSET
    assert _ABSENT_KEY not in index.files


def test_local_index_defers_paths_and_handles_split_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Split the packed file and directory records, then leave several path chunks.
    paths = b"".join(struct.pack("<I", 1) + f"Data/File{i}\0".encode() for i in range(90))
    raw = make_raw_index([(i, i, 1) for i in range(25)], paths)
    chunks = [raw[i : i + 256] for i in range(0, len(raw), 256)]
    path = tmp_path / "index.bin"
    assert path.write_bytes(make_bundle(chunks)) is not None
    decoded: list[bytes] = []

    def decode(chunk: bytes, size: int) -> bytes:
        decoded.append(chunk)
        assert len(chunk) == size
        return chunk

    monkeypatch.setattr("pypoe.game.storage.bundle.ooz.decompress", decode)
    index = Index(sparse_lookup=True)
    index.read_local(str(path))
    assert index.files[_LAST_ENTRY_INDEX].file_offset == _LAST_ENTRY_INDEX
    assert 0 < len(decoded) < len(chunks)
    assert index.get_dir_record("").files == [f"File{i}" for i in range(90)]
    size = len(decoded)
    assert index.get_dir_record("").path == "Data"
    assert len(decoded) == size


@pytest.mark.parametrize("local", [False, True])
def test_directory_lookup_reads_only_its_nested_chunks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, local: bool
) -> None:
    folders = ["", *(f"Data/Dir{i}" for i in range(63))]
    names = [
        struct.pack("<I", 1) + f"{name}/File{i}.txt\0".encode() for i, name in enumerate(folders)
    ]
    records = b"".join(
        struct.pack("<QIII", fnv1a_64((folder + "++").encode()), i * 256, len(names[i]), 0)
        for i, folder in enumerate(folders)
    )
    paths = make_bundle([name.ljust(256, b".") for name in names])
    raw = struct.pack("<III", 0, 0, len(folders)) + records + paths
    packed = make_bundle([raw[i : i + 256] for i in range(0, len(raw), 256)])
    decoded: list[bytes] = []

    def decode(chunk: bytes, size: int) -> bytes:
        assert len(chunk) == size
        decoded.append(chunk)
        return chunk

    monkeypatch.setattr("pypoe.game.storage.bundle.ooz.decompress", decode)
    index = Index(sparse_lookup=True)
    if local:
        source = tmp_path / "embedded"
        assert source.write_bytes(b"prefix" + packed + b"suffix")
        index.read_local(LocalSpan(str(source), 6, len(packed)))
    else:
        index.read(packed)
    decoded.clear()
    assert index.get_dir_record(folders[-1]).files == ["File63.txt"]
    # One inner chunk can straddle two chunks in the enclosing index.
    assert len(decoded) == (3 if local else 1)
    decoded.clear()
    assert index.get_dir_record(folders[-1]).path == folders[-1]
    assert not decoded
    assert index.get_dir_record(folders[1]).files == ["File1.txt"]
    assert index.get_dir_record(folders[32]).files == ["File32.txt"]


def test_malformed_path_terminates() -> None:
    with pytest.raises(ValueError, match="Unterminated path"):
        assert Index.make_paths(struct.pack("<I", 1) + b"bad") is not None


def test_directory_name_does_not_expand_or_retain_its_whole_file_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = b"".join(struct.pack("<I", 1) + f"Data/File{i}\0".encode() for i in range(90))
    monkeypatch.setattr("pypoe.game.storage.bundle.ooz.decompress", _identity_decompress)
    index = _UncompressedIndex()
    index.read(make_bundle([make_raw_index([(5, _KNOWN_FILE_OFFSET, 9)], paths)]))
    directory = index.get_dir_record("")
    assert directory.path == "Data"
    assert directory.loaded_paths is None
    assert directory.files == [f"File{i}" for i in range(90)]
    assert index.files[5].file_offset == _KNOWN_FILE_OFFSET


@pytest.mark.ported("reader_properties.goose")
def test_local_bundle_retains_only_requested_chunks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chunks = [b"a" * 256, b"b" * 256, b"c" * 10]
    path = tmp_path / "local.bundle.bin"
    assert path.write_bytes(make_bundle(chunks)) is not None
    monkeypatch.setattr("pypoe.game.storage.bundle.ooz.decompress", _identity_decompress)
    bundle = Bundle()
    bundle.open_local(str(path))
    assert bundle.data == {}
    assert bundle.extract(BundleSpan(510, 5)) == b"bbccc"
    assert bundle.data == {1: chunks[1], 2: chunks[2]}
    assert bundle.decompress() == b"".join(chunks)
    assert path.write_bytes(make_bundle(chunks)[:-1]) is not None
    with pytest.raises(struct.error):
        Bundle().open_local(str(path))


@pytest.mark.ported("reader_properties.goose")
def test_local_chunk_cache_can_reread_old_ranges_without_losing_the_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chunks = [bytes([i]) * 256 for i in range(24)]
    path = tmp_path / "cache.bundle.bin"
    assert path.write_bytes(make_bundle(chunks))
    monkeypatch.setattr("pypoe.game.storage.bundle.ooz.decompress", _identity_decompress)
    bundle = Bundle()
    bundle.open_local(path)
    for i, block in enumerate(chunks):
        assert bundle.extract(BundleSpan(i * 256, 256)) == block
    assert isinstance(bundle.data, dict)
    assert 0 < len(bundle.data) < len(chunks)
    assert bundle.extract(BundleSpan(0, 256)) == chunks[0]
    assert bundle.decompress() == b"".join(chunks)
    assert bundle.payload == b"".join(chunks)


def test_bundle_verification_decodes_every_chunk_without_caching(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "cache.bundle.bin"
    assert path.write_bytes(make_bundle([b"a" * 256, b"b" * 17])) is not None
    bundle = Bundle()
    monkeypatch.setattr(bundle, "_unpack", _identity_unpack)
    assert bundle.verify_file(str(path)) == _VERIFIED_SIZE
    assert not bundle.data
    monkeypatch.setattr(bundle, "_unpack", _truncating_unpack)
    with pytest.raises(ValueError, match="Expected 273 decoded bytes"):
        assert bundle.verify_file(str(path)) is not None
    assert path.write_bytes(path.read_bytes()[:-1]) is not None
    with pytest.raises(struct.error, match="Truncated bundle chunk data"):
        assert bundle.verify_file(str(path)) is not None


@pytest.mark.ported("reader_properties.goose")
def test_local_source_cannot_borrow_bytes_from_a_neighbour(tmp_path: Path) -> None:
    chunk = make_bundle([b"abc"])
    path = tmp_path / "container"
    assert path.write_bytes(b"prefix" + chunk + b"following") is not None
    for length in (59, 62, len(chunk) - 1):
        with pytest.raises(struct.error, match="Truncated bundle"):
            Bundle().open_local(LocalSpan(str(path), 6, length))


@pytest.mark.parametrize("local", [False, True])
def test_parallel_chunk_failure_preserves_order_and_cached_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, local: bool
) -> None:
    from threading import Barrier, current_thread, main_thread

    import ooz

    chunks = [bytes([i]) * 256 for i in range(32)]
    raw = make_bundle(chunks)
    bundle = Bundle()
    if local:
        path = tmp_path / "bundle"
        assert path.write_bytes(raw) == len(raw)
        bundle.open_local(path)
    else:
        bundle.read(raw)
    monkeypatch.setattr(ooz, "RELEASES_GIL", 1, raising=False)
    monkeypatch.setattr("pypoe.game.storage.bundle._DECODE_WORKERS", 2)
    ready = Barrier(2, timeout=5)

    def fail(block: bytes, size: int) -> bytes:
        assert current_thread() is not main_thread()
        if block in chunks[:2]:
            _ = ready.wait()
        if block == chunks[1]:
            raise RuntimeError("broken block")
        return block[:size]

    monkeypatch.setattr(ooz, "decompress", fail)
    with pytest.raises(RuntimeError, match="broken block"):
        assert bundle.decompress() is not None
    assert not bundle.is_decompressed

    def retry(block: bytes, size: int) -> bytes:
        assert block != chunks[0]
        return block[:size]

    monkeypatch.setattr(ooz, "decompress", retry)
    assert bundle.decompress() == b"".join(chunks)
