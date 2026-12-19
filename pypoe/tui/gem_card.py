"""Illustrate the selected local gem rather than guessing a wiki article by name."""

from __future__ import annotations

import asyncio
import base64
import re
from dataclasses import dataclass
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING, TypeGuard, cast

import msgspec

from pypoe.tui import preview_cache, wiki_card
from pypoe.tui.infobox import gem_properties, text_value
from pypoe.tui.runner import REPORT_LIMIT

if TYPE_CHECKING:
    import numpy as np
    from PIL import Image

_CDN = "https://cdn.poe2db.tw/image/"
_HOVER = "Art/2DArt/UIImages/InGame/SmartHover/"
_FRAME = "https://www.poe2wiki.net/w/images/0/00/Item_UI_header_gem.png"
_SEPARATOR = "https://www.poe2wiki.net/w/images/a/a5/Item_UI_separator_gem.png"
_CSS = Path(__file__).with_suffix(".css").read_text(encoding="utf-8")


_MIN_SAMPLE_CHANNEL = 5
_MIN_COLOR_DISTANCE = 6


def _is_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _field(value: object, *keys: str) -> object:
    current = value
    for key in keys:
        if not _is_dict(current):
            return None
        current = current.get(key)
    return current


def icon_path(fields: dict[str, str], report: bytes) -> str:
    """Follow GrantedEffect -> ActiveSkill. Display names can identify several skills.

    Returns:
        The computed value.
    """
    if not report or len(report) > REPORT_LIMIT:
        return ""
    try:
        decoded = msgspec.json.decode(report, type=object)
        return _icon_from_report(decoded, fields)
    except (KeyError, ValueError, TypeError, RecursionError):
        return ""


def _icon_from_report(decoded: object, fields: dict[str, str]) -> str:
    if _field(decoded, "source", "item", "Id") != fields["metadata_id"]:
        return ""
    effects = _field(decoded, "source", "tables", "GrantedEffects.dat64")
    active_rows = _field(decoded, "source", "tables", "ActiveSkills.dat64")
    if not _is_list(effects) or not _is_list(active_rows):
        return ""
    for effect in effects:
        if _field(effect, "ref", "Id") != fields["skill_id"]:
            continue
        active = _field(effect, "resolved", "ActiveSkill")
        for row in active_rows:
            if _field(row, "ref") == active:
                icon = _field(row, "fields", "Icon_DDSFile")
                return icon if isinstance(icon, str) else ""
    return ""


def art_paths(fields: dict[str, str], icon: str) -> tuple[list[str], list[str]]:
    icons: list[str] = []
    if re.fullmatch(r"Art/2DArt/SkillIcons/(?:[A-Za-z0-9_ -]+/)*[A-Za-z0-9_ -]+\.dds", icon):
        parent, name = icon[:-4].rsplit("/", 1)
        icons = [f"{parent}/4k/{name}.webp".lower(), f"{parent}/{name}.webp"]
    stem = fields["metadata_id"].rsplit("/", 1)[-1].removeprefix("Unique").removeprefix("SkillGem")
    covers: list[str] = [
        f"{_HOVER}GemHoverImage/GemHoverImage{key}.webp"
        for key in dict.fromkeys((stem, fields.get("skill_id", "").removesuffix("Player")))
        if re.fullmatch(r"[a-zA-Z0-9_]+", key)
    ]
    return icons, covers


@lru_cache(maxsize=96)
def _data(url: str, mime: str) -> str:
    raw = preview_cache.get(url)
    if raw is None:
        raw = wiki_card.get_bytes(url)
        preview_cache.put(url, raw)
    if mime == "image/webp" and raw[8:12] != b"WEBP":
        raise ValueError("Not WebP")
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


def _image(paths: list[str]) -> str:
    for path in paths:
        try:
            return _data(_CDN + path, "image/webp")
        except (OSError, ValueError):
            continue
    return ""


def _decoration(url: str) -> str:
    try:
        return _data(url, "image/png")
    except (OSError, ValueError):
        return ""


def _font(style: str) -> str:
    url = f"https://www.poe2wiki.net/w/media/Fontin-{style}.ttf"
    data = _data(url, "font/ttf")
    return f'@font-face{{font-family:Fontin{style};src:url({data}) format("truetype")}}'


def _stats(value: str, css: str = "") -> str:
    rows: list[str] = []
    for line in re.split(r"<br\s*/?>|\n", value, flags=re.IGNORECASE):
        if not line.strip():
            continue
        label, sep, amount = line.partition(": ")
        if sep:
            label = text_value(label)
        if sep and label in {
            "Attack Damage",
            "Attack Speed",
            "Attack Time",
            "Critical Strike Chance",
            "Critical Hit Chance",
            "Cost",
            "Cost Multiplier",
            "Cooldown Time",
            "Cast Time",
            "Use Time",
            "Level",
            "Projectile Speed",
        }:
            rows.append(
                f'<div class="attack">{label}: <span class="value">{escape(text_value(amount))}</span></div>'
            )
            continue
        text = re.sub(
            r"(\([\d.]+-[\d.]+\)|\d+(?:\.\d+)?)",
            r'<span class="value">\1</span>',
            _description(line),
        )
        rows.append(f'<div class="{css}">{text}</div>')
    return "".join(rows)


def _description(value: str) -> str:
    return "".join(
        f"<u>{escape(text_value(s))}</u>" if s.startswith("[[") else escape(s, quote=False)
        for s in re.split(r"(\[\[.*?\]\])", value)
    )


_DOCUMENT_OPTIONS = frozenset(("icon", "cover", "frame", "fonts", "separator"))


@dataclass(frozen=True, slots=True)
class _CardAssets:
    icon: str
    cover: str
    frame: str
    fonts: str
    separator: str = ""


def _card_assets(options: dict[str, object]) -> _CardAssets:
    unknown = set(options) - _DOCUMENT_OPTIONS
    if unknown:
        key = next(iter(unknown))
        raise TypeError(f"document() got an unexpected keyword argument {key!r}")
    missing = {"icon", "cover", "frame", "fonts"} - set(options)
    if missing:
        key = next(iter(missing))
        raise TypeError(f"document() missing required keyword-only argument {key!r}")
    return _CardAssets(
        icon=cast("str", options["icon"]),
        cover=cast("str", options["cover"]),
        frame=cast("str", options["frame"]),
        fonts=cast("str", options["fonts"]),
        separator=cast("str", options.get("separator", "")),
    )


def _card_chrome(assets: _CardAssets) -> list[str]:
    parts = [
        '<!doctype html><meta charset="utf-8">',
        f"<style>{assets.fonts}{_CSS}</style>",
        '<main id="gem-card">',
    ]
    if assets.cover:
        parts.append(f'<img class="cover" src="{assets.cover}">')
    if assets.frame:
        parts.append(f'<img class="frame" src="{assets.frame}">')
    parts.append("<header>")
    if assets.icon:
        parts.append(f'<img class="icon" src="{assets.icon}">')
    return parts


def _property_parts(
    fields: dict[str, str], divider: str, *, has_properties: bool
) -> tuple[list[str], bool]:
    parts: list[str] = []
    for raw_label, raw_value in gem_properties(fields):
        css = "requires" if raw_label.startswith("Requires") else ""
        if css and has_properties:
            parts.append(divider)
        has_properties = True
        label = "Critical Hit Chance" if raw_label == "Critical Strike Chance" else raw_label
        value = raw_value[:-2] + " sec" if raw_value.endswith(" s") else raw_value
        parts.append(
            f'<div class="{css}">{escape(label)}: <span class="value">{escape(value)}</span></div>'
        )
    return parts, has_properties


def _section_parts(fields: dict[str, str], divider: str) -> list[str]:
    sections = [
        k.removesuffix("_text") for k in fields if re.fullmatch(r"skill_section\d+_text", k)
    ]
    sections.sort(key=lambda k: fields.get(k + "_kind") == "support")
    parts: list[str] = []
    for index, key in enumerate(sections or ["stat"]):
        parts.append("<section>")
        if name := fields.get(key + "_name"):
            parts.append(f'<div class="tab"><span>{escape(text_value(name))}</span></div>')
        parts.append('<div class="stats">' + _stats(fields.get(key + "_text", "")) + "</div>")
        if index == 0 and (quality := fields.get("quality_type1_stat_text")):
            parts.extend(
                (
                    divider,
                    '<div class="quality-title">Additional Effects From Quality:</div>',
                    _stats(quality, "bonus"),
                )
            )
        parts.append("</section>")
    return parts


def document(fields: dict[str, str], **options: object) -> str:
    """Only embed escaped game text and locally encoded image and font bytes.

    Returns:
        The computed value.
    """
    assets = _card_assets(options)
    tags = [text_value(tag.strip()) for tag in fields.get("gem_tags", "").split(",") if tag.strip()]
    divider = (
        f'<div class="divider"><img src="{assets.separator}" alt=""></div>'
        if assets.separator
        else ""
    )
    parts = _card_chrome(assets)
    parts.extend((f"{escape(fields['name'])}</header>", '<div class="properties">'))
    if tags:
        links = ", ".join(f"<u>{escape(tag)}</u>" for tag in tags)
        parts.append(f'<div class="tags">{links}</div>')
    properties, has_properties = _property_parts(fields, divider, has_properties=bool(tags))
    parts.extend(properties)
    parts.append("</div>")
    if has_properties:
        parts.append(divider)
    if description := fields.get("gem_description"):
        parts.append(f'<div class="description">{_description(description)}</div>')
    parts.extend(_section_parts(fields, divider))
    if help_text := fields.get("help_text"):
        parts.extend((divider, f"<footer>{escape(text_value(help_text))}</footer>"))
    return "".join(parts) + "</main>"


async def capture(fields: dict[str, str], icon_id: str, renderer: wiki_card.GemRenderer) -> bytes:
    icons, covers = art_paths(fields, icon_id)
    icon, cover, frame, separator, caps, italic = await asyncio.gather(
        asyncio.to_thread(_image, icons),
        asyncio.to_thread(_image, covers),
        asyncio.to_thread(_decoration, _FRAME),
        asyncio.to_thread(_decoration, _SEPARATOR),
        asyncio.to_thread(_font, "SmallCaps"),
        asyncio.to_thread(_font, "Italic"),
    )
    html = document(
        fields, icon=icon, cover=cover, frame=frame, fonts=caps + italic, separator=separator
    )
    return await renderer.render(html)


def _text_palette() -> list[int]:
    # Reserve the actual CSS colors and their antialiased edges against black.
    # Otherwise the artwork can crowd out even the title's entire hue.
    inks: dict[str, None] = dict.fromkeys(re.findall(r"\bcolor:\s*#([0-9a-f]{6});", _CSS))
    colors = [0, 0, 0]
    for ink in inks:
        for step in (8, 7, 6, 5, 4, 3, 2, 1):
            colors.extend(round(channel * step / 8) for channel in bytes.fromhex(ink))
    return colors


def _region_colors(
    pixels: np.ndarray,
    box: tuple[int, int, int, int] | None,
    count: int,
    scale: float,
    inks: np.ndarray,
) -> list[int]:
    import numpy as np
    from PIL import Image

    region = pixels
    if box is not None:
        x, y, right, bottom = (round(n * scale) for n in box)
        region = pixels[y:bottom, x:right]
    samples = region[::2, ::2].reshape(-1, 3)
    samples = samples[samples.max(axis=1) > _MIN_SAMPLE_CHANNEL]
    if not len(samples):
        return []
    swatch = Image.fromarray(samples.reshape(1, -1, 3)).quantize(count)
    # Pillow looks up the nearest palette entry in reduced-precision RGB
    # buckets. Do not let a nearly identical art color win that lookup.
    art = np.array((swatch.getpalette() or [])[: count * 3], dtype=np.int16).reshape(-1, 3)
    distances = np.abs(art[:, None, :] - inks).max(axis=2)
    return art[distances.min(axis=1) > _MIN_COLOR_DISTANCE].flatten().tolist()


def sixel_image(png: bytes, width: int, cell_height: int) -> Image.Image:
    """Downsample once, then budget Sixel's 256 colors across the card's regions.

    Returns:
        The computed value.
    """
    import io

    import numpy as np
    from PIL import Image

    with Image.open(io.BytesIO(png)) as source:
        height = max(1, round(source.height * width / source.width / cell_height)) * cell_height
        image = source.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
    # Textual-image preserves an indexed palette. Its default fast octree
    # collapses much of the near-black cover and frame into a single color.
    scale = width / 660
    pixels = np.asarray(image)
    colors = _text_palette()
    inks = np.array(colors[3:], dtype=np.int16).reshape(-1, 3)
    regions = (
        ((19, 5, 63, 49), 46),
        ((320, 0, 660, 220), 60),
        ((0, 0, 330, 54), 20),
    )
    remaining = 256 - len(colors) // 3 - sum(count for _, count in regions)
    for box, count in ((None, remaining), *regions):
        colors.extend(_region_colors(pixels, box, count, scale, inks))
    palette = Image.new("P", (1, 1))
    palette.putpalette(colors)
    return image.quantize(palette=palette, dither=Image.Dither.NONE)
