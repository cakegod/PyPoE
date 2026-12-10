"""Image operations shared by wiki item icons and map sigils."""

import numpy as np
from PIL import Image, ImageOps


def _srgb_to_linear(img):
    return np.piecewise(
        img,
        [img < 0.04045, img >= 0.04045],
        [lambda v: v / 12.92, lambda v: ((v + 0.055) / 1.055) ** 2.4],
    )


def _linear_to_srgb(img):
    return np.piecewise(
        img,
        [img < 0.0031308, img >= 0.0031308],
        [lambda v: v * 12.92, lambda v: 1.055 * v ** (1.0 / 2.4) - 0.055],
    )


def _colorize_rgba(img, black, white, mid=None, blackpoint=0, whitepoint=255, midpoint=127):
    img_a = img.getchannel("A")
    img_gray = ImageOps.grayscale(img)

    ret = ImageOps.colorize(img_gray, black, white, mid, blackpoint, whitepoint, midpoint)
    ret.putalpha(img_a)
    return ret


def _resize_icon(self, img: Image):
    max_dimension = max(img.size)
    if max_dimension > self._ICON_MAX_DIMENSION:
        scale = self._ICON_MAX_DIMENSION / max_dimension
        return img.resize(
            (int(img.size[0] * scale), int(img.size[1] * scale)), Image.Resampling.LANCZOS
        )
    return img


def _shade_sigil(self, tex, color):
    color = np.reshape(np.array(color + (255,)), (1, 1, 4)) / 255.0
    samples = np.asarray(tex, np.float32) / 255.0
    tex_colour = np.dstack((_srgb_to_linear(samples[:, :, :3]), samples[:, :, 3]))
    final = color * tex_colour
    final[:, :, :3] = _linear_to_srgb(final[:, :, :3])
    return Image.fromarray(np.uint8(final * 255.0), "RGBA")
