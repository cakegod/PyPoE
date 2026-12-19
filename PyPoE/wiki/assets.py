"""Resolve client artwork from article identities, not localized search results."""

from __future__ import annotations

import posixpath
from collections.abc import Iterable, Iterator, Mapping
from typing import TYPE_CHECKING, cast

from PyPoE.game.formats.dat import DatRecord, IndexResult
from PyPoE.wiki.images import Artwork, by_id, passive_icon
from PyPoE.wiki.poe1.incursion import room_icon
from PyPoE.wiki.poe2.article import comparison_fields
from PyPoE.wiki.poe2.publishing.article_review import require_editable_article

if TYPE_CHECKING:
    from PyPoE.export.context import DataContext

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


def article_art(context: DataContext, text: str) -> Iterator[Artwork]:
    require_editable_article(text)
    rr, index = context.rr, context.file_system.index
    templates = ("Item", "Passive skill", "Area")
    if context.game == 1:
        templates += ("Skill", "Mastery", "Incursion room")
    for template in templates:
        try:
            fields = comparison_fields(text, template)
        except ValueError:
            continue
        if template == "Item":
            if context.game == 1:
                from PyPoE.wiki.poe1.assets import item_art

                yield from item_art(context, fields)
            else:
                from PyPoE.wiki.poe2.assets import item_art as poe2_items

                yield from poe2_items(context, fields)
        elif template == "Skill":
            from PyPoE.wiki.poe1.assets import skill_art

            effect = by_id(rr, "GrantedEffects", _identity(fields, "skill_id", "GrantedEffects"))
            yield from skill_art(effect, fields, _text(fields.get("skill_id")))
        elif template == "Incursion room":
            room = by_id(rr, "IncursionRooms", _identity(fields, "id", "IncursionRooms"))
            path = _text(_field(room, "UIIcon"))
            if path:
                stem = _text(room_icon(path))
                if _text(fields.get("icon") or stem) != stem:
                    msg = "Incursion room icon differs from the client"
                    raise ValueError(msg)
                source = context.ui_images[path].source
                yield Artwork(stem + " incursion room icon.png", source, "incursion_icon", path)
        elif template == "Mastery":
            group = by_id(
                rr,
                "PassiveSkillMasteryGroups",
                _identity(fields, "id", "PassiveSkillMasteryGroups"),
            )
            art = _field(group, "Art")
            path = _text(_field(art, "InactiveIcon"))
            if path:
                stem = posixpath.basename(path).removesuffix(".dds")
                if _text(fields.get("icon") or stem) != stem:
                    msg = "Mastery icon differs from the client"
                    raise ValueError(msg)
                yield Artwork(stem + " mastery icon.png", path, "mastery_icon")
        elif template == "Passive skill":
            table = "AlternatePassiveSkills" if fields.get("alternate_tree") else "PassiveSkills"
            row = by_id(rr, table, _identity(fields, "id", table))
            path = _text(_field(row, "Icon_DDSFile"))
            if path:
                stem = passive_icon(path)
                if _text(fields.get("icon") or stem) != stem:
                    msg = "Passive icon differs from the client"
                    raise ValueError(msg)
                if context.game == POE2_GAME and index is not None:
                    directory, filename = posixpath.split(path)
                    high = posixpath.join(directory, "4k", filename)
                    try:
                        high_record = index.get_file_record(high)
                        del high_record
                    except FileNotFoundError:
                        pass
                    else:
                        path = high
                yield Artwork(stem + " passive skill icon.png", path, "passive_icon")
        else:
            row = by_id(rr, "WorldAreas", _identity(fields, "id", "WorldAreas"))
            loading = _rows(_field(row, "LoadingScreens"))
            if loading:
                path = _text(loading[0])
                if path:
                    stem = posixpath.basename(path).removesuffix(".dds")
                    if _text(fields.get("loading_screen") or stem) != stem:
                        msg = "Area loading screen differs from the client"
                        raise ValueError(msg)
                    yield Artwork(stem + " loading screen.png", path, "loading_screen")
        return
