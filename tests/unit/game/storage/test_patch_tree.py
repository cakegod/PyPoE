import json
import struct
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import Mock

from PyPoE.game.storage import patch_server as patchserver


def _string(value):
    return bytes([len(value)]) + value.encode("utf-16le")


def _listing(folder, *entries):
    return (
        b"\x04\x00"
        + _string(folder)
        + struct.pack(">I", len(entries))
        + b"".join(
            bytes([is_folder, 0]) + _string(name) + struct.pack(">I32s", length, digest)
            for is_folder, name, length, digest in entries
        )
    )


def test_patch_listing_round_trip_and_hash_check(monkeypatch, tmp_path):
    nested = tmp_path / "Nested"
    nested.mkdir()
    contents = b"test bytes"
    (nested / "File.txt").write_bytes(contents)
    file_hash = sha256(contents).digest()
    dir_hash = sha256(file_hash).digest()
    root = _listing("", (True, "Nested", 0, dir_hash))
    transport = Mock()
    transport.recv.side_effect = [
        root,
        _listing("Nested", (False, "File.txt", len(contents), file_hash)),
        root,
    ]
    monkeypatch.setattr(patchserver, "socket_fd_open", lambda _: transport)
    listing = patchserver.PatchFileList(SimpleNamespace(sock_fd=1))
    assert listing.directory["nested"].is_directory
    listing.update_filelist(["Nested"])
    node = listing.directory["nested/FILE.txt"]
    assert isinstance(node, patchserver.DirectoryNodeExtended)
    assert node.is_file
    assert node.get_path() == "Nested/File.txt"
    assert isinstance(node.record, patchserver.VirtualFileRecord)
    assert node.record.data_length == len(contents)
    assert all(match for _, _, match in patchserver.node_check_hash(listing.directory, tmp_path))

    listing.update_filelist([""])
    assert listing.directory["Nested/File.txt"] is node
    snapshot = json.loads(json.dumps(listing.directory.get_dict()))
    restored = patchserver.DirectoryNodeExtended()
    restored.load_dict(snapshot)
    assert restored.get_dict() == snapshot
    assert [(entry.get_path(), depth) for entry, depth in restored.gen_walk()] == [
        ("", 0),
        ("Nested", 1),
        ("Nested/File.txt", 2),
    ]
    assert len(list(restored.gen_walk(max_depth=1))) == 2
