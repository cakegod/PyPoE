"""Tests for pypoe.game.storage.filesystem image helpers."""

lazy from pathlib import Path

import brotli
import pytest

from pypoe.game.storage.filesystem import FileSystem

DDS_UNCOMPRESSED = "Art/Textures/Characters/Adventurer/adventurerPalid_colour.dds"
DDS_COMPRESSED = "Art/2DArt/BuffIcons/AssassinsMark.dds"


# These tests will raise errors if something is wrong, like decompression
# errors
DDS_STUB = b"DDS " + (b"\0" * 124)


@pytest.mark.ported("textures.goose")
class TestDDSExtract:
    @staticmethod
    def test_uncompressed(tmp_path: Path) -> None:
        file_system = FileSystem(str(tmp_path))
        assert file_system.extract_dds(DDS_STUB).startswith(b"DDS ")

    @staticmethod
    def test_compressed(tmp_path: Path) -> None:
        file_system = FileSystem(str(tmp_path))
        compressed = brotli.compress(DDS_STUB)
        raw = len(DDS_STUB).to_bytes(4, "little") + compressed
        assert file_system.extract_dds(raw).startswith(b"DDS ")

    @staticmethod
    def test_reference(tmp_path: Path) -> None:
        target = tmp_path / "reference.dds"
        assert target.write_bytes(DDS_STUB) is not None
        file_system = FileSystem(str(tmp_path))
        assert file_system.extract_dds(b"*reference.dds") == DDS_STUB
        assert (tmp_path / "alias.dds").write_bytes(b"*reference.dds") is not None
        assert file_system.dds("alias.dds") == DDS_STUB

    @staticmethod
    def test_reference_chain_can_change_only_case(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        file_system = FileSystem(str(tmp_path))
        files = {"Icon.dds": b"*icon.dds", "icon.dds": DDS_STUB}
        monkeypatch.setattr(file_system, "get_file", files.__getitem__)
        assert file_system.extract_dds(b"*Icon.dds") == DDS_STUB
