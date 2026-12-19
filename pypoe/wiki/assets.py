"""Resolve client artwork from article identities, not localized search results."""

from __future__ import annotations

import posixpath
from collections.abc import Iterable, Iterator, Mapping
from typing import TYPE_CHECKING, cast

from pypoe.game.formats.dat import DatRecord, IndexResult
from pypoe.wiki.images import Artwork, by_id, passive_icon
from pypoe.wiki.poe1.incursion import room_icon
from pypoe.wiki.poe2.article import comparison_fields
from pypoe.wiki.poe2.publishing.article_review import require_editable_article

if TYPE_CHECKING:
    from pypoe.export.context import DataContext

POE2_GAME = 2


def _field(row: object, key: str) -> object:
    if isinstance(row, Mapping):
        return cast("Mapping[str, object]", row).get(key)
    if isinstance(row, DatRecord):
        return row[key]
    if isinstance(row, IndexResult) and len(row) == 1:
        return _field(row.only(), key)
    return None


def _text(value: object) -> str:
    if isinstance(value, IndexResult) and len(value) == 1:
        value = value.only()
    return value if isinstance(value, str) else ""


def _identity(fields: Mapping[str, object], key: str, table: str) -> str:
    del table
    return _text(fields.get(key))


def _rows(value: object) -> list[object]:
    if isinstance(value, (list, IndexResult)):
        return list(cast("Iterable[object]", value))
    if isinstance(value, DatRecord) and len(value) == 1:
        return [value[0]]
    return []


def _item_art(context: DataContext, fields: Mapping[str, object]) -> Iterator[Artwork]:
    if context.game == 1:
        from pypoe.wiki.poe1.assets import item_art

        yield from item_art(context, fields)
    else:
        from pypoe.wiki.poe2.assets import item_art as poe2_items

        yield from poe2_items(context, fields)


def _skill_art(context: DataContext, fields: Mapping[str, object]) -> Iterator[Artwork]:
    from pypoe.wiki.poe1.assets import skill_art

    effect = by_id(context.rr, "GrantedEffects", _identity(fields, "skill_id", "GrantedEffects"))
    yield from skill_art(effect, fields, _text(fields.get("skill_id")))


def _incursion_art(context: DataContext, fields: Mapping[str, object]) -> Iterator[Artwork]:
    room = by_id(context.rr, "IncursionRooms", _identity(fields, "id", "IncursionRooms"))
    path = _text(_field(room, "UIIcon"))
    if not path:
        return
    stem = _text(room_icon(path))
    if _text(fields.get("icon") or stem) != stem:
        raise ValueError("Incursion room icon differs from the client")
    source = context.ui_images[path].source
    yield Artwork(stem + " incursion room icon.png", source, "incursion_icon", path)


def _mastery_art(context: DataContext, fields: Mapping[str, object]) -> Iterator[Artwork]:
    group = by_id(
        context.rr,
        "PassiveSkillMasteryGroups",
        _identity(fields, "id", "PassiveSkillMasteryGroups"),
    )
    path = _text(_field(_field(group, "Art"), "InactiveIcon"))
    if not path:
        return
    stem = posixpath.basename(path).removesuffix(".dds")
    if _text(fields.get("icon") or stem) != stem:
        raise ValueError("Mastery icon differs from the client")
    yield Artwork(stem + " mastery icon.png", path, "mastery_icon")


def _high_passive_path(context: DataContext, path: str) -> str:
    index = context.file_system.index
    if context.game != POE2_GAME or index is None:
        return path
    directory, filename = posixpath.split(path)
    high = posixpath.join(directory, "4k", filename)
    try:
        _ = index.get_file_record(high)
    except FileNotFoundError:
        return path
    return high


def _passive_art(context: DataContext, fields: Mapping[str, object]) -> Iterator[Artwork]:
    table = "AlternatePassiveSkills" if fields.get("alternate_tree") else "PassiveSkills"
    row = by_id(context.rr, table, _identity(fields, "id", table))
    path = _text(_field(row, "Icon_DDSFile"))
    if not path:
        return
    stem = passive_icon(path)
    if _text(fields.get("icon") or stem) != stem:
        raise ValueError("Passive icon differs from the client")
    yield Artwork(
        stem + " passive skill icon.png",
        _high_passive_path(context, path),
        "passive_icon",
    )


def _area_art(context: DataContext, fields: Mapping[str, object]) -> Iterator[Artwork]:
    row = by_id(context.rr, "WorldAreas", _identity(fields, "id", "WorldAreas"))
    loading = _rows(_field(row, "LoadingScreens"))
    path = _text(loading[0]) if loading else ""
    if not path:
        return
    stem = posixpath.basename(path).removesuffix(".dds")
    if _text(fields.get("loading_screen") or stem) != stem:
        raise ValueError("Area loading screen differs from the client")
    yield Artwork(stem + " loading screen.png", path, "loading_screen")


_HANDLERS = {
    "Item": _item_art,
    "Skill": _skill_art,
    "Incursion room": _incursion_art,
    "Mastery": _mastery_art,
    "Passive skill": _passive_art,
    "Area": _area_art,
}


def article_art(context: DataContext, text: str) -> Iterator[Artwork]:
    require_editable_article(text)
    templates = ("Item", "Passive skill", "Area")
    if context.game == 1:
        templates += ("Skill", "Mastery", "Incursion room")
    for template in templates:
        try:
            fields = comparison_fields(text, template)
        except ValueError:
            continue
        yield from _HANDLERS[template](context, fields)
        return
