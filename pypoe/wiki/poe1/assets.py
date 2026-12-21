"""PoE 1 icon sources and transformations used by the shared artwork review."""

from typing import TYPE_CHECKING

lazy from PIL import Image

from pypoe.export.draft import ItemKey
from pypoe.game.constants.poe1 import GemStyles, ItemVisualCompositions
from pypoe.wiki.game_id import game_id
from pypoe.wiki.images import Artwork, by_id, decode_dds
from pypoe.wiki.item_fields import gem_effects
from pypoe.wiki.poe1 import GEM_CLASSES
from pypoe.wiki.poe1.incursion import room_image
from pypoe.wiki.poe1.items import (
    GemAttribute,
    ItemsParser,
    card_art,
    card_art_path,
    gem_icon,
    inventory_icon,
)
from pypoe.wiki.poe1.maps import MapsParser, crop_map_icon
from pypoe.wiki.poe1.parser import (
    RowValue,
    as_row,
    row_field,
    row_text,
    skill_icon_name,
)
lazy from pypoe.export.context import DataContext

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping

    from pypoe.game.formats.dat import DatRecord, RelationalReader

_FLASK_WIDTH = 234
_FLASK_HEIGHT = 156
_ICON_MIN_SIZE = 78


def skill_art(effect: object, fields: Mapping[str, object], fallback: str) -> Iterator[Artwork]:
    active = as_row(row_field(effect, "ActiveSkill"))
    if bool(active is not None and (icon := row_text(active, "Icon_DDSFile"))):
        stem = skill_icon_name(active) or fallback
        if fields.get("skill_icon", stem) != stem:
            raise ValueError("Skill icon differs from the client")
        yield Artwork(stem + " skill icon.png", icon, "skill_icon")


def _gem(rr: RelationalReader, item: DatRecord, skill: str) -> RowValue:
    gems = rr["SkillGems.dat64"]
    gems.ensure_index("BaseItemTypesKey")
    rows = gems.index["BaseItemTypesKey"].get(item.rowid, ())
    matches: list[RowValue] = []
    for _, effect in gem_effects(rows, GemStyles.DEFAULT, strict=False):
        granted = as_row(row_field(effect, "GrantedEffect"))
        if granted is not None and game_id(granted) == skill:
            matches.append(effect)
    if len(matches) != 1:
        raise ValueError(f"No unique client gem variant for {skill!r}")
    return matches[0]


def _composition(value: object) -> ItemVisualCompositions:
    if isinstance(value, int) and not isinstance(value, bool):
        return ItemVisualCompositions(value)
    raise TypeError(f"Expected a numeric visual composition, got {type(value).__name__}")


def _int_value(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise TypeError(f"Expected an integer, got {type(value).__name__}")


def _map_art(
    context: DataContext,
    item: object,
    key: str,
    visual: RowValue | None,
    fields: Mapping[str, object],
) -> Iterator[Artwork]:
    if bool(visual is not None and (path := row_text(visual, "DDSFile"))):
        series, stem = MapsParser(context.base_path, context=context).icon_series(item, fields)
        identity = f"{key}#{game_id(series)}"
        yield Artwork(stem + " inventory icon.png", path, "map_icon", identity)


def _card_art(
    rr: RelationalReader, item: DatRecord, name: str, fields: Mapping[str, object]
) -> Iterator[Artwork]:
    if fields.get("card_art", name) != name:
        return
    cards = rr["DivinationCardArt.dat64"]
    cards.ensure_index("BaseItemTypesKey")
    matches = cards.index["BaseItemTypesKey"].get(item.rowid, ())
    first = next(iter(matches), None) if len(matches) == 1 else None
    source = row_text(first, "ArtFile") if first is not None else ""
    if bool(source):
        yield Artwork(name + " card art.png", card_art_path(source), "card_art")


def _inventory_art(
    fields: Mapping[str, object],
    name: str,
    identity: str,
    visual: RowValue | None,
) -> Iterator[Artwork]:
    path = row_text(visual, "DDSFile") if visual is not None else ""
    if visual is None or not bool(path) or path in ItemsParser.PLACEHOLDER_IMAGES:
        return
    stem = name.replace(":", "")
    if fields.get("inventory_icon", stem) != stem or fields.get("name", name) != name:
        return
    comp = _composition(row_field(visual, "Composition"))
    if comp == ItemVisualCompositions.GEM and not bool(identity):
        raise ValueError("Gem artwork needs an exact variant")
    role = "flask" if comp == ItemVisualCompositions.FLASK else "inventory_icon"
    yield Artwork(stem + " inventory icon.png", path, role, identity)


def item_art(context: DataContext, fields: Mapping[str, object]) -> Iterator[Artwork]:
    rr = context.rr
    parsed = ItemKey.from_fields(fields)
    key = parsed.metadata
    item = by_id(rr, "BaseItemTypes", key)
    kind = game_id(row_field(item, "ItemClassesKey"))
    if fields.get("rarity_id", "normal") != "normal" or fields.get("class_id") != kind:
        raise ValueError("Check the base item class and rarity before using its artwork")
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
            raise ValueError("The gem variant does not match the article")
        yield from skill_art(row_field(effect, "GrantedEffect"), fields, name)
        name = effect_name or name
        identity = f"{key}#{skill}"
    elif kind == "DivinationCard":
        yield from _card_art(rr, item, name, fields)
    yield from _inventory_art(fields, name, identity, visual)


def _compose_incursion(context: DataContext, art: Artwork, image: Image.Image) -> Image.Image:
    record = context.ui_images[art.identity]
    if record.source != art.path:
        raise ValueError("The Incursion atlas changed")
    return room_image(image, record)


def _compose_flask(image: Image.Image) -> Image.Image:
    if image.width < _FLASK_WIDTH or image.height < _FLASK_HEIGHT:
        raise ValueError("Not a three-layer PoE 1 flask texture")
    return inventory_icon(image.convert("RGBA"), flask=True)


def _compose_map(
    context: DataContext,
    art: Artwork,
    image: Image.Image,
    layer: Callable[[str], Image.Image],
) -> Image.Image:
    key, _, series_id = art.identity.partition("#")
    item = by_id(context.rr, "BaseItemTypes", key)
    series = by_id(context.rr, "MapSeries", series_id)
    visual = as_row(row_field(item, "ItemVisualIdentity"))
    if visual is None or row_text(visual, "DDSFile") != art.path:
        raise ValueError("The map sigil changed")
    parser = MapsParser(context.base_path, context=context)
    return parser.render_icon(
        item,
        series,
        image.convert("RGBA"),
        layer,
    )


def _compose_inventory(
    context: DataContext,
    art: Artwork,
    image: Image.Image,
    layer: Callable[[str], Image.Image],
) -> Image.Image:
    if not bool(art.identity):
        return inventory_icon(image, flask=False)
    key, _, skill = art.identity.partition("#")
    item = by_id(context.rr, "BaseItemTypes", key)
    visual = as_row(row_field(item, "ItemVisualIdentity"))
    if visual is None:
        raise ValueError("The gem texture no longer matches the client")
    variant = _gem(context.rr, item, skill)
    comp = _composition(row_field(visual, "Composition"))
    width = _FLASK_WIDTH if comp == ItemVisualCompositions.GEM else _ICON_MIN_SIZE
    if (
        row_text(visual, "DDSFile") != art.path
        or image.width < width
        or image.height < _ICON_MIN_SIZE
    ):
        raise ValueError("The gem texture no longer matches the client")
    granted = as_row(row_field(variant, "GrantedEffect"))
    attribute = row_field(granted, "Attribute") if granted is not None else None
    if not isinstance(attribute, GemAttribute):
        raise TypeError(f"Unknown gem attribute for {skill}")
    return gem_icon(
        image.convert("RGBA"),
        comp,
        attribute.abbr_lower,
        GemStyles(_int_value(row_field(variant, "ItemColor"))),
        layer,
    )


def _compose_role(
    context: DataContext,
    art: Artwork,
    image: Image.Image,
    layer: Callable[[str], Image.Image],
) -> Image.Image:
    role = art.role
    if role == "atlas-nodes":
        result = crop_map_icon(image)
    elif role == "incursion_icon":
        result = _compose_incursion(context, art, image)
    elif role == "card_art":
        result = card_art(image)
    elif role == "flask":
        result = _compose_flask(image)
    elif role == "map_icon":
        result = _compose_map(context, art, image, layer)
    elif role == "inventory_icon":
        result = _compose_inventory(context, art, image, layer)
    else:
        result = image
    return result


def compose(context: DataContext, art: Artwork, image: Image.Image) -> Image.Image:
    def layer(path: str) -> Image.Image:
        index = context.file_system.index
        if index is None:
            raise FileNotFoundError("The client index is unavailable")
        record = index.get_file_record(path)
        del record
        return decode_dds(context.file_system.dds(path)).convert("RGBA")

    return _compose_role(context, art, image, layer)
