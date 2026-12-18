from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from PyPoE.game.source import cdn_filesystem as command
from PyPoE.game.storage.bundle import Index
from PyPoE.wiki.poe2.card_art import CardImage, card_images


class Assets(dict):
    def get_file_record(self, path):
        if path.casefold() not in self:
            raise FileNotFoundError(path)
        return self[path.casefold()]


def test_card_art_prefers_indexed_high_res_icon_and_optional_cover() -> None:
    icon = "Art/2DArt/SkillIcons/MonkLightningStrike.dds"
    high = "Art/2DArt/SkillIcons/4k/MonkLightningStrike.dds"
    cover = (
        "Art/Textures/Interface/2D/2DArt/UIImages/InGame/SmartHover/"
        "GemHoverImage/GemHoverImageFallingThunder.dds"
    )
    index = Assets.fromkeys((icon.casefold(), high.casefold(), cover.casefold()), True)
    metadata = "Metadata/Items/Gems/SkillGemFallingThunder"
    assert card_images(cast("Index", index), metadata, "Falling Thunder", icon) == (
        CardImage(high, "Falling Thunder skill icon.png", "skill_card_icon"),
        CardImage(cover, "Falling Thunder skill cover.png", "skill_card_cover"),
    )
    del index[high.casefold()], index[cover.casefold()]
    assert card_images(cast("Index", index), metadata, "Falling Thunder", icon) == (
        CardImage(icon, "Falling Thunder skill icon.png", "skill_card_icon"),
    )


def test_art_downloads_each_indexed_bundle_once_and_follows_alias(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Bundle:
        file_name = "Streaming/UI.bundle.bin"
        contents = None

        def read(self, source, *, decompress) -> None:
            assert not decompress
            assert source.endswith(self.file_name)
            self.contents = True

    bundle = Bundle()
    records = Assets(
        {
            "alias.dds": SimpleNamespace(bundle=bundle, get_file=lambda: b"*real.dds"),
            "real.dds": SimpleNamespace(bundle=bundle, get_file=lambda: b"DDS example"),
        }
    )
    fetched = []
    monkeypatch.setattr(command, "download", lambda url, _path: fetched.append(url))
    cdn = "https://patch-poe2.poecdn.com/1.0.0.1/Bundles2"
    fs = object.__new__(command.CdnFileSystem)
    fs.fallback = None
    fs.index = cast("Index", records)
    fs.root_path = str(tmp_path)
    fs.ggpk = None
    fs.temp = tmp_path / "temp"
    fs.cdn = None
    monkeypatch.setattr(command.FileSystem, "get_file", lambda _, path: records[path].get_file())
    with pytest.raises(FileNotFoundError, match="--allow-download"):
        fs.dds("alias.dds")
    assert not fetched
    assert not fs.temp.exists()
    fs.cdn = cdn
    assert fs.dds("alias.dds") == b"DDS example"
    assert fetched == [cdn + "/Streaming/UI.bundle.bin"]
