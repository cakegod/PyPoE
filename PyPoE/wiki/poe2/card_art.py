"""Resolve skill-card textures by game identity, not localized web URLs."""

import posixpath
import re
from dataclasses import dataclass

from PyPoE.game.storage.bundle import Index

_COVER_ROOT = "Art/Textures/Interface/2D/2DArt/UIImages/InGame/SmartHover/GemHoverImage"


@dataclass(frozen=True, slots=True)
class CardImage:
    asset: str
    filename: str
    field: str


def asset_stem(name: str) -> str:
    safe = re.sub(r'[<>:"/\\|?*#\[\]{}\x00-\x1f]+', "_", name).strip(" .")
    if not safe:
        raise ValueError(f"Gem has no usable filename: {name!r}")
    return safe


def card_images(
    index: Index,
    metadata_id: str,
    display_name: str,
    icon: str | None,
    *,
    cover_ids: tuple[str, ...] = (),
) -> tuple[CardImage, ...]:
    """Use indexed client paths, never a URL derived from the localized name."""
    images = []
    name = asset_stem(display_name)
    stem = re.fullmatch(r"SkillGem([A-Za-z0-9_]+)", posixpath.basename(metadata_id))
    if icon:
        directory, filename = posixpath.split(icon)
        variants = (posixpath.join(directory, "4k", filename), icon)
        for path in variants:
            try:
                index.get_file_record(path)
            except FileNotFoundError:
                continue
            images.append(CardImage(path, name + " skill icon.png", "skill_card_icon"))
            break
    candidates = [stem[1]] if stem else []
    for id_ in cover_ids:
        if re.fullmatch(r"[A-Za-z0-9_]+", id_):
            candidates.extend((id_, id_.removesuffix("Player")))
    for candidate in dict.fromkeys(candidates):
        path = f"{_COVER_ROOT}/GemHoverImage{candidate}.dds"
        try:
            index.get_file_record(path)
        except FileNotFoundError:
            continue
        images.append(CardImage(path, name + " skill cover.png", "skill_card_cover"))
        break
    return tuple(images)


def passive_icon(path: str) -> str:
    directory, filename = posixpath.split(path)
    icon = filename.removesuffix(".dds")
    if path.startswith("Art/2DArt/SkillIcons/passives/"):
        folder = posixpath.basename(directory)
        if folder != "passives":
            icon += f" ({folder})"
    return icon
