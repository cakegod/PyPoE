from hashlib import sha256
from struct import pack
from types import SimpleNamespace

import pytest

from PyPoE.game.formats.common import FILE_SYSTEM_TYPES, ParserError
from PyPoE.game.storage.filesystem import FileSystem
from PyPoE.game.storage.ggpk import GGPKFile


def _archive(tree, version=2):
    """Build a small archive, preserving the on-disk order of directory entries."""
    width = 4 if version == 4 else 2

    def encode(name, value, offset):
        text = (name + "\0").encode("utf-32-le" if width == 4 else "utf-16-le")
        units = len(text) // width
        if isinstance(value, bytes):
            size = 44 + len(text) + len(value)
            return pack("<I4si", size, b"FILE", units) + sha256(value).digest() + text + value

        size = 48 + len(text) + 12 * len(value)
        header = pack("<I4sii32x", size, b"PDIR", units, len(value)) + text
        entries, contents = bytearray(), bytearray()
        for index, (child, data) in enumerate(value.items()):
            start = offset + size + len(contents)
            entries.extend(pack("<Iq", index, start))
            contents.extend(encode(child, data, start))
        return header + entries + contents

    root = encode("", tree, 28)
    return (
        pack("<I4siqq", 28, b"GGPK", version, 28, 28 + len(root))
        + root
        + pack("<I4sq", 16, b"FREE", 0)
    )


def _read(tree, version=2):
    archive = GGPKFile()
    archive.read(_archive(tree, version))
    archive.build_directory()
    return archive


@pytest.mark.parametrize("version", [2, 4])
def test_archive_lookup_and_walk_preserve_case_collisions_and_order(version):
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
    assert item.get_parent() is root
    assert item.get_parent(1) is root["Data"]
    assert item.get_parent(stop_at=root["Data"], make_list=True) == [item]
    assert item.get_parent(make_list=True) == [root["Data"], item]
    with pytest.raises(FileNotFoundError, match="Data/missing not found"):
        root["Data"]["missing"]


def test_directory_ignores_absent_offsets_but_rejects_non_content_records():
    archive = _read({"missing": b"", "good": b"payload"})
    entry = archive["ROOT"].record.entries[0]
    entry.offset = -1
    assert list(archive.build_directory().children) == ["good"]
    entry.offset = archive.records[0].offsets[1]
    with pytest.raises(ParserError, match="Directory entry does not point to a file or directory"):
        archive.build_directory()


def test_archive_diff_reports_only_shared_paths_with_changed_hashes(tmp_path):
    new = _read({"data": {"z": b"1", "same": b"ok", "a": b"2"}, "added": b""})
    old = _read({"data": {"a": b"3", "same": b"ok", "z": b"4", "gone": b""}})
    report = tmp_path / "diff.txt"
    assert new.diff(old, str(report)) == (["added"], ["data/gone"], ["data/a", "data/z"])
    assert report.read_text().endswith("Changed files\n\ndata/a\ndata/z\n")


def test_archive_diff_compares_only_shared_hashes_in_path_order(tmp_path):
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


def test_joint_directory_preserves_source_precedence(tmp_path, monkeypatch):
    (tmp_path / "Content.ggpk").write_bytes(_archive({"Data": {"a": b"ggpk", "b": b""}}))
    (tmp_path / "loose").write_bytes(b"disk")
    fs = FileSystem(str(tmp_path))
    directories = {
        1: SimpleNamespace(path="Data", files=["b"]),
        2: SimpleNamespace(path="Data/Other", files=["c"]),
    }
    monkeypatch.setattr(fs, "index", SimpleNamespace(directories=directories))
    root = fs.build_directory()
    assert root["loose"].file_system_type is FILE_SYSTEM_TYPES.DISK
    assert root["data/a"].file_system_type is FILE_SYSTEM_TYPES.GGPK
    assert root["Data/b"].file_system_type is FILE_SYSTEM_TYPES.BUNDLE
    assert root["Data/Other"].is_directory
    assert root["Data/Other/c"].get_path() == "Data/Other/c"
