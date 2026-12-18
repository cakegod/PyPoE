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
from PyPoE.wiki.poe1.parser import (
    RowValue,
    as_row,
    row_field,
    row_text,
    skill_icon_name,
)

_FLASK_WIDTH = 234
_FLASK_HEIGHT = 156
_ICON_MIN_SIZE = 78


def skill_art(effect: object, fields: Mapping[str, object], fallback: str) -> Iterator[Artwork]:
    active = as_row(row_field(effect, "ActiveSkill"))
    if active is not None and (icon := row_text(active, "Icon_DDSFile")):
        stem = skill_icon_name(active) or fallback
        if fields.get("skill_icon", stem) != stem:
            msg = "Skill icon differs from the client"
            raise ValueError(msg)
        yield Artwork(stem + " skill icon.png", icon, "skill_icon")


def _gem(rr: RelationalReader, item: DatRecord, skill: str) -> RowValue:
    gems = rr["SkillGems.dat64"]
    gems.ensure_index("BaseItemTypesKey")
    rows = gems.index["BaseItemTypesKey"].get(item.rowid, ())
    matches: list[RowValue] = []
    for _, effect in gem_effects(rows, GEM_STYLES.DEFAULT, strict=False):
        granted = as_row(row_field(effect, "GrantedEffect"))
        if granted is not None and game_id(granted) == skill:
            matches.append(effect)
    if len(matches) != 1:
        msg = f"No unique client gem variant for {skill!r}"
        raise ValueError(msg)
    return matches[0]


def _composition(value: object) -> ITEM_VISUAL_COMPOSITIONS:
    if isinstance(value, int) and not isinstance(value, bool):
        return ITEM_VISUAL_COMPOSITIONS(value)
    msg = f"Expected a numeric visual composition, got {type(value).__name__}"
    raise TypeError(msg)


def _int_value(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    msg = f"Expected an integer, got {type(value).__name__}"
    raise TypeError(msg)


def _map_art(
    context: DataContext,
    item: object,
    key: str,
    visual: RowValue | None,
    fields: Mapping[str, object],
) -> Iterator[Artwork]:
    if visual is not None and (path := row_text(visual, "DDSFile")):
        series, stem = MapsParser(context.base_path, context=context).icon_series(item, fields)
        identity = f"{key}#{game_id(series)}"
        yield Artwork(stem + " inventory icon.png", path, "map_icon", identity)


def item_art(context: DataContext, fields: Mapping[str, object]) -> Iterator[Artwork]:
    rr = context.rr
    parsed = ItemKey.from_fields(fields)
    key = parsed.metadata
    item = by_id(rr, "BaseItemTypes", key)
    kind = game_id(row_field(item, "ItemClassesKey"))
    if fields.get("rarity_id", "normal") != "normal" or fields.get("class_id") != kind:
        msg = "Check the base item class and rarity before using its artwork"
        raise ValueError(msg)
    visual = as_row(row_field(item, "ItemVisualIdentity"))
    if kind in {"Map", "MapKey"}:
        yield from _map_art(context, item, key, visual, fields)
        return
    name = row_text(item, "Name")
    identity = ""
    if kind in GEM_CLASSES:
        skill = parsed.skill
        effect = _gem(rr, item, skill)
        effect_name = row_text(effect, "Name")
        if bool(effect_name) != (parsed.column == "base_item_id"):
            msg = "The gem variant does not match the article"
            raise ValueError(msg)
        yield from skill_art(row_field(effect, "GrantedEffect"), fields, name)
        name = effect_name or name
        identity = f"{key}#{skill}"
    elif kind == "DivinationCard" and fields.get("card_art", name) == name:
        cards = rr["DivinationCardArt.dat64"]
        cards.ensure_index("BaseItemTypesKey")
        matches = cards.index["BaseItemTypesKey"].get(item.rowid, ())
        first = next(iter(matches), None) if len(matches) == 1 else None
        source = row_text(first, "ArtFile") if first is not None else ""
        if source:
            yield Artwork(name + " card art.png", card_art_path(source), "card_art")
    path = row_text(visual, "DDSFile") if visual is not None else ""
    if visual is None or not path or path in ItemsParser.PLACEHOLDER_IMAGES:
        return
    stem = name.replace(":", "")
    if fields.get("inventory_icon", stem) != stem or fields.get("name", name) != name:
        return
    comp = _composition(row_field(visual, "Composition"))
    if comp == ITEM_VISUAL_COMPOSITIONS.GEM and not identity:
        msg = "Gem artwork needs an exact variant"
        raise ValueError(msg)
    role = "flask" if comp == ITEM_VISUAL_COMPOSITIONS.FLASK else "inventory_icon"
    yield Artwork(stem + " inventory icon.png", path, role, identity)


def compose(context: DataContext, art: Artwork, image: Image.Image) -> Image.Image:
    def layer(path: str) -> Image.Image:
        index = context.file_system.index
        if index is None:
            msg = "The client index is unavailable"
            raise FileNotFoundError(msg)
        record = index.get_file_record(path)
        del record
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
        if image.width < _FLASK_WIDTH or image.height < _FLASK_HEIGHT:
            msg = "Not a three-layer PoE 1 flask texture"
            raise ValueError(msg)
        return inventory_icon(image.convert("RGBA"), flask=True)
    if art.role == "map_icon":
        key, _, series_id = art.identity.partition("#")
        item = by_id(context.rr, "BaseItemTypes", key)
        series = by_id(context.rr, "MapSeries", series_id)
        visual = as_row(row_field(item, "ItemVisualIdentity"))
        if visual is None or row_text(visual, "DDSFile") != art.path:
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
    visual = as_row(row_field(item, "ItemVisualIdentity"))
    if visual is None:
        msg = "The gem texture no longer matches the client"
        raise ValueError(msg)
    variant = _gem(context.rr, item, skill)
    comp = _composition(row_field(visual, "Composition"))
    width = _FLASK_WIDTH if comp == ITEM_VISUAL_COMPOSITIONS.GEM else _ICON_MIN_SIZE
    if (
        row_text(visual, "DDSFile") != art.path
        or image.width < width
        or image.height < _ICON_MIN_SIZE
    ):
        msg = "The gem texture no longer matches the client"
        raise ValueError(msg)
    granted = as_row(row_field(variant, "GrantedEffect"))
    attribute = row_field(granted, "Attribute") if granted is not None else None
    if not isinstance(attribute, GemAttribute):
        msg = f"Unknown gem attribute for {skill}"
        raise TypeError(msg)
    return gem_icon(
        image.convert("RGBA"),
        comp,
        attribute.abbr_lower,
        GEM_STYLES(_int_value(row_field(variant, "ItemColor"))),
        layer,
    )
