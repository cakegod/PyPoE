"""Resolve skill-card textures by game identity, not localized web URLs."""

import posixpath
import re
from dataclasses import dataclass

lazy from pypoe.game.storage.bundle import Index

_COVER_ROOT = "Art/Textures/Interface/2D/2DArt/UIImages/InGame/SmartHover/GemHoverImage"


@dataclass(frozen=True, slots=True)
class CardImage:
    asset: str
    filename: str
    field: str


def asset_stem(name: str) -> str:
    safe = re.sub(r'[<>:"/\\|?*#\[\]{}\x00-\x1f]+', "_", name).strip(" .")
    if not bool(safe):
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
    """
    Use indexed client paths, never a URL derived from the localized name.

    Returns:
        The computed value.
    """
    images: list[CardImage] = []
    name = asset_stem(display_name)
    stem = re.fullmatch(r"SkillGem([A-Za-z0-9_]+)", posixpath.basename(metadata_id))
    if bool(icon):
        directory, filename = posixpath.split(icon)
        variants = (posixpath.join(directory, "4k", filename), icon)
        for path in variants:
            try:
                record = index.get_file_record(path)
            except FileNotFoundError:
                continue
            del record
            images.append(CardImage(path, name + " skill icon.png", "skill_card_icon"))
            break
    candidates: list[str] = [stem[1]] if bool(stem) else []
    for id_ in cover_ids:
        if bool(re.fullmatch(r"[A-Za-z0-9_]+", id_)):
            candidates.extend((id_, id_.removesuffix("Player")))
    for candidate in dict.fromkeys(candidates):
        path = f"{_COVER_ROOT}/GemHoverImage{candidate}.dds"
        try:
            record = index.get_file_record(path)
        except FileNotFoundError:
            continue
        del record
        images.append(CardImage(path, name + " skill cover.png", "skill_card_cover"))
        break
    return tuple(images)
