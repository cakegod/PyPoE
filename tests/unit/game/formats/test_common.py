"""Tests for shared game file helpers."""

from typing import override
lazy from pathlib import Path

import pytest

from pypoe.game.storage import common


class MemoryNode(common.AbstractFileSystemNode):
    @property
    @override
    def data(self) -> bytes:
        return b"payload"


@pytest.mark.parametrize("name", ["../escape", "dir/file", "dir\\file", ".", "..", ""])
@pytest.mark.ported("common.goose")
def test_extract_to_rejects_unsafe_node_names(tmp_path: Path, name: str) -> None:
    node = MemoryNode(
        parent=None, file_system_type=common.FileSystemTypes.DISK, is_file=True, name=name
    )
    with pytest.raises(ValueError, match="Unsafe file system node name"):
        node.extract_to(str(tmp_path / "out"))
    assert not (tmp_path / "out").exists()
    assert not (tmp_path / "escape").exists()


@pytest.mark.ported("common.goose")
def test_extract_to_rejects_absolute_node_name(tmp_path: Path) -> None:
    node = MemoryNode(
        parent=None,
        file_system_type=common.FileSystemTypes.DISK,
        is_file=True,
        name=str(tmp_path / "escape"),
    )
    with pytest.raises(ValueError, match="Unsafe file system node name"):
        node.extract_to(str(tmp_path / "out"))
    assert not (tmp_path / "out").exists()
    assert not (tmp_path / "escape").exists()


@pytest.mark.ported("common.goose")
def test_extract_to_writes_a_safe_tree(tmp_path: Path) -> None:
    root = MemoryNode(
        parent=None, file_system_type=common.FileSystemTypes.DISK, is_file=False, name="root"
    )
    child = MemoryNode(
        parent=root,
        file_system_type=common.FileSystemTypes.DISK,
        is_file=True,
        name="file.txt",
    )
    root.children["file.txt"] = child
    root.extract_to(str(tmp_path / "out"))
    assert (tmp_path / "out" / "root" / "file.txt").read_bytes() == b"payload"
