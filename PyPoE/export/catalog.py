"""Resource definitions only. Discovering commands never imports a game parser."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from typing import TYPE_CHECKING, Protocol, cast

if TYPE_CHECKING:
    import os
    from collections.abc import Callable

    from PyPoE.export.context import DataContext
    from PyPoE.export.options import BuilderOptions
    from PyPoE.export.result import ExporterResult
    from PyPoE.game.formats.dat import RelationalReader

BOTH = (1, 2)
TEXT = ("wikitext",)
LUA = ("lua",)
PAGES = TEXT + LUA


class BuilderParser(Protocol):
    @property
    def data_context(self) -> DataContext | None: ...
    @property
    def rr(self) -> RelationalReader: ...


class BuilderParserFactory(Protocol):
    __name__: str

    def __call__(
        self,
        base_path: str | os.PathLike[str],
        parsed_args: BuilderOptions | None = None,
        *,
        context: DataContext | None = None,
    ) -> BuilderParser: ...


@dataclass(frozen=True, slots=True)
class BuilderCommand:
    parser_class: BuilderParserFactory
    action: Callable[..., ExporterResult]

    def open(
        self,
        base_path: str | os.PathLike[str],
        args: BuilderOptions,
        data_context: DataContext | None = None,
    ) -> BuilderParser:
        return self.parser_class(base_path=base_path, parsed_args=args, context=data_context)

    def build(
        self,
        source: BuilderParser,
        args: BuilderOptions,
        *extra: object,
        **kwargs: object,
    ) -> ExporterResult:
        from PyPoE.export.context import use_data_context

        with use_data_context(getattr(source, "data_context", None)):
            return self.action(source, args, *extra, **kwargs)


@dataclass(frozen=True, slots=True)
class Resource:
    """A local export and the wiki topic it can supply, when supported."""

    label: str
    topic: str = ""
    builder: str = ""
    template: str = ""
    games: tuple[int, ...] = BOTH
    formats: tuple[str, ...] = PAGES
    indent: tuple[int, int] = (33, 33)
    wiki_games: tuple[int, ...] | None = None
    article: bool = False
    artwork: tuple[int, ...] = ()
    images: bool = False
    language: bool = False
    chunk: tuple[int, int] = (0, 0)
    browse: str = ""
    example: str = ""
    namespace: str = ""
    file_stem: str = ""

    @property
    def help(self) -> str:
        suffix = "" if self.games == BOTH else f" (PoE {self.games[0]})"
        return self.label[0].upper() + self.label[1:] + suffix

    def command(self, game: int, action: str, *, alternate: bool = False) -> BuilderCommand:
        if game not in self.games:
            msg = f"{self.label} unavailable in PoE {game}"
            raise ValueError(msg)
        name = "Alternate" + self.builder if alternate else self.builder
        return _command(game, self.topic, name, action)


def _command(game: int, module: str, name: str, action: str) -> BuilderCommand:
    module_obj = import_module(f"PyPoE.wiki.poe{game}.{module}")
    cls = cast("BuilderParserFactory", getattr(module_obj, name))
    return BuilderCommand(cls, cast("Callable[..., ExporterResult]", getattr(cls, action)))


# The topic also names the builder module. Only explicitly marked articles
# participate in publication, even when a local preview uses the same template.
RESOURCES = {
    "gem": Resource(
        "gems",
        "gems",
        template="Item",
        formats=TEXT,
        file_stem="item",
        indent=(40, 0),
        article=True,
        artwork=BOTH,
        language=True,
        browse="Gem",
        example="Ice Nova",
    ),
    "item": Resource(
        "base items",
        "items",
        "ItemsParser",
        "Item",
        indent=(40, 0),
        article=True,
        artwork=BOTH,
        images=True,
        language=True,
        chunk=(250, 25),
        browse="Base item",
        example="Crude Bow",
    ),
    "mod": Resource(
        "modifiers",
        "mods",
        "ModParser",
        "Mod",
        namespace="Modifier",
        article=True,
        language=True,
        chunk=(250, 250),
    ),
    "passive": Resource(
        "passive skills",
        "passives",
        "PassiveSkillParser",
        "Passive skill",
        namespace="Passive Skill",
        file_stem="passive_skill",
        indent=(28, 36),
        article=True,
        language=True,
        images=True,
        artwork=BOTH,
        chunk=(0, 100),
    ),
    "area": Resource(
        "areas",
        "areas",
        "AreaParser",
        "Area",
        namespace="Area",
        article=True,
        language=True,
        artwork=BOTH,
        chunk=(0, 50),
    ),
    "ascendancy": Resource(
        "ascendancies",
        "ascendancies",
        "AscendancyParser",
        "Ascendancy class",
        games=(2,),
        indent=(0, 0),
        article=True,
        language=True,
        images=True,
        chunk=(0, 50),
    ),
    "unique": Resource(
        "unique items",
        "uniques",
        "UniquesParser",
        "Item",
        games=(2,),
        indent=(40, 0),
        browse="Unique item",
        example="Widowhail",
    ),
    "table": Resource("tables", formats=("json", "parquet"), browse="Table"),
    "skill": Resource(
        "skills and granted effects",
        "skills",
        "SkillParser",
        "Skill",
        namespace="Skill",
        indent=(40, 0),
        wiki_games=(1,),
        chunk=(250, 0),
        article=True,
        artwork=(1,),
        images=True,
    ),
    "monster": Resource(
        "monsters",
        "monsters",
        "MonsterParser",
        "Monster",
        namespace="Monster",
        wiki_games=(1,),
        chunk=(250, 0),
        article=True,
    ),
    "mastery": Resource(
        "passive masteries",
        "masteries",
        "MasteryParser",
        "Mastery",
        games=(1,),
        namespace="Mastery",
        indent=(24, 24),
        article=True,
        artwork=(1,),
        images=True,
    ),
    "incursion": Resource(
        "incursion rooms",
        "incursion",
        "IncursionRoomParser",
        "Incursion room",
        games=(1,),
        file_stem="incursion_room",
        indent=(24, 24),
        article=True,
        artwork=(1,),
        images=True,
    ),
    "map": Resource(
        "maps",
        "maps",
        "MapsParser",
        "Item",
        games=(1,),
        indent=(40, 40),
        article=True,
        artwork=(1,),
        images=True,
    ),
    "map-series": Resource("map series", "map-series", games=(1,), formats=LUA),
    "atlas": Resource("atlas nodes", "atlas-nodes", games=(1,), formats=LUA, artwork=(1,)),
    "module": Resource(
        "Lua modules", "modules", formats=LUA, language=True, images=True, artwork=(1,)
    ),
    "artwork": Resource("missing artwork", "artwork", formats=("png",)),
    "data": Resource("game tables", "data", games=(2,), formats=LUA),
    "todo": Resource("maintenance tasks", "todos", games=(2,), formats=()),
}

# The map command exposes two additional Lua exports under --kind.
MAP_KINDS = {"map": "item", "map-series": "series", "atlas": "atlas"}
SERIES_TOPICS = MAP_KINDS.keys() - {"map-series"}
SELECTORS = {key: r for key, r in RESOURCES.items() if r.builder and key not in {"map", "unique"}}
_COMMON_LUA = ("ot", "minimap", "monster", "packs")
MODULES = {
    1: (
        *_COMMON_LUA,
        "bestiary",
        "blight",
        "crafting-bench",
        "delve",
        "harvest",
        "heist",
        "pantheon",
        "synthesis",
        "mercenaries",
    ),
    2: (*_COMMON_LUA, "keywords", "tags", "gemtags"),
}


def map_command(kind: str) -> BuilderCommand:
    action = {"item": "export_maps", "series": "export_map_series", "atlas": "export_atlas_nodes"}
    return RESOURCES["map"].command(1, action[kind])


def module_command(game: int, name: str) -> BuilderCommand:
    if name not in MODULES[game]:
        raise KeyError(name)
    return _command(game, "lua", "Lua", name.replace("-", "_"))


@dataclass(frozen=True, slots=True)
class Scope:
    """A comparison over a subset of a resource. It never expands a default run."""

    resource: str
    label: str
    action: str
    create_only: bool = False
    note: str = ""
    games: tuple[int, ...] = BOTH

    @property
    def topic(self) -> str:
        return RESOURCES[self.resource].topic


SCOPES = {
    "implicit": Scope(
        "mod",
        "missing item modifiers",
        "by_item",
        create_only=True,
        games=(2,),
        note="Checks base item modifiers. Only missing pages can be created.",
    ),
}


def comparisons(game: int = 2) -> dict[str, str]:
    result: dict[str, str] = {}
    for key, resource in RESOURCES.items():
        games = resource.games if resource.wiki_games is None else resource.wiki_games
        if resource.topic and game in games:
            result[key] = resource.topic
            result.update(
                (k, s.topic) for k, s in SCOPES.items() if s.resource == key and game in s.games
            )
    return result


ARTICLE_TOPICS = frozenset(r.topic for r in RESOURCES.values() if r.article)
ARTWORK_TOPICS = {
    game: frozenset(r.topic for r in RESOURCES.values() if game in r.artwork) for game in BOTH
}
LUA_TOPICS = frozenset(r.topic for r in RESOURCES.values() if r.formats == LUA)
RECHECK_TOPICS = ARTICLE_TOPICS | (LUA_TOPICS - {"data"})
