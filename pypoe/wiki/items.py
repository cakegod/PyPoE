"""Shared joins, item variants and page naming for both wiki builders."""

import re
import warnings
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property, partial
from typing import (
    TYPE_CHECKING,
    ClassVar,
    Literal,
    Protocol,
    TypedDict,
    TypeGuard,
    Unpack,
    override,
)

from pypoe.export.context import wiki_reader
from pypoe.export.draft import ItemHelp
from pypoe.export.render import ExporterResult
from pypoe.game.constants.poe1 import GemStyles as Poe1GemStyles
from pypoe.game.constants.poe2 import GemStyles as Poe2GemStyles
from pypoe.game.formats.dat import DatRecord, IndexMap, IndexResult, RelationalReader
from pypoe.game.formats.identity import GameId, Language
from pypoe.game.formats.it import ITFile
from pypoe.game.storage.common import ParserError
from pypoe.game.storage.filesystem import MissingBundleError
from pypoe.support.diagnostics import Msg, console
from pypoe.support.options import validate_options

if TYPE_CHECKING:
    from PIL.Image import Image as PILImage

    from pypoe.export.options import BuilderOptions

from pypoe.wiki import item_fields
from pypoe.wiki.columns import Column, project
from pypoe.wiki.game_id import game_id
from pypoe.wiki.item_rules import DEFAULT, ItemRule
from pypoe.wiki.model import POE1, POE2, Record
from pypoe.wiki.numeric import OMITTED_ZERO
from pypoe.wiki.parser_base import WikiParser
from pypoe.wiki.selection import Row, TableSelection, filter_ids

type Fields = dict[str, object]
ROWID_PROGRESS_LIMIT = 100
type ComponentResult = bool | list[Fields]


class Component(Protocol):
    def __call__(
        self,
        parser: ItemBuilder,
        /,
        fields: Fields,
        item: Row,
        linked: Row | None = None,
    ) -> ComponentResult: ...


type ComponentFactory = Callable[..., Component]


def _is_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    return isinstance(value, Mapping)


def _is_object_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _is_object_sequence(value: object) -> TypeGuard[Sequence[object]]:
    return isinstance(value, (list, tuple))


def _row_value(row: object, key: str) -> object:
    if isinstance(row, DatRecord):
        return row.get(key)
    if isinstance(row, IndexResult):
        if len(row) != 1:
            return None
        return _row_value(row.only(), key)
    if _is_mapping(row):
        return row.get(key)
    return None


def _row_text(row: object, key: str) -> str:
    value = _row_value(row, key)
    return value if isinstance(value, str) else ""


def _opaque(value: object) -> object:
    return value


def _row_record(value: object) -> DatRecord | Mapping[str, object] | None:
    if isinstance(value, DatRecord) or _is_mapping(value):
        return value
    if isinstance(value, IndexResult) and len(value) == 1:
        return value.only()
    return None


def _row_records(value: object) -> list[object]:
    if isinstance(value, DatRecord) or _is_mapping(value):
        return [value]
    if isinstance(value, IndexResult):
        return list(value)
    if _is_object_list(value):
        return list(value)
    return []


def _row_strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if _is_mapping(value):
        return list(value)
    if _is_object_sequence(value):
        return [item for item in value if isinstance(item, str)]
    return []


def _row_id(row: object) -> int:
    if isinstance(row, DatRecord):
        return row.rowid
    direct = getattr(row, "rowid", None)
    if type(direct) is int:
        return direct
    value = _row_value(row, "rowid")
    return value if type(value) is int else 0


def _index_lookup(index: IndexMap, key: object) -> IndexResult | None:
    if isinstance(key, (int, float, str, bool, bytes, DatRecord, IndexResult)) or key is None:
        return index.get(key)
    return None


class _ComponentRequired(TypedDict):
    key: str
    single: bool


class _ComponentOptions(_ComponentRequired, total=False):
    source: str | None
    extra: Callable[..., object] | None
    missing: Literal["skip", "warn", "ignore"]


@dataclass(frozen=True, slots=True)
class _ComponentJoin:
    table: str
    columns: tuple[Column, ...]
    key: str
    single: bool
    source: str | None
    extension: Callable[..., object] | None
    missing: Literal["skip", "warn", "ignore"]

    def __call__(
        self,
        parser: ItemBuilder,
        fields: Fields,
        item: Row,
        linked: Row | None = None,
    ) -> ComponentResult:
        origin = item if linked is None else linked
        lookup = origin[self.source] if bool(self.source) else origin.rowid
        matches = self._resolve_matches(parser, lookup)
        if not bool(matches):
            return self._missing_match(parser, item)
        matched: object = self._single_match(matches, item) if self.single else _opaque(matches)
        if bool(self.columns):
            target = self._project_target(matched)
            if target is None:
                return self._apply_extra(parser, fields, item, matched)
            accept = parser.accept_item_value if parser.page_issues is not None else None
            fields.update(project(target, self.columns, accept=accept))
        return self._apply_extra(parser, fields, item, matched)

    def _resolve_matches(self, parser: ItemBuilder, lookup: object) -> IndexResult | None:
        try:
            return _index_lookup(parser.index_for(self.table, self.key), lookup)
        except FileNotFoundError, KeyError:
            if not self.single or self.missing != "warn":
                raise
            return None

    def _missing_match(self, parser: ItemBuilder, item: Row) -> ComponentResult:
        if self.missing != "ignore":
            if parser.page_issues is not None:
                parser.page_issues.append(f"No matching {self.table} record")
            if parser.page_issues is None or not self.single:
                warnings.warn(
                    f'Missing {self.table} info for "{_row_text(item, "Name")}"', stacklevel=2
                )
        return self.missing != "skip"

    def _single_match(self, matches: IndexResult, item: Row) -> object:
        found = _row_record(_opaque(matches))
        if found is not None:
            return found
        if len(matches) != 1:
            raw_id = _row_value(item, "Id")
            owner = raw_id if isinstance(raw_id, str) else str(getattr(item, "rowid", item))
            raise ValueError(f"Multiple {self.table} matches found for {owner}")
        return matches[0]

    @staticmethod
    def _project_target(
        matched: object,
    ) -> DatRecord | IndexResult | Mapping[str, object] | None:
        if isinstance(matched, (DatRecord, IndexResult)) or _is_mapping(matched):
            return matched
        rows = _row_records(matched)
        return _row_record(rows[0]) if bool(rows) else None

    def _apply_extra(
        self, parser: ItemBuilder, fields: Fields, item: Row, matched: object
    ) -> ComponentResult:
        return self.extension is None or self.extension(parser, fields, item, matched) is not False


def _component(table: str, *columns: Column, **options: Unpack[_ComponentOptions]) -> Component:
    """Join from the item (or the previous component) and project in declaration order.

    Returns:
        The computed value.
    """
    validate_options("_component", options, _ComponentOptions)
    key = options["key"]
    join = _ComponentJoin(
        table + ".dat64",
        tuple(columns),
        key,
        options["single"],
        options.get("source"),
        options.get("extra"),
        options.get("missing", "skip"),
    )

    def apply(
        parser: ItemBuilder,
        fields: Fields,
        item: Row,
        linked: Row | None = None,
    ) -> ComponentResult:
        return join(parser, fields, item, linked)

    return apply


poe1_component = partial(_component, key=POE1.base_item, single=False)
poe2_component = partial(_component, key=POE2.base_item, single=True)


class _EquipmentRequired(TypedDict):
    weapons: Sequence[str]
    level: Component
    attributes: Component
    buffs: Component
    buff_key: str
    defence: Sequence[Column]
    armour_class: str


class _EquipmentOptions(_EquipmentRequired, total=False):
    damage: Sequence[Column]
    inherent_skill: Component
    extra_shields: Sequence[str]
    extra_flasks: Sequence[str]


def _equipment_requirements(options: _EquipmentOptions) -> tuple[Component, ...]:
    requirements = (options["level"], options["attributes"])
    inherent = options.get("inherent_skill")
    if bool(inherent):
        return (inherent, *requirements)
    return requirements


def _equipment_groups(
    join: Callable[..., Component], options: _EquipmentOptions
) -> dict[str, tuple[Component, ...]]:
    requirements = _equipment_requirements(options)
    shields = ("Shield", *options.get("extra_shields", ()))
    flasks = ("LifeFlask", "ManaFlask", "UtilityFlask", *options.get("extra_flasks", ()))
    armour = (*requirements, join("ArmourTypes", *options["defence"]))
    flask = join("Flasks", *item_fields.flask(options["buff_key"]), extra=options["buffs"])
    charges = join("ComponentCharges", *item_fields.CHARGES, key="BaseItemTypesKey", source="Id")
    shield_group = (*armour, join("ShieldTypes", *item_fields.SHIELD))
    weapon_group = (
        *requirements,
        join("WeaponTypes", *options.get("damage", item_fields.WEAPON)),
    )
    return {
        **dict.fromkeys(
            ("Gloves", "Boots", "Body Armour", "Helmet", options["armour_class"]), armour
        ),
        **dict.fromkeys(shields, shield_group),
        **dict.fromkeys(options["weapons"], weapon_group),
        **dict.fromkeys(flasks, (options["level"], flask, charges)),
    }


def equipment(
    join: Callable[..., Component], **options: Unpack[_EquipmentOptions]
) -> dict[str, tuple[Component, ...]]:
    """Shields extend armour. Flasks require a level but not attributes or skills.

    Returns:
        The computed value."""
    validate_options("equipment", options, _EquipmentOptions)
    return _equipment_groups(join, options)


class ItemBuilder(TableSelection, WikiParser):
    """One path from native rows to item and gem drafts for both games."""

    _strict_items: ClassVar[bool] = True
    _description: Callable[[str], str] = staticmethod(str)
    _gem_classes: ClassVar[Collection[str]] = ()
    _PLACEHOLDER_IMAGES: ClassVar[Collection[str]] = ()
    _cls_map: ClassVar[Mapping[str, Sequence[Component]]] = {}
    _compact_gem: Callable[[Fields], Fields] | None = None

    def _get_icon_process(
        self, _fields: Fields, _item: Row, /
    ) -> Callable[[PILImage], PILImage] | None:
        raise NotImplementedError

    _rules: ClassVar[Mapping[str, ItemRule]] = {}

    num_processed: int = 0
    _parsed_args: BuilderOptions | None
    page_issues: list[str] | None = None
    _item_help: ItemHelp = ItemHelp()
    _source_numbers: dict[str, int] | None = None
    table_name: ClassVar[str] = "BaseItemTypes.dat64"

    def index_for(self, table_name: str, column: str) -> IndexMap:
        """Return a table index for component joins.

        Returns:
            The computed value."""
        return self._index_for(table_name, column)

    def accept_item_value(self, key: str, value: object) -> bool:
        """Accept a projected value while tracking zero and missing fields.

        Returns:
            The computed value."""
        return self._accept_item_value(key, value)

    @cached_property
    def _draft_names(self) -> Mapping[str, str]:
        return {}

    def _in_skip_list(self, item: object) -> bool:
        del item
        raise NotImplementedError(f"{type(self).__name__} must implement _in_skip_list")

    def _items_named(self, reader: RelationalReader, name: str) -> list[DatRecord]:
        table = reader[self.table_name]
        table.ensure_index("Name")
        return [item for item in table.index["Name"].get(name, ()) if not self._in_skip_list(item)]

    @override
    def by_filter(self, parsed_args: BuilderOptions) -> ExporterResult:
        rows = self.rr[self.table_name]
        if bool(parsed_args.re_name):
            match = re.compile(parsed_args.re_name).match
            rows = (
                row for row in rows if bool(isinstance(name := row["Name"], str) and match(name))
            )
        rows = filter_ids(rows, parsed_args.re_id)
        class_ids = self._parse_class_filter(parsed_args)
        if bool(class_ids):
            rows = (
                row
                for row in rows
                if isinstance(cls := row[self.schema.item_class], (DatRecord, IndexResult))
                and game_id(cls) in class_ids
            )
        return self.export(parsed_args, list(rows))

    def _parse_class_filter(self, parsed_args: BuilderOptions) -> set[GameId]:
        terms = parsed_args.item_class_id or parsed_args.item_class
        if not bool(terms):
            return set()
        column, flag = (
            ("Id", "--class-id") if bool(parsed_args.item_class_id) else ("Name", "--class")
        )
        index = self._index_for("ItemClasses.dat64", column)
        ids: set[GameId] = set()
        for term in terms:
            matches = index.get(term)
            if not bool(matches):
                raise ValueError(f"No matching item class for {flag} {term!r}.")
            # A display name can cover several IDs, e.g. PoE 2's Map Fragments.
            ids.update(game_id(row) for row in matches)
        return ids

    def _print_item_rowid(self, export_row_count: int, base_item_type: Row) -> None:
        print_granularity = 1 if export_row_count <= ROWID_PROGRESS_LIMIT else 500
        if self.num_processed % print_granularity == 0:
            console(
                f"Processing item with rowid {base_item_type.rowid}: {_row_text(base_item_type, 'Name')}"
            )
        self.num_processed += 1

    def _begin_item(self) -> None:
        self.page_issues = []
        self._item_help = ItemHelp()
        self._source_numbers = {}

    def _cleared(self, fields: Mapping[str, object]) -> frozenset[str]:
        source_numbers = self._source_numbers or {}
        return frozenset(
            key
            for key, value in source_numbers.items()
            if value == 0 and key in OMITTED_ZERO and key not in fields
        )

    def _accept_item_value(self, key: str, value: object) -> bool:
        # Only a successfully read zero can clear an existing wiki field.
        if self.page_issues is None or (key not in OMITTED_ZERO and key != "spirit"):
            return True
        # These DAT columns are integers, including durations before unit conversion.
        if type(value) is not int:
            self.page_issues.append(f"Missing client value for {key}")
            return False
        if value < 0 and key != "movement_speed":
            self.page_issues.append(f"Invalid client value for {key}: {value}")
            return False
        source_numbers = self._source_numbers
        if source_numbers is None:
            source_numbers = {}
            self._source_numbers = source_numbers
        if source_numbers.setdefault(key, value) != value:
            self.page_issues.append(f"Conflicting client values for {key}")
        return True

    @cached_property
    def english_reader(self) -> RelationalReader:
        if self.lang == "English":
            return self.rr
        return wiki_reader(self.file_system, self.specification, Language("English"))

    def _disambiguate(
        self, kind: str, fields: Fields, item: Row, reader: RelationalReader
    ) -> str | None:
        del kind, fields, item, reader
        raise NotImplementedError(f"{type(self).__name__} must implement _disambiguate")

    def _item_rule(self, item: Row, language: str) -> ItemRule:
        del language
        return self._rules.get(game_id(item), DEFAULT)

    def item_rule(self, item: Row, language: str) -> ItemRule:
        return self._item_rule(item, language)

    def definition(self, name: str, *, inherited: bool) -> ITFile | None:
        return self._definition(name, inherited=inherited)

    def process_base_item_type(self, item: Row, fields: Fields) -> ITFile | None:
        return self._process_base_item_type(item, fields)

    def item_variants(
        self,
        fields: Fields,
        item: Row,
        components: Sequence[Component],
        *,
        strict: bool = True,
    ) -> list[Fields]:
        return self._item_variants(fields, item, components, strict=strict)

    def visible(self, items: Sequence[Row], options: BuilderOptions) -> Sequence[Row]:
        return self._visible(items, options)

    def begin_item(self) -> None:
        self._begin_item()

    def cleared(self, fields: Mapping[str, object]) -> frozenset[str]:
        return self._cleared(fields)

    def type_gem(self, fields: Fields, item: Row, linked: Row | None = None) -> bool | list[Fields]:
        return self._type_gem(fields, item, linked)

    def inventory_icon_name(
        self,
        infobox: Fields,
        item: Row,
        class_id: str,
        page: str,
        parsed_args: BuilderOptions,
    ) -> str:
        return self._inventory_icon_name(infobox, item, class_id, page, parsed_args)

    def _process_name_conflicts(
        self, infobox: Fields, base_item_type: Row, language: str
    ) -> str | None:
        reader = self.rr if language == self.lang else self.english_reader
        item = reader[self.table_name][base_item_type.rowid]
        rule = self._item_rule(item, language)
        title = rule if language == "English" else DEFAULT
        name = infobox.get("name")
        if not isinstance(name, str):
            name = _row_text(item, "Name")
        if bool(title.page):
            name = infobox["inventory_icon"] = title.page
        if bool(title.name):
            name = infobox["name"] = title.name
        suffix = title.suffix
        if suffix is not None:
            name += suffix
            if bool(suffix) or self.game == 1:
                infobox["inventory_icon"] = name
        elif len(self._items_named(reader, name)) > 1:
            class_id = game_id(item[self.schema.item_class])
            resolved = self._disambiguate(class_id, infobox, item, reader)
            if resolved is None:
                console(
                    f'Unresolved ambiguous {class_id} item "{game_id(item)}" with name "{name}".',
                    msg=Msg.warning,
                )
                return None
            name = resolved
        if bool(rule.icon):
            infobox["inventory_icon"] = rule.icon
        return name

    def _inventory_icon_name(
        self,
        infobox: Fields,
        item: Row,
        class_id: str,
        page: str,
        parsed_args: BuilderOptions,
    ) -> str:
        """Set the wiki art fields and return the inventory icon's file stem.

        Returns:
            The computed value."""
        if self.lang != "English" and parsed_args.english_file_link:
            # Looking up an English image must not change the localized name or page.
            english: Fields = {}
            if bool("base_item_id" in infobox and (icon := infobox.get("inventory_icon"))):
                english["name"] = icon
            title = self._process_name_conflicts(english, item, "English")
            key = "card_art" if class_id == "DivinationCard" else "inventory_icon"
            infobox[key] = (
                _row_text(english, "inventory_icon")
                or title
                or _row_text(self.english_reader[self.table_name][item.rowid], "Name")
            )

        raw_icon = infobox.get("inventory_icon")
        name = raw_icon if bool(isinstance(raw_icon, str) and raw_icon) else page
        if ":" in name:
            name = name.replace(":", "")
            infobox["inventory_icon"] = name
        return name or page

    def _item_variants(
        self,
        fields: Fields,
        item: Row,
        components: Sequence[Component],
        *,
        strict: bool = True,
    ) -> list[Fields]:
        """Components can enrich one item, omit it or expand it into several variants.

        Returns:
            The computed value.

        Raises:
            MissingBundleError: Raised for invalid or unsupported input."""
        variants: list[Fields] = [fields]
        item_name = _row_text(item, "Name")
        for component in components:
            expanded: list[Fields] = []
            for variant in variants:
                try:
                    result = component(self, variant, item)
                except Exception as exc:
                    if strict:
                        raise
                    # A missing bundle is an incomplete source, not a bad item row.
                    if isinstance(exc, MissingBundleError):
                        raise MissingBundleError(f'Cannot export "{item_name}": {exc}') from exc
                    class_id = game_id(item[self.schema.item_class])
                    message = (
                        f'ITEM_ERROR name="{item_name}" id="{game_id(item)}" '
                        f'class="{class_id}": {type(exc).__name__}: {exc}'
                    )
                    console(message, msg=Msg.error)
                    result = False
                if result is False:
                    class_id = game_id(item[self.schema.item_class])
                    message = (
                        f'Required extra info for item "{item_name}" with class ID '
                        f'"{class_id}" not found. Skipping.'
                    )
                    console(message, msg=Msg.warning)
                    continue
                if result is True:
                    expanded.append(variant)
                else:
                    expanded.extend(result)
            variants = expanded
        return variants

    def _read_definition(self, name: str) -> ITFile | None:
        try:
            raw = self.file_system.get_file(name + ".it")
        except FileNotFoundError:
            return None
        definition = ITFile(parent_or_file_system=self.file_system)
        definition.read(raw)
        return definition

    def _definition(self, name: str, *, inherited: bool) -> ITFile | None:
        """Only the item-specific file itself is optional, not its dependencies.

        Returns:
            The computed value.

        Raises:
            KeyError: Raised for invalid or unsupported input.
            MissingBundleError: Raised for invalid or unsupported input.
            OSError: Raised for invalid or unsupported input.
            ParserError: Raised for invalid or unsupported input.
            UnicodeError: Raised for invalid or unsupported input."""
        try:
            if inherited:
                return self.data_context.it[name + ".it"]
            return self._read_definition(name)
        except MissingBundleError:
            raise
        except (OSError, KeyError, ParserError, UnicodeError) as exc:
            if self._strict_items or self.page_issues is None:
                raise
            self.page_issues.append(f"Incomplete item definition {name}.it: {exc}")
            return None

    _IGNORE_DROP_LEVEL_CLASSES: ClassVar[tuple[str, ...]] = ()
    _keywords: Callable[[str], str] = staticmethod(str)

    def _flavour_text(self, text: str) -> str:
        del text
        raise NotImplementedError(f"{type(self).__name__} must implement _flavour_text")

    def _client_text(self, key: object) -> str:
        if not isinstance(key, str):
            return ""
        entry = self.rr["ClientStrings.dat64"].index["Id"].get(key)
        record = _row_record(entry)
        return _row_text(record, "Text")

    def _process_base_item_type(self, item: Row, fields: Fields) -> ITFile | None:
        schema = self.schema
        metadata = game_id(item)
        kind = game_id(item[schema.item_class])
        fields.update(
            rarity_id="normal",
            name=_row_text(item, "Name"),
            class_id=kind,
            size_x=item["Width"],
            size_y=item["Height"],
        )
        flavour = _row_record(item[schema.flavour])
        if flavour is not None:
            fields["flavour_text"] = self._flavour_text(_row_text(flavour, "Text"))
        if kind not in self._IGNORE_DROP_LEVEL_CLASSES:
            fields["drop_level"] = item["DropLevel"]

        base = self._definition(_row_text(item, "InheritsFrom"), inherited=True)
        definition = self._definition(metadata, inherited=False)
        if definition is None:
            definition = base
        elif base is not None:
            definition.merge(base)

        sections: Mapping[str, object] = definition if definition is not None else {}
        mods = sections.get("Mods")
        if _is_mapping(mods) and "enable_rarity" in mods:
            fields["drop_rarities_ids"] = ", ".join(_row_strings(mods["enable_rarity"]))
        info = sections.get("Base")
        base_info: Mapping[str, object] = info if _is_mapping(info) else {}
        tags = [game_id(tag) for tag in _row_records(_row_value(item, "TagsKeys"))]
        fields["tags"] = ", ".join([*tags, *_row_strings(base_info.get("tag"))])
        fields["metadata_id"] = metadata
        stack = sections.get("Stack")
        stack_info: Mapping[str, object] = stack if _is_mapping(stack) else {}
        if bool(description := stack_info.get("function_text")):
            fields["description"] = self._description(self._client_text(description))
        if bool(help_text := base_info.get("description_text")):
            text = self._client_text(help_text)
            fields["help_text"] = self._keywords("<br>".join(text.splitlines()))

        for i, mod in enumerate(_row_records(_row_value(item, schema.implicits)), 1):
            fields[f"implicit{i}"] = game_id(mod)
        return definition

    def _type_gem(
        self, fields: Fields, item: Row, linked: Row | None = None
    ) -> bool | list[Fields]:
        del linked
        key = self.schema.base_item
        gems = self._index_for("SkillGems.dat64", key).get(item.rowid)
        if not bool(gems):
            return False
        if self.game == 1 and len(gems) != 1:
            raise ValueError(f"Multiple SkillGems rows for {game_id(item)}")

        variants: list[Fields] = []
        style = Poe2GemStyles.DEFAULT if self.game == POE2.game else Poe1GemStyles.DEFAULT
        for gem, effect in item_fields.gem_effects(gems, style, strict=self._strict_items):
            variant = fields.copy()
            if bool(gem["IsVaalVariant"]):
                variant["is_vaal_skill_gem"] = True
            if bool(vaal := gem["VaalVariant_" + key]):
                variant["vaal_variant_id"] = game_id(vaal)
            if self._gem_effect(variant, item, gem, effect):
                effect_name = _row_value(effect, "Name")
                if (
                    bool(effect_name)
                    and self.lang != "English"
                    and self.parsed_args.english_file_link
                ):
                    effect_row = self.english_reader["GemEffects.dat64"][_row_id(effect)]
                    variant["inventory_icon"] = _row_text(effect_row, "Name")
                variants.append(variant)
        return variants

    def _gem_effect(
        self, fields: Fields, item: Row, gem: DatRecord, effect: DatRecord | Mapping[str, object], /
    ) -> bool:
        del fields, item, gem, effect
        raise NotImplementedError(f"{type(self).__name__} must implement _gem_effect")

    def _visible(self, items: Sequence[Row], options: BuilderOptions) -> Sequence[Row]:
        del items, options
        raise NotImplementedError(f"{type(self).__name__} must implement _visible")

    def _components(self, kind: str, definition: ITFile | None) -> Sequence[Component]:
        del definition
        return self._cls_map.get(kind, ())

    @override
    def export(self, options: BuilderOptions, items: Sequence[Row], /) -> ExporterResult:
        self._parsed_args = options
        rows = list(self._visible(items, options))
        pages = ExporterResult()
        if not bool(rows):
            return pages
        self._image_init(options)
        self.num_processed = 0
        inventory = options.item_scope == "gems"
        for item in rows:
            name = _row_text(item, "Name")
            kind = game_id(item[self.schema.item_class])
            gem = kind in self._gem_classes
            if bool(self._compact_gem) and gem and options.format != "template":
                raise ValueError(
                    "PoE 2 gems export only as compact Item wikitext; omit --format lua"
                )
            if not bool(name):
                pages.skipped.append((game_id(item), "The client has no item name"))
                console(
                    f'ITEM_SKIP id="{game_id(item)}" class="{kind}": empty item name',
                    msg=Msg.warning,
                )
                continue
            if not inventory or options.debug:
                self._print_item_rowid(len(rows), item)

            self._begin_item()
            fields: Fields = {}
            try:
                definition = self._process_base_item_type(item, fields)
            except MissingBundleError as exc:
                raise MissingBundleError(f'Cannot export "{name}": {exc}') from exc
            components = self._components(kind, definition)
            variants = self._item_variants(
                fields, item, components, strict=self._strict_items or gem
            )
            reason = ". ".join(self.page_issues or ())
            if bool(reason):
                console(f"{name}: {reason}", msg=Msg.warning)
            if not bool(variants):
                reason = reason or f"Missing required {kind} data"
                pages.skipped.append((name, f"{reason} for {game_id(item)}"))
            for variant in variants:
                self._emit_item(pages, item, variant, kind, reason=reason)
        return pages

    def _emit_item(
        self,
        pages: ExporterResult,
        item: Row,
        fields: Fields,
        kind: str,
        *,
        reason: str,
    ) -> None:
        gem = kind in self._gem_classes
        options = self.parsed_args
        item_name = _row_text(item, "Name")
        inventory = bool(self._compact_gem) and options.item_scope == "gems"
        page_value = (
            _row_text(fields, "name")
            if inventory
            else self._process_name_conflicts(fields, item, self.lang)
        )
        page = page_value if isinstance(page_value, str) else None
        # Picker labels distinguish local files, never automatic wiki targets.
        label = page
        if not bool(label) and options.item_scope == "items":
            label = self._draft_names.get(game_id(item))
        if not bool(label):
            pages.skipped.append((item_name, f"No unambiguous draft name for {game_id(item)}"))
            return
        icon = self._inventory_icon_name(fields, item, kind, label, options)
        dds = None
        if bool(options.store_images or self._PLACEHOLDER_IMAGES):
            visual = _row_record(item[self.schema.visual])
            dds = _row_text(visual, "DDSFile")
            if dds in self._PLACEHOLDER_IMAGES:
                warnings.warn(
                    f'Item "{item_name}" has placeholder icon art. Skipping.', stacklevel=2
                )
                return
        rendered = self._compact_gem(fields) if bool(gem and self._compact_gem) else fields
        Record(
            "gem" if gem else "item",
            game_id(item),
            rendered,
            [reason] if bool(reason) else [],
            title=label,
            match_only=not bool(page),
            cleared=self._cleared(rendered),
            item_help=self._item_help,
        ).emit(pages, self.schema, options)
        if options.store_images:
            if not bool(dds):
                warnings.warn(f'Missing 2d art inventory icon for item "{item_name}"', stacklevel=2)
                return
            self._write_dds(
                data=self.file_system.get_file(dds),
                out_path=self._img_path / f"{icon} inventory icon.dds",
                parsed_args=options,
                process=self._get_icon_process(fields, item),
            )
