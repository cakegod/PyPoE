"""Client column adapters and the shared identity of a wiki data record."""

from dataclasses import dataclass, field
from types import MappingProxyType

from pypoe.export.catalog import RESOURCES
from pypoe.export.draft import Draft, ItemHelp, ItemKey
from pypoe.wiki import render
from pypoe.wiki.game_id import data_title
from pypoe.wiki.lua_modules import LuaModules
from pypoe.wiki.numeric import item_update
from pypoe.wiki.skill_fields import POE1_FIELDS, POE2_FIELDS, SkillColumns
lazy from pypoe.export.options import BuilderOptions
lazy from pypoe.export.result import ExporterResult


@dataclass(frozen=True, slots=True)
class GameAdapter:
    game: int
    base_item: str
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
    base_item="BaseItemTypesKey",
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
    base_item="BaseItemType",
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
    item_help: ItemHelp = field(default_factory=ItemHelp)

    def emit(self, pages: ExporterResult, adapter: GameAdapter, options: BuilderOptions) -> None:
        resource = RESOURCES[self.kind]
        namespace = resource.namespace
        stem = resource.file_stem or self.kind
        title = data_title(namespace, self.key) if bool(namespace) else self.title
        filename = self.file_label or (self.key if bool(namespace) else title)
        if self.kind in {"monster", "unique"}:
            filename = filename.replace("/", "_")
        suffix = " - unused" if bool(self.local_only) else ""
        fields = self.fields
        item_key = None
        issues = self.issues
        if self.kind == "item":
            try:
                numeric = item_update({}, fields, self.cleared, game=adapter.game)
                del numeric
            except ValueError as exc:
                issues = [*issues, str(exc)]
        try:
            if self.kind in {"item", "gem"}:
                item_key = ItemKey.from_export(fields, self.key)
            text = render.render(adapter.game, self.kind, fields, options.format)
        except (ValueError, LookupError, TypeError) as exc:
            pages.failures.append((title, f"{type(exc).__name__}: {exc}"))
            return

        identity = (
            self.key
            if self.kind in {"ascendancy", "map"}
            else (fields.get("id") or fields.get("metadata_id") or fields.get("skill_id"))
        )
        pages.append(
            Draft(
                resource.topic,
                title,
                text,
                key=item_key,
                game=adapter.game,
                internal_name=str(identity) if bool(identity) else None,
                out_file=f"{stem}_{filename}{suffix}.txt",
                alternatives=tuple(self.alternatives),
                match_only=self.match_only,
                cleared=self.cleared,
                item_help=self.item_help,
                item_class=str(fields.get("class_id") or "") if bool(item_key) else "",
                local_only=self.local_only,
                hold=". ".join(issues),
                fields=MappingProxyType(dict(fields))
                if self.kind in {"item", "gem", "map"}
                else None,
            )
        )
