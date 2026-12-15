"""Resolve client artwork from article identities, not localized search results."""

import posixpath
import re
from collections.abc import Iterator
from dataclasses import dataclass

from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.card_art import asset_stem, card_images, passive_icon
from PyPoE.wiki.poe2.gems.source import gem_variants
from PyPoE.wiki.poe2.publishing.article_review import item_identity, require_editable_article


def file_name(name: str) -> str:
    """Normalize common MediaWiki aliases before grouping potential collisions."""
    if not isinstance(name, str) or re.search(r'[<>:"/\\|?*#\[\]{}\x00-\x1f]', name):
        raise ValueError(f"Invalid asset filename: {name!r}")
    name = " ".join(name.replace("_", " ").split())
    if not name or name.startswith(".") or len(name.encode()) > 240:
        raise ValueError(f"Invalid asset filename: {name!r}")
    return name[0].upper() + name[1:]


@dataclass(frozen=True)
class Artwork:
    name: str
    path: str
    role: str

    def __post_init__(self):
        if not file_name(self.name).endswith(".png"):
            raise ValueError("Client textures require a .png filename")
        if (
            not isinstance(self.path, str)
            or not re.fullmatch(r"(?i)art/[^\\:\x00-\x1f]+\.dds", self.path)
            or set(self.path.split("/")) & {"", ".", ".."}
        ):
            raise ValueError(f"Expected an indexed Art/...dds path, got {self.path!r}")


def _by_id(rr, table, identity):
    if not identity:
        raise ValueError(f"Missing {table} ID")
    rows = rr[table + ".dat64"]
    rows.ensure_index("Id")
    matches = rows.index["Id"].get(identity, ())
    if len(matches) != 1:
        raise ValueError(f"No unique {table} row for {identity!r}")
    return next(iter(matches))


def _items(rr, index, fields) -> Iterator[Artwork]:
    if fields.get("rarity_id", "").lower() != "normal":
        raise ValueError("Cannot infer variant or unique art from the base item")
    identity = item_identity(fields)
    base = _by_id(rr, "BaseItemTypes", identity)
    variants = gem_variants(rr, base)
    gem_id, skill_id = fields.get("gem_effect_id"), fields.get("skill_id")
    matches = [
        v
        for v in variants
        if (not gem_id or game_id(v) == gem_id)
        and (not skill_id or game_id(v["GrantedEffect"]) == skill_id)
    ]
    if (gem_id or skill_id or variants) and len(matches) != 1:
        raise ValueError("Missing or ambiguous gem variant; specify both effect IDs in the draft")
    name = asset_stem(fields.get("name") or base["Name"])
    visual = base["ItemVisualIdentity"]
    # Never populate an editor's shared alias (e.g. "Item") with an individual icon.
    if not fields.get("inventory_icon") or fields["inventory_icon"] == name:
        if visual and visual["DDSFile"]:
            composition = visual["Composition"]
            if composition not in (0, 1):
                raise ValueError(f"Unsupported inventory composition: {composition}")
            yield Artwork(
                name + " inventory icon.png",
                visual["DDSFile"],
                "flask" if composition == 1 else "inventory_icon",
            )
    if matches:
        effect = matches[0]["GrantedEffect"]
        active = effect["ActiveSkill"]
        if active:
            for art in card_images(
                index,
                identity,
                name,
                active["Icon_DDSFile"],
                cover_ids=(game_id(active), game_id(effect)),
            ):
                if art.field == "skill_card_icon":
                    stem = fields.get("active_skill_name") or active["DisplayedName"] or name
                    if not fields.get("skill_icon") or fields["skill_icon"] == stem:
                        yield Artwork(asset_stem(stem) + " skill icon.png", art.asset, art.field)
                elif (
                    not fields.get("skill_card_cover") or fields["skill_card_cover"] == art.filename
                ):
                    yield Artwork(art.filename, art.asset, art.field)


def article_art(rr, index, text: str) -> Iterator[Artwork]:
    require_editable_article(text)
    for template in ("Item", "Passive skill", "Area"):
        try:
            fields = ArticleTemplate.read(text, template).fields
        except ValueError:
            continue
        if template == "Item":
            yield from _items(rr, index, fields)
        elif template == "Passive skill":
            table = "AlternatePassiveSkills" if fields.get("alternate_tree") else "PassiveSkills"
            row = _by_id(rr, table, fields.get("id"))
            path = row["Icon_DDSFile"]
            if path:
                stem = passive_icon(path)
                if fields.get("icon", stem) != stem:
                    raise ValueError("Passive icon differs from the client")
                directory, filename = posixpath.split(path)
                high = posixpath.join(directory, "4k", filename)
                try:
                    index.get_file_record(high)
                except FileNotFoundError:
                    pass
                else:
                    path = high
                yield Artwork(stem + " passive skill icon.png", path, "passive_icon")
        else:
            row = _by_id(rr, "WorldAreas", fields.get("id"))
            if row["LoadingScreens"]:
                path = row["LoadingScreens"][0]
                stem = posixpath.basename(path).removesuffix(".dds")
                if fields.get("loading_screen", stem) != stem:
                    raise ValueError("Area loading screen differs from the client")
                yield Artwork(stem + " loading screen.png", path, "loading_screen")
        return
