"""Resolve PoE 2 item textures, including skill cards and covers."""

from collections import defaultdict
from collections.abc import Iterator

from PyPoE.export.context import DataContext
from PyPoE.export.draft import item_identity
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.images import Artwork, by_id, file_name
from PyPoE.wiki.poe2.card_art import asset_stem, card_images
from PyPoE.wiki.poe2.gems.infobox import gem_name
from PyPoE.wiki.poe2.gems.source import gem_variants
from PyPoE.wiki.poe2.item_constants import TITLES


def inventory_icons(rr):
    """Group candidate owners once per client, resolving textures only for requested names."""
    items = rr["BaseItemTypes.dat64"]
    items.ensure_index("Id")
    owners = defaultdict(list)
    for key, rows in items.index["Id"].items():
        for row in rows:
            name = (
                TITLES.names["English"].get(key) or TITLES.pages["English"].get(key) or row["Name"]
            )
            if not isinstance(name, str) or not name:
                continue
            stem = TITLES.icons.get(key) or name + TITLES.suffixes["English"].get(key, "")
            try:
                # ItemBuilder strips colons before writing inventory_icon.
                filename = file_name(asset_stem(stem.replace(":", "")) + " inventory icon.png")
            except ValueError:
                continue
            owners[filename].append(row)
    return owners


def _check_inventory_icon(context, base, filename, visual):
    if context.inventory_icons is None:
        context.inventory_icons = inventory_icons(context.rr)
    owners = context.inventory_icons.get(file_name(filename), ())
    if not any(row is base for row in owners):
        raise ValueError(f"Inventory icon name differs from the client: {filename}")
    source = visual["DDSFile"], visual["Composition"]
    for row in owners:
        other = row["ItemVisualIdentity"]
        if not other or not other["DDSFile"]:
            continue
        if (other["DDSFile"], other["Composition"]) != source:
            raise ValueError(f"Ambiguous inventory artwork for {filename}")


def item_art(context: DataContext, fields) -> Iterator[Artwork]:
    rr = context.rr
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
    name = asset_stem(fields.get("name") or TITLES.names["English"].get(identity) or base["Name"])
    visual = base["ItemVisualIdentity"]
    # Never populate an editor's shared alias (e.g. "Item") with an individual icon.
    if not fields.get("inventory_icon") or fields["inventory_icon"] == name:
        if visual and visual["DDSFile"]:
            composition = visual["Composition"]
            if composition not in (0, 1):
                raise ValueError(f"Unsupported inventory composition: {composition}")
            filename = name + " inventory icon.png"
            if not matches:
                _check_inventory_icon(context, base, filename, visual)
            yield Artwork(
                filename,
                visual["DDSFile"],
                "flask" if composition == 1 else "inventory_icon",
            )
    if matches:
        effect = matches[0]["GrantedEffect"]
        active = effect["ActiveSkill"]
        if active:
            for art in card_images(
                context.file_system.index,
                identity,
                name,
                active["Icon_DDSFile"],
                cover_ids=(game_id(active), game_id(effect)),
            ):
                if art.field == "skill_card_icon":
                    stem = fields.get("active_skill_name") or active["DisplayedName"] or name
                    if not fields.get("skill_icon") or fields["skill_icon"] == stem:
                        yield Artwork(asset_stem(stem) + " skill icon.png", art.asset, art.field)
                    elif gem_id and skill_id and fields["skill_icon"] == name:
                        # A gem package names its icon after the gem, not its granted skill.
                        owners = [
                            game_id(v)
                            for v in variants
                            if file_name(asset_stem(gem_name(v["Name"] or base["Name"])))
                            == file_name(name)
                        ]
                        if owners == [gem_id] and fields.get("name") == gem_name(
                            matches[0]["Name"] or base["Name"]
                        ):
                            yield Artwork(art.filename, art.asset, art.field)
                elif (
                    not fields.get("skill_card_cover") or fields["skill_card_cover"] == art.filename
                ):
                    yield Artwork(art.filename, art.asset, art.field)
