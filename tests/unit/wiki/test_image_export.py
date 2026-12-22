from io import BytesIO
from struct import pack
from typing import TYPE_CHECKING

import brotli
import pytest
from PIL import Image

from pypoe.export.context import DataContext
from pypoe.export.options import BuilderOptions
from pypoe.game.formats.identity import Language
from pypoe.wiki.images import GemShadeConstants, crop_icon, decode_dds, shade_gem
from pypoe.wiki.poe1.parser import BaseParser
from tests.conftest import write_bytes
lazy from tests._native import Native

if TYPE_CHECKING:
    from pathlib import Path


def _dds(image: Image.Image, pixel_format: str | None = None) -> bytes:
    with BytesIO() as buffer:
        image.save(buffer, format="DDS", pixel_format=pixel_format)
        return buffer.getvalue()


def _dx10_dds(format_id: int, pixels: bytes) -> bytes:
    header = _dds(Image.new("RGBA", (4, 4)))[:128]
    return (
        header[:8]
        + pack("<I", 0x1007)
        + header[12:80]  # No explicit row pitch.
        + pack("<I4s5I", 4, b"DX10", 0, 0, 0, 0, 0)
        + header[108:]
        + pack("<5I", format_id, 3, 0, 1, 0)
        + pixels
    )


@pytest.mark.parametrize(
    ("pixel_format", "alpha"), [(None, 136), ("DXT1", 255), ("DXT3", 136), ("DXT5", 136)]
)
@pytest.mark.shared_native
def test_dds_preserves_pixels(native: Native | None, pixel_format: str | None, alpha: int) -> None:
    source = Image.new("RGBA", (4, 4), (255, 0, 0, 136))
    result = decode_dds(_dds(source, pixel_format))
    assert result.mode == "RGBA"
    assert result.size == (4, 4)
    assert result.tobytes() == bytes((255, 0, 0, alpha)) * 16
    if native is not None:
        assert native("image.decode", _dds(source, pixel_format)) == [
            result.mode,
            4,
            4,
            result.tobytes().hex(),
        ]


@pytest.mark.shared_native
def test_dx10_dds_bc7(native: Native | None) -> None:
    # Mode 6 BC7 block with identical endpoints (254, 24, 40, 128).
    block = bytes.fromhex("c0ff9fc1a05080400000000000000000")
    image = decode_dds(_dx10_dds(98, block))
    assert image.mode == "RGBA"
    assert image.size == (4, 4)
    assert image.tobytes() == bytes((254, 24, 40, 128)) * 16
    if native is not None:
        assert native("image.decode", _dx10_dds(98, block)) == [
            image.mode,
            4,
            4,
            image.tobytes().hex(),
        ]


@pytest.mark.parametrize(
    ("format_id", "pixel", "output"),
    [
        (49, (60, 120), (60, 120, 0)),
        (87, (9, 6, 3, 42), (3, 6, 9, 42)),
        (88, (9, 6, 3, 0), (3, 6, 9)),
    ],
)
@pytest.mark.shared_native
def test_dx10_dds_legacy_raw_formats(
    native: Native | None, format_id: int, pixel: tuple[int, ...], output: tuple[int, ...]
) -> None:
    image = decode_dds(_dx10_dds(format_id, bytes(pixel) * 16))
    assert image.tobytes() == bytes(output) * 16
    if native is not None:
        assert native("image.decode", _dx10_dds(format_id, bytes(pixel) * 16)) == [
            image.mode,
            4,
            4,
            image.tobytes().hex(),
        ]


@pytest.mark.shared_native
def test_dds_srgb_blocks_and_dxt4_atlas_compatibility(native: Native | None) -> None:
    source = _dds(Image.new("RGBA", (4, 4), (255, 0, 0, 136)), "DXT5")
    expected = bytes((255, 0, 0, 136)) * 16
    assert decode_dds(_dx10_dds(78, source[128:])).tobytes() == expected
    assert decode_dds(source[:84] + b"DXT4" + source[88:]).tobytes() == expected
    if native is not None:
        for raw in (_dx10_dds(78, source[128:]), source[:84] + b"DXT4" + source[88:]):
            assert native("image.decode", raw) == ["RGBA", 4, 4, expected.hex()]


@pytest.mark.shared_native
def test_dds_atlas_crop_uses_origin_and_size(native: Native | None) -> None:
    source = Image.new("RGBA", (4, 4))
    source.putpixel((1, 2), (10, 20, 30, 40))
    atlas = decode_dds(_dds(source))
    icon = crop_icon(atlas, 1, 2, 2, 1)
    assert icon.tobytes() == bytes((10, 20, 30, 40, 0, 0, 0, 0))
    with pytest.raises(ValueError, match="outside"):
        pytest.fail(str(crop_icon(atlas, 3, 1, 2, 2)))
    if native is not None:
        assert native("image.crop", _dds(source), 1, 2, 2, 1) == icon.tobytes().hex()
        assert "outside" in native.reject("image.crop", _dds(source), 3, 1, 2, 2)


@pytest.mark.parametrize("storage", ["raw", "brotli", "reference"])
@pytest.mark.shared_native
def test_image_export_converts_each_storage_type(
    native: Native | None, storage: str, tmp_path: Path
) -> None:
    original = Image.new("RGBA", (4, 4), (20, 40, 60, 80))
    contents = _dds(original)
    if storage != "raw":
        contents = len(contents).to_bytes(4, "little") + brotli.compress(contents)
    if storage == "reference":
        write_bytes(tmp_path / "texture.dds", contents)
        contents = b"*texture.dds"

    context = DataContext(str(tmp_path), Language("English"), game=1)
    parser = BaseParser(tmp_path, context=context)
    parser.write_dds(contents, str(tmp_path / "icon.dds"), BuilderOptions(convert_images=".png"))
    with Image.open(tmp_path / "icon.png") as exported:
        assert exported.tobytes() == original.tobytes()
    if native is not None:
        expected = tmp_path / "converted.png"
        assert native(
            "image.convert", str(tmp_path), contents, str(expected.with_suffix(".dds")), ".png"
        ) == str(expected)
        with Image.open(expected) as converted:
            assert converted.tobytes() == original.tobytes()
        assert not (tmp_path / "texture.png.dir").exists()


@pytest.mark.shared_native
def test_image_export_replaces_only_the_output_suffix(
    native: Native | None, tmp_path: Path
) -> None:
    original = Image.new("RGBA", (4, 4), (20, 40, 60, 80))
    contents = _dds(original)
    folder = tmp_path / "texture.dds.dir"
    folder.mkdir()
    context = DataContext(str(tmp_path), Language("English"), game=1)
    parser = BaseParser(tmp_path, context=context)
    parser.write_dds(contents, str(folder / "icon.dds"), BuilderOptions(convert_images=".png"))
    with Image.open(folder / "icon.png") as exported:
        assert exported.tobytes() == original.tobytes()
    assert not (tmp_path / "texture.png.dir").exists()
    if native is not None:
        expected = folder / "converted.png"
        assert native(
            "image.convert", str(tmp_path), contents, str(expected.with_suffix(".dds")), ".png"
        ) == str(expected)
        with Image.open(expected) as converted:
            assert converted.tobytes() == original.tobytes()
        assert not (tmp_path / "texture.png.dir").exists()


@pytest.mark.parametrize(
    ("shifts", "pixels"),
    [
        (
            (-0.09, -0.05, 0.17, 0.1),
            "72727200fe2912fe46fe1080134efe01fefefefefef90f4010fef81717629bde",
        ),
        (
            (0.62, 0.44, -0.13, 0.77),
            "000000008278d6fed583788078d68101ccd8f3fedb83d540d5db83174c6d49de",
        ),
    ],
)
@pytest.mark.shared_native
def test_gem_shader_matches_previous_output(
    native: Native | None, shifts: tuple[float, float, float, float], pixels: str
) -> None:
    # Reference pixels captured from the former Matplotlib-based shader.
    raw = bytes.fromhex("00000000ff0000ff00ff00800000ff01fffffffeffff004000ffff17105096de")
    image = Image.frombytes("RGBA", (4, 2), raw)
    constants = GemShadeConstants(*shifts)
    result = shade_gem(image, constants)
    assert result.mode == "RGBA"
    assert result.size == image.size
    assert result.tobytes() == bytes.fromhex(pixels)
    assert shade_gem(image.convert("RGB"), constants).tobytes() == result.convert("RGB").tobytes()
    assert image.tobytes() == raw
    if native is not None:
        for mode in ("RGB", "RGBA"):
            source = image.convert(mode)
            assert (
                native("image.gem", source.tobytes(), mode, shifts)
                == result.convert(mode).tobytes().hex()
            )
