"""Resolve client artwork from article identities, not localized search results."""

import posixpath
from collections.abc import Iterator

from PyPoE.export.context import DataContext
from PyPoE.wiki.images import Artwork, by_id, passive_icon
from PyPoE.wiki.images import file_name as file_name
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.publishing.article_review import require_editable_article


def article_art(context: DataContext, text: str) -> Iterator[Artwork]:
    require_editable_article(text)
    rr, index = context.rr, context.file_system.index
    templates = ("Item", "Passive skill", "Area")
    if context.game == 1:
        templates += ("Skill", "Mastery", "Incursion room")
    for template in templates:
        try:
            fields = ArticleTemplate.read(text, template).fields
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

            effect = by_id(rr, "GrantedEffects", fields.get("skill_id"))
            yield from skill_art(effect, fields, fields["skill_id"])
        elif template == "Incursion room":
            from PyPoE.wiki.poe1.incursion import room_icon

            room = by_id(rr, "IncursionRooms", fields.get("id"))
            if path := room["UIIcon"]:
                stem = room_icon(path)
                if fields.get("icon", stem) != stem:
                    raise ValueError("Incursion room icon differs from the client")
                source = context.ui_images[path].source
                yield Artwork(stem + " incursion room icon.png", source, "incursion_icon", path)
        elif template == "Mastery":
            group = by_id(rr, "PassiveSkillMasteryGroups", fields.get("id"))
            if group["Art"] and (path := group["Art"]["InactiveIcon"]):
                stem = posixpath.basename(path).removesuffix(".dds")
                if fields.get("icon", stem) != stem:
                    raise ValueError("Mastery icon differs from the client")
                yield Artwork(stem + " mastery icon.png", path, "mastery_icon")
        elif template == "Passive skill":
            table = "AlternatePassiveSkills" if fields.get("alternate_tree") else "PassiveSkills"
            row = by_id(rr, table, fields.get("id"))
            if path := row["Icon_DDSFile"]:
                stem = passive_icon(path)
                if fields.get("icon", stem) != stem:
                    raise ValueError("Passive icon differs from the client")
                if context.game == 2:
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
            row = by_id(rr, "WorldAreas", fields.get("id"))
            if row["LoadingScreens"]:
                path = row["LoadingScreens"][0]
                stem = posixpath.basename(path).removesuffix(".dds")
                if fields.get("loading_screen", stem) != stem:
                    raise ValueError("Area loading screen differs from the client")
                yield Artwork(stem + " loading screen.png", path, "loading_screen")
        return
