"""Client column adapters and the shared identity of a wiki data record."""

from dataclasses import dataclass, field

from PyPoE.export.catalog import RESOURCES
from PyPoE.export.options import BuilderOptions
from PyPoE.export.render import ExporterResult
from PyPoE.wiki.game_id import data_title
from PyPoE.wiki.lua_modules import LuaModules
from PyPoE.wiki.skill_fields import POE1_FIELDS, POE2_FIELDS, SkillColumns


@dataclass(frozen=True, slots=True)
class GameAdapter:
    game: int
    item_class: str
    flavour: str
    implicits: str
    visual: str
    buff_definition: str
    buff_stats: str
    binary_stats: str | None
    spawn_tags: str
    granted_effects: str
    skills: SkillColumns
    lua: LuaModules


POE1 = GameAdapter(
    game=1,
    lua=LuaModules(1, '"', multiline_lists=False),
    item_class="ItemClassesKey",
    flavour="FlavourTextKey",
    implicits="Implicit_ModsKeys",
    visual="ItemVisualIdentityKey",
    buff_definition="BuffDefinitionsKey",
    buff_stats="StatsKeys",
    binary_stats="Binary_StatsKeys",
    spawn_tags="SpawnWeight_TagsKeys",
    granted_effects="GrantedEffectsPerLevelKeys",
    skills=POE1_FIELDS,
)
POE2 = GameAdapter(
    game=2,
    lua=LuaModules(2, "'", multiline_lists=True, file_prefix="lua_module_"),
    item_class="ItemClass",
    flavour="FlavourText",
    implicits="Implicit_Mods",
    visual="ItemVisualIdentity",
    buff_definition="BuffDefinition",
    buff_stats="Stats",
    binary_stats=None,
    spawn_tags="SpawnWeight_Tags",
    granted_effects="GrantedEffectsPerLevel",
    skills=POE2_FIELDS,
)


@dataclass(slots=True)
class Record:
    """One projection, before serialization. Never use a translated label as its data ID."""

    kind: str
    key: str
    fields: dict[str, object] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)
    local_only: str = ""

    # Article titles may be localized or disambiguated independently of the client ID.
    title: str = ""
    file_label: str = ""
    alternatives: tuple[str, ...] = ()
    match_only: bool = False
    cleared: frozenset[str] = frozenset()

    def emit(self, pages: ExporterResult, adapter: GameAdapter, options: BuilderOptions) -> None:
        resource = RESOURCES[self.kind]
        namespace = resource.namespace
        stem = resource.file_stem or self.kind
        title = data_title(namespace, self.key) if namespace else self.title
        filename = self.file_label or (self.key if namespace else title)
        if self.kind in {"monster", "unique"}:
            filename = filename.replace("/", "_")
        suffix = " - unused" if self.local_only else ""
        pages.add_template(
            adapter.game,
            self.kind,
            self.fields,
            options,
            title=title,
            out_file=f"{stem}_{filename}{suffix}.txt",
            internal_name=self.key if self.kind in {"ascendancy", "map"} else None,
            alternatives=self.alternatives,
            match_only=self.match_only,
            cleared=self.cleared,
            local_only=self.local_only,
            hold=". ".join(self.issues),
        )
