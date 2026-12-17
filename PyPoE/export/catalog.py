"""Resource definitions only. Discovering commands never imports a game parser."""

from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module

BOTH = (1, 2)
TEXT = ("wikitext",)
LUA = ("lua",)
PAGES = TEXT + LUA


@dataclass(frozen=True, slots=True)
class BuilderCommand:
    parser_class: type
    action: Callable

    def open(self, base_path, args, data_context=None):
        return self.parser_class(base_path=base_path, parsed_args=args, context=data_context)

    def build(self, source, args, *extra, **kwargs):
        from PyPoE.export.context import use_data_context

        with use_data_context(getattr(source, "data_context", None)):
            return self.action(source, args, *extra, **kwargs)


@dataclass(frozen=True, slots=True)
class Resource:
    """A local export and the wiki topic it can supply, when supported."""

    label: str
    builder: str = ""
    games: tuple[int, ...] = BOTH
    formats: tuple[str, ...] = PAGES
    topic: str = ""
    template: str = ""
    indent: tuple[int, int] = (33, 33)
    wiki_games: tuple[int, ...] | None = None
    article: bool = False
    artwork: tuple[int, ...] = ()
    images: bool = False
    language: bool = False
    chunk: tuple[int, int] = (0, 0)
    table: str = ""
    browse: str = ""
    example: str = ""
    namespace: str = ""
    file_stem: str = ""

    @property
    def help(self) -> str:
        suffix = "" if self.games == BOTH else f" (PoE {self.games[0]})"
        return self.label[0].upper() + self.label[1:] + suffix

    def command(self, game: int, action: str, *, alternate: bool = False):
        if game not in self.games:
            raise ValueError(f"{self.label} unavailable in PoE {game}")
        module, name = self.builder.split(".")
        if alternate:
            name = "Alternate" + name
        return _command(game, module, name, action)


def _command(game: int, module: str, name: str, action: str):
    cls = getattr(import_module(f"PyPoE.wiki.poe{game}.{module}"), name)
    return BuilderCommand(cls, getattr(cls, action))


RESOURCES = {
    "gem": Resource(
        "gems",
        formats=TEXT,
        topic="gems",
        file_stem="item",
        template="Item",
        indent=(40, 0),
        article=True,
        artwork=BOTH,
        language=True,
        browse="Gem",
        example="Ice Nova",
    ),
    "item": Resource(
        "base items",
        "items.ItemsParser",
        topic="items",
        template="Item",
        indent=(40, 0),
        article=True,
        artwork=BOTH,
        images=True,
        language=True,
        chunk=(250, 25),
        table="BaseItemTypes.dat",
        browse="Base item",
        example="Crude Bow",
    ),
    "mod": Resource(
        "modifiers",
        "mods.ModParser",
        topic="mods",
        namespace="Modifier",
        template="Mod",
        article=True,
        language=True,
        chunk=(250, 250),
        table="Mods.dat",
    ),
    "passive": Resource(
        "passive skills",
        "passives.PassiveSkillParser",
        topic="passives",
        namespace="Passive Skill",
        file_stem="passive_skill",
        template="Passive skill",
        indent=(28, 36),
        article=True,
        language=True,
        images=True,
        artwork=BOTH,
        chunk=(0, 100),
        table="PassiveSkills.dat",
    ),
    "area": Resource(
        "areas",
        "areas.AreaParser",
        topic="areas",
        namespace="Area",
        template="Area",
        article=True,
        language=True,
        artwork=BOTH,
        chunk=(0, 50),
        table="WorldAreas.dat",
    ),
    "ascendancy": Resource(
        "ascendancies",
        "ascendancies.AscendancyParser",
        (2,),
        topic="ascendancies",
        template="Ascendancy class",
        indent=(0, 0),
        article=True,
        language=True,
        images=True,
        chunk=(0, 50),
        table="Ascendancy.dat",
    ),
    "unique": Resource(
        "unique items",
        "uniques.UniquesParser",
        (2,),
        topic="uniques",
        template="Item",
        indent=(40, 0),
        browse="Unique item",
        example="Widowhail",
    ),
    "table": Resource("tables", formats=("json", "parquet"), browse="Table"),
    "skill": Resource(
        "skills and granted effects",
        "skills.SkillParser",
        topic="skills",
        namespace="Skill",
        template="Skill",
        indent=(40, 0),
        wiki_games=(1,),
        chunk=(250, 0),
        article=True,
        artwork=(1,),
        images=True,
    ),
    "monster": Resource(
        "monsters",
        "monsters.MonsterParser",
        topic="monsters",
        namespace="Monster",
        template="Monster",
        wiki_games=(1,),
        chunk=(250, 0),
        article=True,
    ),
    "mastery": Resource(
        "passive masteries",
        "masteries.MasteryParser",
        (1,),
        topic="masteries",
        namespace="Mastery",
        template="Mastery",
        indent=(24, 24),
        article=True,
        artwork=(1,),
        images=True,
    ),
    "incursion": Resource(
        "incursion rooms",
        "incursion.IncursionRoomParser",
        (1,),
        topic="incursion",
        file_stem="incursion_room",
        template="Incursion room",
        indent=(24, 24),
        article=True,
        artwork=(1,),
        images=True,
    ),
    "map": Resource(
        "maps",
        "maps.MapsParser",
        (1,),
        topic="maps",
        template="Item",
        indent=(40, 40),
        article=True,
        artwork=(1,),
        images=True,
    ),
    "map-series": Resource("map series", games=(1,), formats=LUA, topic="map-series"),
    "atlas": Resource("atlas nodes", games=(1,), formats=LUA, topic="atlas-nodes", artwork=(1,)),
    "module": Resource(
        "Lua modules", formats=LUA, topic="modules", language=True, images=True, artwork=(1,)
    ),
    "artwork": Resource("missing artwork", formats=("png",), topic="artwork"),
    "data": Resource("game tables", games=(2,), formats=LUA, topic="data"),
    "todo": Resource("maintenance tasks", games=(2,), formats=(), topic="todos"),
}

# The map command exposes two additional Lua exports under --kind.
MAP_KINDS = {"map": "item", "map-series": "series", "atlas": "atlas"}
SERIES_TOPICS = MAP_KINDS.keys() - {"map-series"}
SELECTORS = {key: r for key, r in RESOURCES.items() if r.builder and key not in {"map", "unique"}}
_COMMON_LUA = {
    "ot": "OTStatsParser",
    "minimap": "MinimapIconsParser",
    "monster": "MonsterParser",
    "packs": "MonsterPackParser",
}
MODULES = {
    1: {
        **_COMMON_LUA,
        "bestiary": "BestiaryParser",
        "blight": "BlightParser",
        "crafting-bench": "CraftingBenchParser",
        "delve": "DelveParser",
        "harvest": "HarvestParser",
        "heist": "HeistParser",
        "pantheon": "PantheonParser",
        "synthesis": "SynthesisParser",
        "mercenaries": "MercenariesParser",
    },
    2: {
        **_COMMON_LUA,
        "keywords": "KeywordParser",
        "tags": "TagsParser",
        "gemtags": "GemTagsParser",
    },
}


def map_command(kind: str):
    action = {"item": "export_maps", "series": "export_map_series", "atlas": "export_atlas_nodes"}
    return RESOURCES["map"].command(1, action[kind])


def module_command(game: int, name: str):
    return _command(game, "lua", MODULES[game][name], "main")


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
    result = {}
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
