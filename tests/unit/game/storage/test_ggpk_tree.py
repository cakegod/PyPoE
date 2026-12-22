from io import BytesIO
from struct import pack
from types import SimpleNamespace
from typing import cast, override
lazy from collections.abc import Mapping
lazy from pathlib import Path

import pytest

from pypoe.game.storage.common import AbstractFileSystemNode, FileSystemTypes, ParserError
from pypoe.game.storage.filesystem import FileSystem
from pypoe.game.storage.ggpk import (
    DirectoryRecord,
    FileRecord,
    GGPKFile,
    GGPKRecord,
)
lazy from tests._native import Native

from .examples import Tree, make_archive, make_bundle, make_raw_index

_FIRST_HASH = 2


def _read(tree: Mapping[str, Tree], version: int = 2) -> GGPKFile:
    archive = GGPKFile()
    archive.read(make_archive(tree, version))
    assert archive.build_directory() is not None
    return archive


@pytest.mark.parametrize("version", [2, 4])
@pytest.mark.shared_native
def test_archive_lookup_and_walk_preserve_case_collisions_and_order(
    native: Native | None, version: int
) -> None:
    archive = _read({"Data": {"Épée": b"first", "épée": b"second"}, "top": b"file"}, version)
    root = archive["ROOT"]
    seen = []

    seen: list[tuple[str, int, int | None]] = []

    def visit(*, node: AbstractFileSystemNode, depth: int) -> None:
        seen.append((node.get_path(), depth, getattr(node, "hash", None)))

    root.walk(visit)
    assert seen == [
        ("", 0, None),
        ("Data", 1, 0),
        ("Data/Épée", 2, 0),
        ("Data/épée", 2, 1),
        ("top", 1, 1),
    ]
    item = root["/DATA//ÉPÉE/"]
    assert item.data == b"second"
    assert root[r"DATA\ÉPÉE"] is item
    assert [entry.name for entry in root.search("pée")] == ["Épée", "épée"]
    assert root.search("Data", search_directories=False) == []
    assert item.get_parent() is root
    assert item.get_parent(1) is root["Data"]
    assert item.get_parent(stop_at=root["Data"], make_list=True) == [item]
    assert item.get_parent(make_list=True) == [root["Data"], item]
    with pytest.raises(FileNotFoundError, match="Data/missing not found"):
        root["Data"]["missing"]
    if native is not None:
        raw = make_archive({"Data": {"Épée": b"first", "épée": b"second"}, "top": b"file"}, version)
        assert native("archive.walk", raw) == [list(entry) for entry in seen]
        for query in ("/DATA//ÉPÉE/", r"DATA\ÉPÉE"):
            assert native("archive.get", raw, query) == ["second", ["Data", "Data/épée"]]
        assert native("archive.search", raw, "pée", True) == ["Épée", "épée"]
        assert native("archive.search", raw, "Data", False) == []
        assert "Data/missing not found" in native.reject("archive.get", raw, "Data/missing")


@pytest.mark.shared_native
def test_directory_ignores_absent_offsets_but_rejects_non_content_records(
    native: Native | None,
) -> None:
    archive = _read({"missing": b"", "good": b"payload"})
    directory = archive["ROOT"].record
    assert isinstance(directory, DirectoryRecord)
    entry = directory.entries[0]
    entry.offset = -1
    assert list(archive.build_directory().children) == ["good"]
    root = archive.records[0]
    assert isinstance(root, GGPKRecord)
    entry.offset = root.offsets[1]
    with pytest.raises(ParserError, match="Directory entry does not point to a file or directory"):
        assert archive.build_directory() is not None
    if native is not None:
        raw = make_archive({"missing": b"", "good": b"payload"})
        assert native("archive.replace", raw, 0, -1) == ["good"]
        assert "does not point to a file or directory" in native.reject(
            "archive.replace", raw, 0, root.offsets[1]
        )


@pytest.mark.shared_native
def test_archive_diff_reports_only_shared_paths_with_changed_hashes(
    native: Native | None, tmp_path: Path
) -> None:
    new = _read({"data": {"z": b"1", "same": b"ok", "a": b"2"}, "added": b""})
    old = _read({"data": {"a": b"3", "same": b"ok", "z": b"4", "gone": b""}})
    report = tmp_path / "diff.txt"
    assert new.diff(old, str(report)) == (["added"], ["data/gone"], ["data/a", "data/z"])
    assert report.read_text().endswith("Changed files\n\ndata/a\ndata/z\n")
    if native is not None:
        assert (
            native(
                "archive.diff",
                make_archive({"data": {"z": b"1", "same": b"ok", "a": b"2"}, "added": b""}),
                make_archive({"data": {"a": b"3", "same": b"ok", "z": b"4", "gone": b""}}),
            )
            == report.read_text()
        )


@pytest.mark.shared_native
def test_archive_diff_writes_utf8_report(native: Native | None, tmp_path: Path) -> None:
    new = _read({"é": b"1"})
    old = _read({"a": b"1"})
    report = tmp_path / "diff.txt"
    assert new.diff(old, str(report)) is not None
    assert "é\n" in report.read_bytes().decode("utf-8")
    if native is not None:
        assert (
            native("archive.diff", make_archive({"é": b"1"}), make_archive({"a": b"1"}))
            == report.read_text()
        )


@pytest.mark.shared_native
def test_filesystem_reads_mixed_case_directories_and_files_exactly(
    native: Native | None, tmp_path: Path
) -> None:
    archive = make_archive(
        {
            "Data": {"a": b"data-a", "Épée": b"first", "épée": b"second"},
            "data": {"b": b"data-b"},
        }
    )
    assert (tmp_path / "Content.ggpk").write_bytes(archive) is not None
    fs = FileSystem(str(tmp_path))
    root = fs.build_directory()
    assert root["Data/a"].data == b"data-a"
    assert root["data/b"].data == b"data-b"
    assert root["Data/Épée"].data == b"first"
    assert root["Data/épée"].data == b"second"
    if native is not None:
        assert native("archive.read", archive, ["Data/a", "data/b", "Data/Épée", "Data/épée"]) == [
            "data-a",
            "data-b",
            "first",
            "second",
        ]


@pytest.mark.shared_native
def test_exact_duplicate_names_resolve_to_the_last_disk_entry(native: Native | None) -> None:
    raw = bytearray(make_archive({"a": b"first", "b": b"second"}))
    position = raw.find(b"b\x00\x00\x00")
    assert position >= 0
    raw[position : position + 4] = b"a\x00\x00\x00"
    archive = GGPKFile()
    archive.read(bytes(raw))
    assert archive.file("a").extract().read() == b"second"
    assert archive.build_directory() is not None
    assert archive["a"].data == b"second"
    if native is not None:
        assert native("archive.get", bytes(raw), "a") == ["second", ["a"]]


@pytest.mark.shared_native
def test_archive_diff_compares_only_shared_hashes_in_path_order(
    native: Native | None, tmp_path: Path
) -> None:
    compared: list[int] = []

    class CheckedDigest(int):
        @override
        def __ne__(self, other: object) -> bool:
            compared.append(int(self))
            if self == _FIRST_HASH:
                raise ValueError("unreadable hash")
            return bool(super().__ne__(other))

    new = _read({"z": b"", "added": b"", "b": b"", "a": b""})
    old = _read({"a": b"", "gone": b"", "z": b"", "b": b""})
    for digest, path in enumerate(("a", "b", "z", "added"), start=1):
        new[path].record.hash = CheckedDigest(digest)
    report = tmp_path / "diff.txt"
    with pytest.raises(ValueError, match="unreadable hash"):
        assert new.diff(old, str(report)) is not None
    assert compared == [1, 2]
    assert not report.exists()
    if native is not None:
        assert native(
            "archive.compare",
            make_archive({"z": b"", "added": b"", "b": b"", "a": b""}),
            make_archive({"a": b"", "gone": b"", "z": b"", "b": b""}),
            "b",
        ) == [["a", "b"], "unreadable hash", False]


@pytest.mark.shared_native
def test_joint_directory_keeps_case_distinct_parents(native: Native | None, tmp_path: Path) -> None:
    for name in ("Data", "data"):
        directory = tmp_path / name
        if directory.exists():
            pytest.skip("Case-insensitive filesystem")
        directory.mkdir()
        assert (directory / f"{name}.txt").write_text(name) is not None

    root = FileSystem(str(tmp_path)).build_directory()
    for name in ("Data", "data"):
        (file,) = root.children[name].files
        assert file.get_path() == f"{name}/{name}.txt"
        assert file.data == name.encode()
    assert root["Data/Data.txt"].data == b"Data"
    assert root["data/data.txt"].data == b"data"
    if native is not None:
        assert native("archive.loose", str(tmp_path), ["Data/Data.txt", "data/data.txt"]) == [
            ["Data/Data.txt", "Data"],
            ["data/data.txt", "data"],
        ]


@pytest.mark.shared_native
def test_joint_directory_merges_lowercase_bundle_dirs_into_loose_tree(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "Data").mkdir()
    assert (tmp_path / "Data" / "local.txt").write_bytes(b"disk") is not None
    fs = FileSystem(str(tmp_path))
    directories = {1: SimpleNamespace(path="data", files=["remote.txt"])}
    monkeypatch.setattr(fs, "index", SimpleNamespace(directories=directories))
    root = fs.build_directory()
    assert root["Data/local.txt"].file_system_type is FileSystemTypes.DISK
    assert root["Data/remote.txt"].file_system_type is FileSystemTypes.BUNDLE
    assert "data" not in root.children
    if native is not None:
        assert native(
            "archive.sources",
            str(tmp_path),
            ["data/remote.txt"],
            ["Data/local.txt", "Data/remote.txt"],
        ) == [["Data"], ["disk", "bundle"]]


@pytest.mark.shared_native
def test_joint_directory_preserves_source_precedence(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert (tmp_path / "Content.ggpk").write_bytes(
        make_archive({"Data": {"a": b"ggpk", "b": b""}})
    ) is not None
    assert (tmp_path / "loose").write_bytes(b"disk") is not None
    (tmp_path / "Data").mkdir()
    assert (tmp_path / "Data" / "local").write_bytes(b"local") is not None
    fs = FileSystem(str(tmp_path))
    directories = {
        1: SimpleNamespace(path="Data", files=["b"]),
        2: SimpleNamespace(path="Data/Other", files=["c"]),
    }
    monkeypatch.setattr(fs, "index", SimpleNamespace(directories=directories))
    root = fs.build_directory()
    assert "" not in root.children
    assert root["loose"].file_system_type is FileSystemTypes.DISK
    assert root["Data/local"].file_system_type is FileSystemTypes.DISK
    assert root["data/a"].file_system_type is FileSystemTypes.GGPK
    assert root["Data/b"].file_system_type is FileSystemTypes.BUNDLE
    assert root["Data/Other"].is_directory
    assert root["Data/Other/c"].get_path() == "Data/Other/c"
    if native is not None:
        assert native(
            "archive.sources",
            str(tmp_path),
            ["data/a", "data/b", "data/Other/c"],
            ["loose", "Data/local", "data/a", "Data/b", "Data/Other", "Data/Other/c"],
        ) == [["Data"], ["disk", "disk", "ggpk", "bundle", "directory", "bundle"]]


@pytest.mark.parametrize("version", [2, 4, 8])
@pytest.mark.shared_native
def test_archive_record_headers_round_trip_without_writing_file_data(
    native: Native | None, version: int
) -> None:
    raw = make_archive({"Épée": {"☃🌙": b"\x00payload", "empty": b""}}, version)
    archive = GGPKFile()
    archive.read(raw)
    output = BytesIO()
    for record in archive.records.values():
        assert output.tell() == record.offset
        record.write(output)
        if isinstance(record, FileRecord):
            assert output.tell() == record.data_start
            source = BytesIO(raw)
            extracted = record.extract(source)
            assert extracted.tell() == 0
            assert source.tell() == record.data_start + record.data_length
            assert output.write(extracted.read()) is not None
            assert extracted.seek(0) is not None
            assert extracted.write(b"changed") is not None
            assert source.getvalue() == raw
            assert record.extract().read() == raw[record.data_start : source.tell()]
    assert output.getvalue() == raw
    if native is not None:
        assert native("archive.rewrite", raw) == raw.hex()


@pytest.mark.shared_native
def test_archive_invalid_header_does_not_write_a_partial_record(native: Native | None) -> None:
    archive = _read({"file": b"data"})
    directory = archive["ROOT"].record
    file = archive["file"].record
    assert isinstance(file, FileRecord)
    output = BytesIO()
    assert isinstance(directory, DirectoryRecord)
    directory.entries_length += 1
    with pytest.raises(ValueError, match="Numbers of entries must match"):
        directory.write(output)
    for record in (directory, file):
        record.hash = 1 << 256
        with pytest.raises(ValueError, match="Hash must be 32 bytes, was 33 bytes"):
            record.write(output)
    assert output.getvalue() == b""
    if native is not None:
        raw = make_archive({"file": b"data"})
        for change, reason in (
            ("count", "Numbers of entries"),
            ("file_hash", "Hash must be 32 bytes"),
            ("directory_hash", "Hash must be 32 bytes"),
        ):
            assert reason in native.reject("archive.rewrite", raw, change)


@pytest.mark.shared_native
def test_archive_failed_read_is_not_an_empty_file(native: Native | None) -> None:
    class FailedRead(BytesIO):
        @override
        def read(self, size: int | None = -1, /) -> bytes:
            del size
            raise TypeError("bytes-like object")

    failed_record = _read({"file": b"data"})["file"].record
    assert isinstance(failed_record, FileRecord)
    with pytest.raises(TypeError, match="bytes-like object"):
        assert failed_record.extract(FailedRead()) is not None
    if native is not None:
        assert "read" in native.reject(
            "archive.read", make_archive({"file": b"data"}), ["file"], True
        )


@pytest.mark.obsolete(
    "Python buffer exports retained by exception tracebacks have no native counterpart"
)
def test_archive_rejected_view_does_not_pin_source_in_traceback() -> None:
    source = bytearray(b"abcdefghij")

    class StridedRead(BytesIO):
        @override
        def read(self, size: int | None = -1, /) -> bytes:
            del size
            return cast("bytes", cast("object", memoryview(source)[::2]))

    strided_record = _read({"file": b"acegi"})["file"].record
    assert isinstance(strided_record, FileRecord)
    with pytest.raises(BufferError) as rejected:
        assert strided_record.extract(StridedRead()) is not None

    source.extend(b"k")
    assert rejected.value.__traceback__ is not None


@pytest.mark.parametrize("sparse", [True, False])
@pytest.mark.shared_native
def test_archive_bundle_lookup_reads_only_necessary_headers_and_chunks(
    native: Native | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    sparse: bool,
) -> None:
    from pypoe.game.storage.bundle import fnv1a_64

    chunks = [b"a" * 256, b"b" * 256, b"c" * 6]
    raw = make_raw_index([(fnv1a_64(b"data/test++"), 510, 5)])
    archive = make_archive(
        {
            "Unused": {"do-not-scan": b"payload"},
            "Bundles2": {"_.index.bin": make_bundle([raw]), "test.bundle.bin": make_bundle(chunks)},
            "Data": {"test": b"unpacked", "other": b"plain"},
        }
    )
    path = tmp_path / "Content.ggpk"
    assert path.write_bytes(archive) is not None
    decoded: list[bytes] = []

    def decode(chunk: bytes, size: int) -> bytes:
        assert len(chunk) == size
        decoded.append(chunk)
        return chunk

    monkeypatch.setattr("pypoe.game.storage.bundle.ooz.decompress", decode)

    def no_whole_file(*args: object) -> bytes:
        del args
        raise AssertionError("copied an entire packed file")

    with monkeypatch.context() as context:
        context.setattr(FileRecord, "extract", no_whole_file)
        fs = FileSystem(str(tmp_path), sparse_lookup=sparse)
        assert decoded == [raw]
        for _ in range(2):
            assert fs.get_file("Data/Test") == b"bbccc"
        assert decoded == [raw, *chunks[1:]]
    assert fs.ggpk is not None
    assert fs.ggpk.directory is None
    assert "do-not-scan" not in {getattr(record, "name", "") for record in fs.ggpk.records.values()}
    assert fs.get_file("Data/other") == b"plain"
    assert fs.ggpk.file("Data/test").extract().read() == b"unpacked"
    if native is not None:
        assert native(
            "archive.bundle", str(path), sparse, ["Data/Test", "Data/other", "Data/test"]
        ) == [["bbccc", "plain", "unpacked"], [1, 2], False]


@pytest.mark.shared_native
def test_invalid_ggpk_spans_and_cycles_fail_before_extraction(native: Native | None) -> None:
    raw = bytearray(make_archive({"file": b"payload"}))
    for length in (0, 7, len(raw) + 1):
        raw[28:32] = pack("<I", length)
        with pytest.raises(ParserError, match="length"):
            GGPKFile().read(bytes(raw))
    raw = bytearray(make_archive({"loop": {}}))
    raw[28 + 50 + 4 : 28 + 50 + 12] = pack("<q", 28)
    graph = GGPKFile()
    graph.read(bytes(raw), lazy=True)
    with pytest.raises(ParserError, match="Repeated"):
        assert graph.build_directory() is not None
    if native is not None:
        assert "Repeated" in native.reject("archive.walk", bytes(raw))
        invalid = bytearray(make_archive({"file": b"payload"}))
        for length in (0, 7, len(invalid) + 1):
            invalid[28:32] = pack("<I", length)
            assert "length" in native.reject("archive.walk", bytes(invalid))
