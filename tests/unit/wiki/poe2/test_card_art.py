from collections import UserDict
from typing import TYPE_CHECKING, cast, final
lazy from pathlib import Path

import pytest

from pypoe.game.source import cdn_filesystem as command
from pypoe.game.storage.filesystem import FileSystem
from pypoe.wiki.poe2.card_art import CardImage, card_images
lazy from tests._native import Native

from ._checks import expect_result

if TYPE_CHECKING:
    from pypoe.game.storage.bundle import Index


class Assets(UserDict[str, object]):
    def get_file_record(self, path: str) -> object:
        key = path.casefold()
        if key not in self:
            raise FileNotFoundError(path)
        return self[key]


@final
class _Entry:
    bundle: object
    _data: bytes

    def __init__(self, bundle: object, data: bytes) -> None:
        self.bundle = bundle
        self._data = data

    def get_file(self) -> bytes:
        return self._data


@pytest.mark.shared_native
def test_card_art_prefers_indexed_high_res_icon_and_optional_cover(native: Native | None) -> None:
    icon = "Art/2DArt/SkillIcons/MonkLightningStrike.dds"
    high = "Art/2DArt/SkillIcons/4k/MonkLightningStrike.dds"
    cover = (
        "Art/Textures/Interface/2D/2DArt/UIImages/InGame/SmartHover/"
        "GemHoverImage/GemHoverImageFallingThunder.dds"
    )
    index = Assets.fromkeys((icon.casefold(), high.casefold(), cover.casefold()), True)
    metadata = "Metadata/Items/Gems/SkillGemFallingThunder"
    assert card_images(cast("Index", cast("object", index)), metadata, "Falling Thunder", icon) == (
        CardImage(high, "Falling Thunder skill icon.png", "skill_card_icon"),
        CardImage(cover, "Falling Thunder skill cover.png", "skill_card_cover"),
    )
    del index[high.casefold()], index[cover.casefold()]
    assert card_images(cast("Index", cast("object", index)), metadata, "Falling Thunder", icon) == (
        CardImage(icon, "Falling Thunder skill icon.png", "skill_card_icon"),
    )
    if native is not None:
        for paths in ([icon, high, cover], [icon]):
            available = Assets.fromkeys((path.casefold() for path in paths), True)
            result = card_images(
                cast("Index", cast("object", available)), metadata, "Falling Thunder", icon
            )
            assert native("art.cards", paths, metadata, "Falling Thunder", icon) == [
                [entry.asset, entry.filename, entry.field] for entry in result
            ]


@pytest.mark.shared_native
def test_art_downloads_each_indexed_bundle_once_and_follows_alias(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Bundle:
        file_name: str = "Streaming/UI.bundle.bin"
        contents: bool | None = None

        def read(self, source: str, *, decompress: bool) -> None:
            assert not decompress
            assert source.endswith(self.file_name)
            self.contents = True

    bundle = Bundle()
    records = Assets(
        {
            "alias.dds": _Entry(bundle, b"*real.dds"),
            "real.dds": _Entry(bundle, b"DDS example"),
        }
    )
    fetched: list[str] = []

    def download(url: str, _path: str) -> None:
        fetched.append(url)

    monkeypatch.setattr(command, "download", download)
    cdn = "https://patch-poe2.poecdn.com/1.0.0.1/Bundles2"
    fs = object.__new__(command.CdnFileSystem)
    fs.fallback = None
    fs.index = cast("Index", cast("object", records))
    fs.root_path = str(tmp_path)
    fs.ggpk = None
    fs.temp = tmp_path / "temp"
    fs.cdn = None

    def get_file(_: object, path: str) -> bytes:
        entry = records[path]
        assert isinstance(entry, _Entry)
        return entry.get_file()

    monkeypatch.setattr(FileSystem, "get_file", get_file)
    with pytest.raises(FileNotFoundError, match="--allow-download"):
        expect_result(fs.dds("alias.dds"))
    assert not fetched
    assert not fs.temp.exists()
    fs.cdn = cdn
    assert fs.dds("alias.dds") == b"DDS example"
    assert fetched == [cdn + "/Streaming/UI.bundle.bin"]
    if native is not None:
        files = {
            "alias.dds": [bundle.file_name, b"*real.dds"],
            "real.dds": [bundle.file_name, b"DDS example"],
        }
        assert "--allow-download" in native.reject("art.alias", None, "alias.dds", files)
        assert native("art.alias", cdn, "alias.dds", files) == [b"DDS example".hex(), fetched]
