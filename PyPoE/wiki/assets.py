"""Resolve client artwork from article identities, not localized search results."""

import posixpath
import re
from collections.abc import Iterator
from dataclasses import dataclass

from PyPoE.export.context import DataContext
from PyPoE.wiki.images import passive_icon
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.poe2.publishing.article_review import require_editable_article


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
    identity: str = ""

    @property
    def source(self) -> tuple[str, ...]:
        """Only composed artwork needs a game identity as well as a texture."""
        return (self.path, self.role, self.identity) if self.identity else (self.path, self.role)

    def __post_init__(self):
        if not file_name(self.name).endswith(".png"):
            raise ValueError("Client textures require a .png filename")
        if (
            not isinstance(self.path, str)
            or not re.fullmatch(r"(?i)art/[^\\:\x00-\x1f]+\.dds", self.path)
            or set(self.path.split("/")) & {"", ".", ".."}
        ):
            raise ValueError(f"Expected an indexed Art/...dds path, got {self.path!r}")


def by_id(rr, table, identity):
    if not identity:
        raise ValueError(f"Missing {table} ID")
    rows = rr[table + ".dat64"]
    rows.ensure_index("Id")
    matches = rows.index["Id"].get(identity, ())
    if len(matches) != 1:
        raise ValueError(f"No unique {table} row for {identity!r}")
    return next(iter(matches))


def skill_art(effect, fields, fallback: str) -> Iterator[Artwork]:
    from PyPoE.wiki.poe1.parser import skill_icon_name

    active = effect["ActiveSkill"]
    if active and active["Icon_DDSFile"]:
        stem = skill_icon_name(active) or fallback
        if fields.get("skill_icon", stem) != stem:
            raise ValueError("Skill icon differs from the client")
        yield Artwork(stem + " skill icon.png", active["Icon_DDSFile"], "skill_icon")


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

                yield from poe2_items(rr, index, fields)
        elif template == "Skill":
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
