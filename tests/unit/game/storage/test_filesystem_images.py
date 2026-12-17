"""Tests for PyPoE.game.storage.filesystem image helpers."""

import brotli

from PyPoE.game.storage.filesystem import FileSystem

DDS_UNCOMPRESSED = "Art/Textures/Characters/Adventurer/adventurerPalid_colour.dds"
DDS_COMPRESSED = "Art/2DArt/BuffIcons/AssassinsMark.dds"


# These tests will raise errors if something is wrong, like decompression
# errors
DDS_STUB = b"DDS " + (b"\0" * 124)


class TestDDSExtract:
    def test_uncompressed(self, tmp_path):
        file_system = FileSystem(str(tmp_path))
        assert file_system.extract_dds(DDS_STUB).startswith(b"DDS ")

    def test_compressed(self, tmp_path):
        file_system = FileSystem(str(tmp_path))
        compressed = brotli.compress(DDS_STUB)
        raw = len(DDS_STUB).to_bytes(4, "little") + compressed
        assert file_system.extract_dds(raw).startswith(b"DDS ")

    def test_reference(self, tmp_path):
        target = tmp_path / "reference.dds"
        target.write_bytes(DDS_STUB)
        file_system = FileSystem(str(tmp_path))
        assert file_system.extract_dds(b"*reference.dds") == DDS_STUB
        (tmp_path / "alias.dds").write_bytes(b"*reference.dds")
        assert file_system.dds("alias.dds") == DDS_STUB

    def test_reference_chain_can_change_only_case(self, tmp_path, monkeypatch):
        file_system = FileSystem(str(tmp_path))
        files = {"Icon.dds": b"*icon.dds", "icon.dds": DDS_STUB}
        monkeypatch.setattr(file_system, "get_file", files.__getitem__)
        assert file_system.extract_dds(b"*Icon.dds") == DDS_STUB
