"""Client column adapters and the shared identity of a wiki data record."""

from dataclasses import dataclass, field

from PyPoE.export.options import BuilderOptions
from PyPoE.export.render import ExporterResult
from PyPoE.wiki.game_id import data_title
from PyPoE.wiki.skill_fields import POE1_FIELDS, POE2_FIELDS, SkillColumns


@dataclass(frozen=True, slots=True)
class GameAdapter:
    game: int
    item_class: str
    flavour: str
    implicits: str
    visual: str
    buff_definition: str
    spawn_tags: str
    granted_effects: str
    skills: SkillColumns


POE1 = GameAdapter(
    game=1,
    item_class="ItemClassesKey",
    flavour="FlavourTextKey",
    implicits="Implicit_ModsKeys",
    visual="ItemVisualIdentityKey",
    buff_definition="BuffDefinitionsKey",
    spawn_tags="SpawnWeight_TagsKeys",
    granted_effects="GrantedEffectsPerLevelKeys",
    skills=POE1_FIELDS,
)
POE2 = GameAdapter(
    game=2,
    item_class="ItemClass",
    flavour="FlavourText",
    implicits="Implicit_Mods",
    visual="ItemVisualIdentity",
    buff_definition="BuffDefinition",
    spawn_tags="SpawnWeight_Tags",
    granted_effects="GrantedEffectsPerLevel",
    skills=POE2_FIELDS,
)


# Template names are not always the namespaces or the local file stems.
_NAMES = {
    "mod": ("Modifier", "mod"),
    "passive": ("Passive Skill", "passive_skill"),
    "skill": ("Skill", "skill"),
    "monster": ("Monster", "monster"),
    "area": ("Area", "area"),
}


@dataclass(slots=True)
class Record:
    """One projection, before serialization. Never use a translated label as its data ID."""

    kind: str
    key: str
    fields: dict[str, object] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)
    local_only: str = ""

    def emit(self, pages: ExporterResult, adapter: GameAdapter, options: BuilderOptions) -> None:
        namespace, stem = _NAMES[self.kind]
        filename = self.key.replace("/", "_") if self.kind == "monster" else self.key
        suffix = " - unused" if self.local_only else ""
        pages.add_template(
            adapter.game,
            self.kind,
            self.fields,
            options,
            title=data_title(namespace, self.key),
            out_file=f"{stem}_{filename}{suffix}.txt",
            local_only=self.local_only,
            hold=". ".join(self.issues),
        )
