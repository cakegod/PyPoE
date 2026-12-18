from io import BytesIO
from struct import pack
from types import SimpleNamespace

import pytest

from PyPoE.game.formats.common import FILE_SYSTEM_TYPES, ParserError
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.game.storage.ggpk import FileRecord, GGPKFile

from .examples import _archive, _bundle, _raw_index


def _read(tree, version=2):
    archive = GGPKFile()
    archive.read(_archive(tree, version))
    archive.build_directory()
    return archive


@pytest.mark.parametrize("version", [2, 4])
def test_archive_lookup_and_walk_preserve_case_collisions_and_order(version) -> None:
    archive = _read({"Data": {"Épée": b"first", "épée": b"second"}, "top": b"file"}, version)
    root = archive["ROOT"]
    seen = []

    def visit(*, node, depth):
        seen.append((node.get_path(), depth, node.hash))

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


def test_directory_ignores_absent_offsets_but_rejects_non_content_records() -> None:
    archive = _read({"missing": b"", "good": b"payload"})
    entry = archive["ROOT"].record.entries[0]
    entry.offset = -1
    assert list(archive.build_directory().children) == ["good"]
    entry.offset = archive.records[0].offsets[1]
    with pytest.raises(ParserError, match="Directory entry does not point to a file or directory"):
        archive.build_directory()


def test_archive_diff_reports_only_shared_paths_with_changed_hashes(tmp_path) -> None:
    new = _read({"data": {"z": b"1", "same": b"ok", "a": b"2"}, "added": b""})
    old = _read({"data": {"a": b"3", "same": b"ok", "z": b"4", "gone": b""}})
    report = tmp_path / "diff.txt"
    assert new.diff(old, str(report)) == (["added"], ["data/gone"], ["data/a", "data/z"])
    assert report.read_text().endswith("Changed files\n\ndata/a\ndata/z\n")


def test_archive_diff_writes_utf8_report(tmp_path) -> None:
    new = _read({"é": b"1"})
    old = _read({"a": b"1"})
    report = tmp_path / "diff.txt"
    new.diff(old, str(report))
    assert "é\n" in report.read_bytes().decode("utf-8")


def test_filesystem_reads_mixed_case_directories_and_files_exactly(tmp_path) -> None:
    archive = _archive(
        {
            "Data": {"a": b"data-a", "Épée": b"first", "épée": b"second"},
            "data": {"b": b"data-b"},
        }
    )
    (tmp_path / "Content.ggpk").write_bytes(archive)
    fs = FileSystem(str(tmp_path))
    root = fs.build_directory()
    assert root["Data/a"].data == b"data-a"
    assert root["data/b"].data == b"data-b"
    assert root["Data/Épée"].data == b"first"
    assert root["Data/épée"].data == b"second"


def test_exact_duplicate_names_resolve_to_the_last_disk_entry(tmp_path) -> None:
    raw = bytearray(_archive({"a": b"first", "b": b"second"}))
    position = raw.find(b"b\x00\x00\x00")
    assert position >= 0
    raw[position : position + 4] = b"a\x00\x00\x00"
    archive = GGPKFile()
    archive.read(bytes(raw))
    assert archive.file("a").extract().read() == b"second"
    archive.build_directory()
    assert archive["a"].data == b"second"


def test_archive_diff_compares_only_shared_hashes_in_path_order(tmp_path) -> None:
    compared = []

    class CheckedDigest(int):
        def __ne__(self, other):
            compared.append(int(self))
            if self == 2:
                raise ValueError("unreadable hash")
            return super().__ne__(other)

    new = _read({"z": b"", "added": b"", "b": b"", "a": b""})
    old = _read({"a": b"", "gone": b"", "z": b"", "b": b""})
    for digest, path in enumerate(("a", "b", "z", "added"), start=1):
        new[path].record.hash = CheckedDigest(digest)
    report = tmp_path / "diff.txt"
    with pytest.raises(ValueError, match="unreadable hash"):
        new.diff(old, str(report))
    assert compared == [1, 2]
    assert not report.exists()


def test_joint_directory_keeps_case_distinct_parents(tmp_path) -> None:
    for name in ("Data", "data"):
        directory = tmp_path / name
        if directory.exists():
            pytest.skip("Case-insensitive filesystem")
        directory.mkdir()
        (directory / f"{name}.txt").write_text(name)

    root = FileSystem(str(tmp_path)).build_directory()
    for name in ("Data", "data"):
        (file,) = root.children[name].files
        assert file.get_path() == f"{name}/{name}.txt"
        assert file.data == name.encode()
    assert root["Data/Data.txt"].data == b"Data"
    assert root["data/data.txt"].data == b"data"


def test_joint_directory_merges_lowercase_bundle_dirs_into_loose_tree(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "Data").mkdir()
    (tmp_path / "Data" / "local.txt").write_bytes(b"disk")
    fs = FileSystem(str(tmp_path))
    directories = {1: SimpleNamespace(path="data", files=["remote.txt"])}
    monkeypatch.setattr(fs, "index", SimpleNamespace(directories=directories))
    root = fs.build_directory()
    assert root["Data/local.txt"].file_system_type is FILE_SYSTEM_TYPES.DISK
    assert root["Data/remote.txt"].file_system_type is FILE_SYSTEM_TYPES.BUNDLE
    assert "data" not in root.children


def test_joint_directory_preserves_source_precedence(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "Content.ggpk").write_bytes(_archive({"Data": {"a": b"ggpk", "b": b""}}))
    (tmp_path / "loose").write_bytes(b"disk")
    (tmp_path / "Data").mkdir()
    (tmp_path / "Data" / "local").write_bytes(b"local")
    fs = FileSystem(str(tmp_path))
    directories = {
        1: SimpleNamespace(path="Data", files=["b"]),
        2: SimpleNamespace(path="Data/Other", files=["c"]),
    }
    monkeypatch.setattr(fs, "index", SimpleNamespace(directories=directories))
    root = fs.build_directory()
    assert "" not in root.children
    assert root["loose"].file_system_type is FILE_SYSTEM_TYPES.DISK
    assert root["Data/local"].file_system_type is FILE_SYSTEM_TYPES.DISK
    assert root["data/a"].file_system_type is FILE_SYSTEM_TYPES.GGPK
    assert root["Data/b"].file_system_type is FILE_SYSTEM_TYPES.BUNDLE
    assert root["Data/Other"].is_directory
    assert root["Data/Other/c"].get_path() == "Data/Other/c"


@pytest.mark.parametrize("version", [2, 4, 8])
def test_archive_record_headers_round_trip_without_writing_file_data(version) -> None:
    raw = _archive({"Épée": {"☃🌙": b"\x00payload", "empty": b""}}, version)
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
            output.write(extracted.read())
            extracted.seek(0)
            extracted.write(b"changed")
            assert source.getvalue() == raw
            assert record.extract().read() == raw[record.data_start : source.tell()]
    assert output.getvalue() == raw


def test_archive_invalid_header_does_not_write_a_partial_record() -> None:
    archive = _read({"file": b"data"})
    directory = archive["ROOT"].record
    file = archive["file"].record
    output = BytesIO()
    directory.entries_length += 1
    with pytest.raises(ValueError, match="Numbers of entries must match"):
        directory.write(output)
    for record in (directory, file):
        record.hash = 1 << 256
        with pytest.raises(ValueError, match="Hash must be 32 bytes, was 33 bytes"):
            record.write(output)
    assert output.getvalue() == b""


def test_archive_failed_read_is_not_an_empty_file() -> None:
    class FailedRead(BytesIO):
        def read(self, size=-1):
            return None

    with pytest.raises(TypeError, match="bytes-like object"):
        _read({"file": b"data"})["file"].record.extract(FailedRead())


def test_archive_rejected_view_does_not_pin_source_in_traceback() -> None:
    source = bytearray(b"abcdefghij")

    class StridedRead(BytesIO):
        def read(self, size=-1):
            return memoryview(source)[::2]

    with pytest.raises(BufferError) as rejected:
        _read({"file": b"acegi"})["file"].record.extract(StridedRead())

    source.extend(b"k")
    assert rejected.value.__traceback__ is not None


@pytest.mark.parametrize("sparse", [True, False])
def test_archive_bundle_lookup_reads_only_necessary_headers_and_chunks(
    tmp_path, monkeypatch: pytest.MonkeyPatch, sparse
) -> None:
    from PyPoE.game.storage.bundle import fnv1a_64

    chunks = [b"a" * 256, b"b" * 256, b"c" * 6]
    raw = _raw_index([(fnv1a_64(b"data/test++"), 510, 5)])
    archive = _archive(
        {
            "Unused": {"do-not-scan": b"payload"},
            "Bundles2": {"_.index.bin": _bundle([raw]), "test.bundle.bin": _bundle(chunks)},
            "Data": {"test": b"unpacked", "other": b"plain"},
        }
    )
    path = tmp_path / "Content.ggpk"
    path.write_bytes(archive)
    decoded = []

    def decode(chunk, size):
        assert len(chunk) == size
        decoded.append(chunk)
        return chunk

    monkeypatch.setattr("PyPoE.game.storage.bundle.ooz.decompress", decode)

    def no_whole_file(*args):
        raise AssertionError("copied an entire packed file")

    with monkeypatch.context() as context:
        context.setattr(FileRecord, "extract", no_whole_file)
        fs = FileSystem(str(tmp_path), sparse_lookup=sparse)
        assert decoded == [raw]
        for _ in range(2):
            assert fs.get_file("Data/Test") == b"bbccc"
        assert decoded == [raw, *chunks[1:]]
    assert fs.ggpk
    assert fs.ggpk.directory is None
    assert "do-not-scan" not in {getattr(record, "name", "") for record in fs.ggpk.records.values()}
    assert fs.get_file("Data/other") == b"plain"
    assert fs.ggpk.file("Data/test").extract().read() == b"unpacked"


def test_invalid_ggpk_spans_and_cycles_fail_before_extraction(tmp_path) -> None:
    raw = bytearray(_archive({"file": b"payload"}))
    for length in (0, 7, len(raw) + 1):
        raw[28:32] = pack("<I", length)
        with pytest.raises(ParserError, match="length"):
            GGPKFile().read(bytes(raw))
    raw = bytearray(_archive({"loop": {}}))
    raw[28 + 50 + 4 : 28 + 50 + 12] = pack("<q", 28)
    graph = GGPKFile()
    graph.read(bytes(raw), lazy=True)
    with pytest.raises(ParserError, match="Repeated"):
        graph.build_directory()
