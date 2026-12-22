"""Tests for pypoe.game.storage.filesystem image helpers."""

lazy from pathlib import Path

import brotli
lazy import pytest

from pypoe.game.storage.filesystem import FileSystem
lazy from tests._native import Native

DDS_UNCOMPRESSED = "Art/Textures/Characters/Adventurer/adventurerPalid_colour.dds"
DDS_COMPRESSED = "Art/2DArt/BuffIcons/AssassinsMark.dds"


# These tests will raise errors if something is wrong, like decompression
# errors
DDS_STUB = b"DDS " + (b"\0" * 124)


class TestDDSExtract:
    @staticmethod
    @pytest.mark.shared_native
    def test_uncompressed(native: Native | None, tmp_path: Path) -> None:
        file_system = FileSystem(str(tmp_path))
        assert file_system.extract_dds(DDS_STUB).startswith(b"DDS ")
        if native is not None:
            assert native("image.dds", str(tmp_path), DDS_STUB) == DDS_STUB.hex()

    @staticmethod
    @pytest.mark.shared_native
    def test_compressed(native: Native | None, tmp_path: Path) -> None:
        file_system = FileSystem(str(tmp_path))
        compressed = brotli.compress(DDS_STUB)
        raw = len(DDS_STUB).to_bytes(4, "little") + compressed
        assert file_system.extract_dds(raw).startswith(b"DDS ")
        if native is not None:
            assert native("image.dds", str(tmp_path), raw) == DDS_STUB.hex()

    @staticmethod
    @pytest.mark.shared_native
    def test_reference(native: Native | None, tmp_path: Path) -> None:
        target = tmp_path / "reference.dds"
        assert target.write_bytes(DDS_STUB) is not None
        file_system = FileSystem(str(tmp_path))
        assert file_system.extract_dds(b"*reference.dds") == DDS_STUB
        assert (tmp_path / "alias.dds").write_bytes(b"*reference.dds") is not None
        assert file_system.dds("alias.dds") == DDS_STUB
        if native is not None:
            assert native("image.dds", str(tmp_path), b"*alias.dds") == DDS_STUB.hex()

    @staticmethod
    @pytest.mark.shared_native
    def test_reference_chain_can_change_only_case(
        native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        file_system = FileSystem(str(tmp_path))
        files = {"Icon.dds": b"*icon.dds", "icon.dds": DDS_STUB}
        monkeypatch.setattr(file_system, "get_file", files.__getitem__)
        assert file_system.extract_dds(b"*Icon.dds") == DDS_STUB
        if native is not None:
            assert native("image.dds", str(tmp_path), b"*Icon.dds", files) == DDS_STUB.hex()
