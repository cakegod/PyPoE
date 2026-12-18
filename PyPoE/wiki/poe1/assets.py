"""PoE 1 icon sources and transformations used by the shared artwork review."""

from collections.abc import Iterator, Mapping

from PIL import Image

from PyPoE.export.context import DataContext
from PyPoE.export.draft import ItemKey
from PyPoE.game.constants.poe1 import GEM_STYLES, ITEM_VISUAL_COMPOSITIONS
from PyPoE.game.formats.dat import DatRecord, RelationalReader
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.images import Artwork, by_id, decode_dds
from PyPoE.wiki.item_fields import gem_effects
from PyPoE.wiki.poe1 import GEM_CLASSES
from PyPoE.wiki.poe1.incursion import room_image
from PyPoE.wiki.poe1.items import (
    GemAttribute,
    ItemsParser,
    card_art,
    card_art_path,
    gem_icon,
    inventory_icon,
)
from PyPoE.wiki.poe1.maps import MapsParser, crop_map_icon


def skill_art(effect: DatRecord, fields: Mapping[str, object], fallback: str) -> Iterator[Artwork]:
    from PyPoE.wiki.poe1.parser import skill_icon_name

    active = effect["ActiveSkill"]
    if active and active["Icon_DDSFile"]:
        stem = skill_icon_name(active) or fallback
        if fields.get("skill_icon", stem) != stem:
            msg = "Skill icon differs from the client"
            raise ValueError(msg)
        yield Artwork(stem + " skill icon.png", active["Icon_DDSFile"], "skill_icon")


def _gem(rr: RelationalReader, item: DatRecord, skill: str) -> DatRecord:
    gems = rr["SkillGems.dat64"]
    gems.ensure_index("BaseItemTypesKey")
    rows = gems.index["BaseItemTypesKey"].get(item.rowid, ())
    matches = [
        effect
        for _, effect in gem_effects(rows, GEM_STYLES.DEFAULT, strict=False)
        if game_id(effect["GrantedEffect"]) == skill
    ]
    if len(matches) != 1:
        msg = f"No unique client gem variant for {skill!r}"
        raise ValueError(msg)
    return matches[0]


def item_art(context: DataContext, fields: Mapping[str, object]) -> Iterator[Artwork]:
    rr = context.rr
    parsed = ItemKey.from_fields(fields)
    key = parsed.metadata
    item = by_id(rr, "BaseItemTypes", key)
    kind = game_id(item["ItemClassesKey"])
    if fields.get("rarity_id", "normal") != "normal" or fields.get("class_id") != kind:
        msg = "Check the base item class and rarity before using its artwork"
        raise ValueError(msg)
    visual = item["ItemVisualIdentity"]
    if kind in {"Map", "MapKey"}:
        if visual and (path := visual["DDSFile"]):
            series, stem = MapsParser(context.base_path, context=context).icon_series(item, fields)
            identity = f"{key}#{game_id(series)}"
            yield Artwork(stem + " inventory icon.png", path, "map_icon", identity)
        return
    name = item["Name"]
    identity = ""
    if kind in GEM_CLASSES:
        skill = parsed.skill
        effect = _gem(rr, item, skill)
        if bool(effect["Name"]) != (parsed.column == "base_item_id"):
            msg = "The gem variant does not match the article"
            raise ValueError(msg)
        yield from skill_art(effect["GrantedEffect"], fields, name)
        name = effect["Name"] or name
        identity = f"{key}#{skill}"
    elif kind == "DivinationCard" and fields.get("card_art", name) == name:
        cards = rr["DivinationCardArt.dat64"]
        cards.ensure_index("BaseItemTypesKey")
        matches = cards.index["BaseItemTypesKey"].get(item.rowid, ())
        if len(matches) == 1 and (source := matches[0]["ArtFile"]):
            yield Artwork(name + " card art.png", card_art_path(source), "card_art")
    if not visual or not (path := visual["DDSFile"]) or path in ItemsParser._PLACEHOLDER_IMAGES:
        return
    stem = name.replace(":", "")
    if fields.get("inventory_icon", stem) != stem or fields.get("name", name) != name:
        return
    comp = ITEM_VISUAL_COMPOSITIONS(visual["Composition"])
    if comp == ITEM_VISUAL_COMPOSITIONS.GEM and not identity:
        msg = "Gem artwork needs an exact variant"
        raise ValueError(msg)
    role = "flask" if comp == ITEM_VISUAL_COMPOSITIONS.FLASK else "inventory_icon"
    yield Artwork(stem + " inventory icon.png", path, role, identity)


def compose(context: DataContext, art: Artwork, image: Image.Image) -> Image.Image:
    def layer(path: str) -> Image.Image:
        context.file_system.index.get_file_record(path)
        return decode_dds(context.file_system.dds(path)).convert("RGBA")

    if art.role == "atlas-nodes":
        return crop_map_icon(image)
    if art.role == "incursion_icon":
        record = context.ui_images[art.identity]
        if record.source != art.path:
            msg = "The Incursion atlas changed"
            raise ValueError(msg)
        return room_image(image, record)
    if art.role == "card_art":
        return card_art(image)
    if art.role == "flask":
        if image.width < 234 or image.height < 156:
            msg = "Not a three-layer PoE 1 flask texture"
            raise ValueError(msg)
        return inventory_icon(image.convert("RGBA"), flask=True)
    if art.role == "map_icon":
        key, _, series_id = art.identity.partition("#")
        item = by_id(context.rr, "BaseItemTypes", key)
        series = by_id(context.rr, "MapSeries", series_id)
        if item["ItemVisualIdentity"]["DDSFile"] != art.path:
            msg = "The map sigil changed"
            raise ValueError(msg)
        parser = MapsParser(context.base_path, context=context)
        return parser.render_icon(
            item,
            series,
            image.convert("RGBA"),
            layer,
        )
    if art.role != "inventory_icon":
        return image
    if not art.identity:
        return inventory_icon(image, flask=False)
    key, _, skill = art.identity.partition("#")
    item = by_id(context.rr, "BaseItemTypes", key)
    visual = item["ItemVisualIdentity"]
    variant = _gem(context.rr, item, skill)
    comp = ITEM_VISUAL_COMPOSITIONS(visual["Composition"])
    width = 234 if comp == ITEM_VISUAL_COMPOSITIONS.GEM else 78
    if visual["DDSFile"] != art.path or image.width < width or image.height < 78:
        msg = "The gem texture no longer matches the client"
        raise ValueError(msg)
    attribute = variant["GrantedEffect"]["Attribute"]
    if not isinstance(attribute, GemAttribute):
        msg = f"Unknown gem attribute for {skill}"
        raise ValueError(msg)
    return gem_icon(
        image.convert("RGBA"),
        comp,
        attribute.abbr_lower,
        GEM_STYLES(variant["ItemColor"]),
        layer,
    )
