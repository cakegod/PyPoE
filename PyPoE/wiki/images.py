"""Image operations shared by wiki item icons and map sigils."""

import posixpath
import re
from dataclasses import dataclass
from io import BytesIO
from struct import pack, unpack_from
from typing import cast

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from PyPoE.game.formats.dat import DatRecord, RelationalReader

MAX_FILENAME_BYTES = 240
DDS_HEADER_SIZE = 128
DDS_DX10_HEADER_SIZE = 148


def file_name(name: object) -> str:
    """Normalize common MediaWiki aliases before grouping potential collisions.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    if not isinstance(name, str) or re.search(r'[<>:"/\\|?*#\[\]{}\x00-\x1f]', name):
        msg = f"Invalid asset filename: {name!r}"
        raise ValueError(msg)
    name = " ".join(name.replace("_", " ").split())
    if not name or name.startswith(".") or len(name.encode()) > MAX_FILENAME_BYTES:
        msg = f"Invalid asset filename: {name!r}"
        raise ValueError(msg)
    return name[0].upper() + name[1:]


@dataclass(frozen=True)
class Artwork:
    name: str
    path: str
    role: str
    identity: str = ""

    @property
    def source(self) -> tuple[str, ...]:
        """Only composed artwork needs a game identity as well as a texture."""
        return (self.path, self.role, self.identity) if self.identity else (self.path, self.role)

    def __post_init__(self) -> None:
        if not file_name(self.name).endswith(".png"):
            msg = "Client textures require a .png filename"
            raise ValueError(msg)
        if not re.fullmatch(r"(?i)art/[^\\:\x00-\x1f]+\.dds", self.path) or set(
            self.path.split("/")
        ) & {"", ".", ".."}:
            msg = f"Expected an indexed Art/...dds path, got {self.path!r}"
            raise ValueError(msg)


def by_id(rr: RelationalReader, table: str, identity: str) -> DatRecord:
    if not identity:
        msg = f"Missing {table} ID"
        raise ValueError(msg)
    rows = rr[table + ".dat64"]
    rows.ensure_index("Id")
    matches = rows.index["Id"].get(identity, ())
    if len(matches) != 1:
        msg = f"No unique {table} row for {identity!r}"
        raise ValueError(msg)
    return next(iter(matches))


RgbColor = tuple[int, int, int]


@dataclass(frozen=True, slots=True)
class GemShadeConstants:
    """Gem colour factors recorded in the client shader."""

    hue_factor: float
    sat_factor: float
    val_factor: float
    lum_factor: float


def gemshade_constants_from_hex(text: str) -> GemShadeConstants:
    return GemShadeConstants(*unpack_from("<ffff", bytes.fromhex(text)))


SHADE_LUT: dict[tuple[str, int], GemShadeConstants] = {
    ("str", 1): gemshade_constants_from_hex("60 E5 50 BD 6F 12 83 BD 4E 62 90 3E 08 AC 1C 3F"),
    ("str", 2): gemshade_constants_from_hex("60 E5 50 BE B6 F3 7D 3E 33 33 B3 BE BA 49 4C 3F"),
    ("dex", 1): gemshade_constants_from_hex("9A 99 19 BE F4 FD 54 BD D1 22 5B 3E F0 A7 46 3F"),
    ("dex", 2): gemshade_constants_from_hex("B8 1E 85 3E 0A D7 A3 3D 19 04 16 BF 23 DB 39 3F"),
    ("int", 1): gemshade_constants_from_hex("AE 47 E1 BD AE 47 61 BE 0A D7 23 BD 00 00 80 3F"),
    ("int", 2): gemshade_constants_from_hex("8F C2 75 3D 0A D7 23 3D 0A D7 A3 BD 00 00 80 3F"),
}


def passive_icon(path: str) -> str:
    directory, filename = posixpath.split(path)
    icon = filename.removesuffix(".dds")
    if path.startswith("Art/2DArt/SkillIcons/passives/"):
        folder = posixpath.basename(directory)
        if folder != "passives":
            icon += f" ({folder})"
    return icon


def flask_icon(image: Image.Image, width: int, height: int) -> Image.Image:
    background = image.crop((0, 0, width, height))
    front = image.crop((width, 0, 2 * width, height))
    middle = image.crop((2 * width, 0, 3 * width, height))
    return Image.alpha_composite(front, Image.alpha_composite(middle, background))


# DXGI format IDs for game textures not recognized by Pillow's DDS loader.
_DXGI_SRGB_BLOCKS = {72: 71, 75: 74, 78: 77}  # BC1, BC2, BC3: same encoded bytes
_DXGI_RAW_MODES = {
    49: ("LA", "LA", 2),  # R8G8_UNORM, remapped to red and green below
    87: ("RGBA", "BGRA", 4),  # B8G8R8A8_UNORM
    88: ("RGB", "BGRX", 4),  # B8G8R8X8_UNORM
}


def decode_dds(data: bytes) -> Image.Image:
    """Decode the top level of a DDS texture, including legacy game variants.

    Returns:
        The computed value.

    Raises:
        OSError: Raised for invalid or unsupported input."""
    if data.startswith(b"DDS ") and len(data) >= DDS_HEADER_SIZE:
        fourcc = data[84:88]
        if fourcc == b"DXT4":
            # Incursion atlases use DXT4; keep the original DXT5 interpretation.
            data = data[:84] + b"DXT5" + data[88:]
        elif fourcc == b"DX10" and len(data) >= DDS_DX10_HEADER_SIZE:
            (dxgi_format,) = unpack_from("<I", data, DDS_HEADER_SIZE)
            if dxgi_format in _DXGI_SRGB_BLOCKS:
                data = data[:128] + pack("<I", _DXGI_SRGB_BLOCKS[dxgi_format]) + data[132:]
            elif dxgi_format in _DXGI_RAW_MODES:
                mode, raw_mode, bytes_per_pixel = _DXGI_RAW_MODES[dxgi_format]
                flags, height, width, pitch = unpack_from("<4I", data, 8)
                stride = max(width * bytes_per_pixel, pitch if flags & 8 else 0)
                if not width or not height or stride * height > len(data) - DDS_DX10_HEADER_SIZE:
                    msg = "Incomplete DDS pixel data"
                    raise OSError(msg)
                image = Image.frombytes(
                    mode, (width, height), data[DDS_DX10_HEADER_SIZE:], "raw", raw_mode, stride
                )
                if mode == "LA":
                    red, green = image.split()
                    return Image.merge("RGB", (red, green, Image.new("L", image.size)))
                return image
    with Image.open(BytesIO(data), formats=["DDS"]) as image:
        pixels = image.load()
        if pixels is None:
            msg = "Incomplete DDS pixel data"
            raise OSError(msg)
        return image


def crop_icon(image: Image.Image, x: int, y: int, width: int, height: int) -> Image.Image:
    """Crop an atlas icon using the IDL's origin and size.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    if not (0 <= x < x + width <= image.width and 0 <= y < y + height <= image.height):
        msg = f"Icon crop {(x, y, width, height)} is outside a {image.size} atlas"
        raise ValueError(msg)
    return image.crop((x, y, x + width, y + height))


SRGB_LINEAR_THRESHOLD = 0.04045
SRGB_GAMMA_THRESHOLD = 0.0031308


def _srgb_to_linear(img: NDArray[np.float32]) -> NDArray[np.float32]:
    # Evaluate the power in double precision before rounding to the image dtype.
    # A float32 power can turn a round trip through the gem shader from 64 to 63.
    linear: NDArray[np.float32] = np.float_power((img + 0.055) / 1.055, 2.4).astype(img.dtype)
    result = np.array(linear, copy=True)
    low = img < SRGB_LINEAR_THRESHOLD
    result[low] = img[low] / 12.92
    return result


def _linear_to_srgb(img: NDArray[np.float32]) -> NDArray[np.float64]:
    result = np.array(img, dtype=np.float64, copy=True)
    high = img >= SRGB_GAMMA_THRESHOLD
    result[high] = 1.055 * np.float_power(img[high], 1.0 / 2.4) - 0.055
    result[~high] = img[~high] * 12.92
    return result


def resize_icon(img: Image.Image, limit: int) -> Image.Image:
    max_dimension = max(img.size)
    if max_dimension > limit:
        scale = limit / max_dimension
        return img.resize(
            (int(img.size[0] * scale), int(img.size[1] * scale)), Image.Resampling.LANCZOS
        )
    return img


def shade_sigil(_self: object, tex: Image.Image, color: RgbColor) -> Image.Image:
    color_array = np.array((*color, 255), dtype=np.float32).reshape((1, 1, 4)) / 255.0
    samples = np.asarray(tex, np.float32) / 255.0
    tex_colour = np.empty((*samples.shape[:2], 4), dtype=np.float32)
    tex_colour[..., :3] = _srgb_to_linear(samples[..., :3])
    tex_colour[..., 3] = samples[..., 3]
    final = color_array * tex_colour
    final[..., :3] = _linear_to_srgb(final[..., :3])
    return Image.fromarray(np.uint8(final * 255.0))


_shade_sigil = shade_sigil


def _rgb_to_hsv(
    rgb: NDArray[np.float32],
) -> tuple[NDArray[np.float32], NDArray[np.float32], NDArray[np.float32]]:
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    value = rgb.max(axis=-1)
    chroma = value - rgb.min(axis=-1)
    # Avoid division by zero for black and grayscale pixels.
    spread = np.array(chroma, copy=True)
    spread[chroma == 0] = 1.0
    hue = (green - blue) / spread
    blue_mask = cast("NDArray[np.bool_]", blue == value)
    green_mask = cast("NDArray[np.bool_]", (green == value) & ~blue_mask)
    hue[green_mask] = 2.0 + (blue[green_mask] - red[green_mask]) / spread[green_mask]
    hue[blue_mask] = 4.0 + (red[blue_mask] - green[blue_mask]) / spread[blue_mask]
    hue = ((hue / 6.0) % 1.0).astype(np.float32)
    hue[chroma == 0] = 0.0
    saturation = np.zeros_like(value)
    nonzero = value > 0
    saturation[nonzero] = chroma[nonzero] / value[nonzero]
    return hue, saturation, value


def _hsv_to_rgb(
    hue: NDArray[np.float32], saturation: NDArray[np.float32], value: NDArray[np.float32]
) -> NDArray[np.float32]:
    sextant = hue * 6.0
    whole = sextant.astype(int)
    frac = sextant - whole
    sector = whole % 6
    low: NDArray[np.float32] = (value * (1.0 - saturation)).astype(np.float32)
    falling: NDArray[np.float32] = (value * (1.0 - saturation * frac)).astype(np.float32)
    rising: NDArray[np.float32] = (value * (1.0 - saturation * (1.0 - frac))).astype(np.float32)
    red = np.array(value, copy=True)
    green = np.array(value, copy=True)
    blue = np.array(value, copy=True)
    sectors: tuple[tuple[NDArray[np.float32], NDArray[np.float32], NDArray[np.float32]], ...] = (
        (value, rising, low),
        (falling, value, low),
        (low, value, rising),
        (low, falling, value),
        (rising, low, value),
        (value, low, falling),
    )
    for index, target in enumerate(sectors):
        mask = cast("NDArray[np.bool_]", sector == index)
        red[mask], green[mask], blue[mask] = target[0][mask], target[1][mask], target[2][mask]
    result = np.empty((*value.shape, 3), dtype=value.dtype)
    result[..., 0], result[..., 1], result[..., 2] = red, green, blue
    return result


def shade_gem(base: Image.Image, constants: GemShadeConstants) -> Image.Image:
    """Apply the game's gem color shifts without quantizing intermediate HSV values.

    Returns:
        The computed value."""
    rgba = _srgb_to_linear(np.asarray(base, dtype=np.float32) / 255.0)
    rgb = rgba[..., :3]
    lum = rgb[..., 0] * 0.2999 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114
    mix = (lum[..., None] ** 0.02) * (1.0 - constants.lum_factor)

    hue, saturation, value = _rgb_to_hsv(rgb)
    hue = np.maximum(np.modf(hue + constants.hue_factor)[0], 0.024)
    saturation = np.minimum(np.maximum(saturation + constants.sat_factor, 0.0), 1.0)
    value = np.minimum(np.maximum(value + constants.val_factor, 0.0), 1.0)
    shifted = _hsv_to_rgb(hue, saturation, value)
    rgba[..., :3] = shifted * (1.0 - mix) + rgb * mix
    return Image.fromarray(np.uint8(_linear_to_srgb(rgba) * 255.0))


_shade_gem = shade_gem
