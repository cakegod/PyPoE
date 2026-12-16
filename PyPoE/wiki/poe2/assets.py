"""Resolve PoE 2 item textures, including skill cards and covers."""

from collections.abc import Iterator

from PyPoE.export.draft import item_identity
from PyPoE.wiki.assets import Artwork, by_id
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2.card_art import asset_stem, card_images
from PyPoE.wiki.poe2.gems.source import gem_variants


def item_art(rr, index, fields) -> Iterator[Artwork]:
    if fields.get("rarity_id", "").lower() != "normal":
        raise ValueError("Cannot infer variant or unique art from the base item")
    identity = item_identity(fields)
    base = by_id(rr, "BaseItemTypes", identity)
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
