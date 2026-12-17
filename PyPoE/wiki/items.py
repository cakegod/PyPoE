"""Shared joins, item variants and page naming for both wiki builders."""

import warnings
from collections import OrderedDict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Literal

from PyPoE.export.context import wiki_reader
from PyPoE.export.options import BuilderOptions
from PyPoE.export.render import ExporterResult
from PyPoE.game.formats.common import ParserError
from PyPoE.game.formats.dat import DatRecord, IndexResult, RelationalReader
from PyPoE.game.formats.identity import GameId, Language
from PyPoE.game.formats.it import ITFile
from PyPoE.game.storage.filesystem import MissingBundleError
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki import item_fields
from PyPoE.wiki.columns import ColumnMap, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.model import Record
from PyPoE.wiki.numeric import OMITTED_ZERO
from PyPoE.wiki.parser_base import WikiParser
from PyPoE.wiki.selection import ColumnPattern, ItemExclusions, Row, TableSelection


def numbered_items(prefix: str, numbers: Iterable[int]) -> Iterable[str]:
    """Expand only the listed members of a numbered client item family."""
    return (f"Metadata/Items/{prefix}{number}" for number in numbers)


def named_items(prefix: str, members: str) -> Iterable[str]:
    """Build exact client IDs for the whitespace-separated members of one item family."""
    return (f"Metadata/Items/{prefix}{member}" for member in members.split())


def heist_test_items() -> Iterable[str]:
    return named_items("Heist/HeistEquipment", "ToolTest WeaponTest UtilityTest RewardTest")


# Both games exclude these legacy fragments from item exports.
LEGACY_MAP_FRAGMENTS = (
    *numbered_items("MapFragments/VaalFragment1_", range(1, 5)),
    *numbered_items("MapFragments/VaalFragment2_", range(1, 5)),
    *numbered_items("MapFragments/ProphecyFragment", range(1, 5)),
    *numbered_items("MapFragments/ShaperFragment", range(1, 5)),
    "Metadata/Items/MapFragments/FragmentPantheonFlask",
    "Metadata/Items/MapFragments/BreachFragmentFire",
    "Metadata/Items/MapFragments/BreachFragmentCold",
    "Metadata/Items/MapFragments/BreachFragmentLightning",
    "Metadata/Items/MapFragments/BreachFragmentPhysical",
    "Metadata/Items/MapFragments/BreachFragmentChaos",
    "Metadata/Items/Labyrinth/OfferingToTheGoddess",
)


@dataclass(frozen=True, slots=True)
class ItemTables:
    """The game's default foreign key and expected cardinality of an item join."""

    foreign_key: str
    single: bool

    def component(
        self,
        table: str,
        columns: ColumnMap = (),
        *,
        key: str | None = None,
        source: str | None = None,
        extra: Callable[..., object] | None = None,
        missing: Literal["skip", "warn", "ignore"] = "skip",
    ):
        index = key or self.foreign_key

        def apply(parser, fields, item, linked=None):
            origin = linked if linked is not None else item
            lookup = origin[source] if source else origin.rowid
            try:
                matches = parser._index_for(table, index).get(lookup)
            except (FileNotFoundError, KeyError):
                if not self.single or missing != "warn":
                    raise
                matches = None
            if not matches:
                if missing != "ignore":
                    if (issues := getattr(parser, "page_issues", None)) is not None:
                        issues.append(f"No matching {table} record")
                    if issues is None or not self.single:
                        warnings.warn(f'Missing {table} info for "{item["Name"]}"')
                return missing != "skip"

            if self.single and not isinstance(matches, DatRecord):
                if len(matches) != 1:
                    raise ValueError(f"Multiple {table} matches found for {game_id(item)}")
                matches = matches[0]
            # PoE 1 callbacks may need the complete group of related records.
            row = matches if isinstance(matches, (DatRecord, IndexResult)) else matches[0]
            fields.update(parser._item_columns(row, columns))
            if extra:
                extra(parser, fields, item, matches)
            return True

        return apply


poe1_component = ItemTables("BaseItemTypesKey", single=False).component
poe2_component = ItemTables("BaseItemType", single=True).component


def equipment(
    join,
    *,
    weapons,
    level,
    attributes,
    buffs,
    buff_key,
    defence,
    armour_class,
    damage=item_fields.WEAPON,
    inherent_skill=None,
    extra_shields=(),
    extra_flasks=(),
):
    """Shields extend armour. Flasks require a level but not attributes or skills."""
    requirements = (level, attributes)
    if inherent_skill:
        requirements = (inherent_skill, *requirements)
    shields = ("Shield", *extra_shields)
    flasks = ("LifeFlask", "ManaFlask", "UtilityFlask", *extra_flasks)
    armour = (*requirements, join("ArmourTypes.dat64", defence))
    flask = join("Flasks.dat64", item_fields.flask(buff_key), extra=buffs)
    charges = join(
        "ComponentCharges.dat64", item_fields.CHARGES, key="BaseItemTypesKey", source="Id"
    )
    return {
        **dict.fromkeys(("Gloves", "Boots", "Body Armour", "Helmet", armour_class), armour),
        **dict.fromkeys(shields, (*armour, join("ShieldTypes.dat64", item_fields.SHIELD))),
        **dict.fromkeys(weapons, (*requirements, join("WeaponTypes.dat64", damage))),
        **dict.fromkeys(flasks, (level, flask, charges)),
    }


@dataclass(frozen=True, slots=True)
class ItemTitles:
    """Explicit page, display name and icon choices are independent."""

    suffixes: Mapping[str, Mapping[str, str]]
    pages: Mapping[str, Mapping[str, str]] = field(default_factory=dict)
    names: Mapping[str, Mapping[str, str]] = field(default_factory=dict)
    icons: Mapping[str, str] = field(default_factory=dict)
    empty_suffix_sets_icon: bool = False


class ItemBuilder(TableSelection, WikiParser):
    """One path from native rows to item and gem drafts for both games."""

    _strict_items = True
    _compact_inventory = False
    _description: Callable[[str], str] = staticmethod(str)
    _gem_classes: Collection[str]
    _inventory_classes: Collection[str] = ()
    _PLACEHOLDER_IMAGES: Collection[str] = ()
    _cls_map: Mapping[str, Sequence[Callable]]
    _draft_names: Mapping[str, str] = {}
    _compact_gem: Callable = staticmethod(lambda fields: fields)
    _get_icon_process: Callable
    _titles: ItemTitles
    _conflict_resolver_map: Mapping[str, Callable[..., str | None]]

    num_processed: int
    table_name = "BaseItemTypes.dat64"
    _exclusions: ItemExclusions

    def _in_skip_list(self, item: Row) -> bool:
        return bool(item) and self._exclusions.matches(
            game_id(item), game_id(item[self.schema.item_class])
        )

    def _items_named(self, reader: RelationalReader, name: str) -> list[DatRecord]:
        table = reader[self.table_name]
        table.ensure_index("Name")
        return [item for item in table.index["Name"].get(name, ()) if not self._in_skip_list(item)]

    def by_filter(self, parsed_args: BuilderOptions) -> ExporterResult:
        name = ColumnPattern.compile("Name", parsed_args.re_name)
        id_pattern = ColumnPattern.compile("Id", parsed_args.re_id)
        class_ids = self._parse_class_filter(parsed_args)
        items = [
            row
            for row in self.rr[self.table_name].table_data
            if (name is None or name.matches(row))
            and (id_pattern is None or id_pattern.matches(row))
            and (
                not class_ids
                or (
                    isinstance(cls := row[self.schema.item_class], (DatRecord, IndexResult))
                    and game_id(cls) in class_ids
                )
            )
        ]
        return self.export(parsed_args, items)

    def _parse_class_filter(self, parsed_args: BuilderOptions) -> set[GameId]:
        terms = parsed_args.item_class_id or parsed_args.item_class
        if not terms:
            return set()
        column, flag = ("Id", "--class-id") if parsed_args.item_class_id else ("Name", "--class")
        index = self._index_for("ItemClasses.dat64", column)
        ids: set[GameId] = set()
        for term in terms:
            matches = index.get(term)
            if not matches:
                raise ValueError(f"No matching item class for {flag} {term!r}.")
            # A display name can cover several IDs, e.g. PoE 2's Map Fragments.
            ids.update(game_id(row) for row in matches)
        return ids

    def _print_item_rowid(self, export_row_count: int, base_item_type: Row) -> None:
        print_granularity = 1 if export_row_count <= 100 else 500
        if self.num_processed % print_granularity == 0:
            console(f"Processing item with rowid {base_item_type.rowid}: {base_item_type['Name']}")
        self.num_processed += 1

    def _begin_item(self) -> None:
        self.page_issues = []
        self._source_numbers: dict[str, int | float] = {}

    def _cleared(self, fields: Mapping[str, object]) -> frozenset[str]:
        return frozenset(
            key
            for key, value in self._source_numbers.items()
            if value == 0 and key in OMITTED_ZERO and key not in fields
        )

    def _item_columns(self, row, columns: ColumnMap) -> dict[str, object]:
        if self.page_issues is None:
            return project(row, columns)
        # The template deliberately omits zeros. Keep their source evidence
        # separate so an absent column or an unmatched join can never clear data.
        usable = []
        for column in columns:
            key = column.target
            if key in OMITTED_ZERO or key == "spirit":
                try:
                    value = row[column.source]
                except KeyError:
                    names = row.keys()
                    if column.source in names:
                        raise
                    value = None
                if isinstance(value, bool) or not isinstance(value, int | float):
                    if key in {"spirit", "crafting_mod_level_min", "crafting_item_level_max"}:
                        self.page_issues.append(f"Missing client value for {key}")
                    continue
                if self._source_numbers.setdefault(key, value) != value:
                    self.page_issues.append(f"Conflicting client values for {key}")
            usable.append(column)
        return project(row, tuple(usable))

    @cached_property
    def english_reader(self) -> RelationalReader:
        if self.lang == "English":
            return self.rr
        return wiki_reader(self.file_system, self.specification, Language("English"))

    def _process_name_conflicts(self, infobox, base_item_type, language):
        reader = self.rr if language == self.lang else self.english_reader
        item = reader[self.table_name][base_item_type.rowid]
        metadata_id = game_id(item)
        titles = self._titles
        name = infobox.get("name", item["Name"])
        page = titles.pages.get(language, {}).get(metadata_id)
        display = titles.names.get(language, {}).get(metadata_id)
        suffix = titles.suffixes.get(language, {}).get(metadata_id)
        if page is not None:
            name = infobox["inventory_icon"] = page
        if display is not None:
            name = infobox["name"] = display
        if suffix is not None:
            name += suffix
            if suffix or titles.empty_suffix_sets_icon:
                infobox["inventory_icon"] = name
        elif len(self._items_named(reader, name)) > 1:
            class_id = game_id(item[self.schema.item_class])
            resolver = self._conflict_resolver_map.get(class_id)
            title = resolver(self, infobox, item, reader, language) if resolver else None
            if title is None:
                console(
                    f'Unresolved ambiguous item "{metadata_id}" with name "{name}".',
                    msg=Msg.warning,
                )
                if not resolver:
                    console(
                        f'No name conflict handler defined for item class ID "{class_id}"',
                        msg=Msg.warning,
                    )
                return None
            console(
                f'Name conflict resolved for item "{metadata_id}" with name "{name}": "{title}"',
                msg=Msg.warning,
            )
            name = title
        if metadata_id in titles.icons:
            infobox["inventory_icon"] = titles.icons[metadata_id]
        return name

    def _inventory_icon_name(self, infobox, item, class_id, page, parsed_args):
        """Set the wiki art fields and return the inventory icon's file stem."""
        if self.lang != "English" and parsed_args.english_file_link:
            icon = self._process_name_conflicts(infobox, item, "English")
            key = "card_art" if class_id == "DivinationCard" else "inventory_icon"
            infobox[key] = icon or self.english_reader[self.table_name][item.rowid]["Name"]

        name = infobox.get("inventory_icon") or page
        if ":" in name:
            name = name.replace(":", "")
            infobox["inventory_icon"] = name
        return name or page

    def _item_variants(self, fields, item, components, *, strict=True):
        """Components can enrich one item, omit it or expand it into several variants."""
        variants = [fields]
        for component in components:
            expanded = []
            for variant in variants:
                try:
                    result = component(self, variant, item)
                except Exception as exc:
                    if strict:
                        raise
                    # A missing bundle is an incomplete source, not a bad item row.
                    if isinstance(exc, MissingBundleError):
                        raise MissingBundleError(f'Cannot export "{item["Name"]}": {exc}') from exc
                    console(
                        f'ITEM_ERROR name="{item["Name"]}" id="{game_id(item)}" class="{game_id(item[self.schema.item_class])}": '
                        f"{type(exc).__name__}: {exc}",
                        msg=Msg.error,
                    )
                    result = False
                if result is False:
                    console(
                        f'Required extra info for item "{item["Name"]}" with class ID '
                        f'"{game_id(item[self.schema.item_class])}" not found. Skipping.',
                        msg=Msg.warning,
                    )
                    continue
                if result is True:
                    expanded.append(variant)
                else:
                    expanded.extend(result)
            variants = expanded
        return variants

    @cached_property
    def _base_it_by_inherits(self) -> dict[str, ITFile]:
        return {}

    def _load_base_it(self, inherits: str):
        """Read one base .it file per run and reuse it for later items."""
        cache = self._base_it_by_inherits
        if inherits in cache:
            return cache[inherits]

        base = ITFile(parent_or_file_system=self.file_system)
        base.read(self.file_system.get_file(inherits + ".it"))
        cache[inherits] = base
        return base

    def _definition(self, name: str, *, inherited: bool) -> ITFile | None:
        """Only the item-specific file itself is optional, not its dependencies."""
        try:
            if inherited:
                return self._load_base_it(name)
            try:
                raw = self.file_system.get_file(name + ".it")
            except FileNotFoundError:
                return None
            definition = ITFile(parent_or_file_system=self.file_system)
            definition.read(raw)
            return definition
        except MissingBundleError:
            raise
        except (OSError, KeyError, ParserError, UnicodeError) as exc:
            if self._strict_items or self.page_issues is None:
                raise
            self.page_issues.append(f"Incomplete item definition {name}.it: {exc}")
            return None

    _IGNORE_DROP_LEVEL_CLASSES: tuple[str, ...]
    _keywords: Callable[[str], str]

    def _flavour_text(self, text: str) -> str:
        raise NotImplementedError

    def _process_base_item_type(self, item, fields):
        schema = self.schema
        metadata = game_id(item)
        kind = game_id(item[schema.item_class])
        fields.update(
            rarity_id="normal",
            name=item["Name"],
            class_id=kind,
            size_x=item["Width"],
            size_y=item["Height"],
        )
        if flavour := item[schema.flavour]:
            fields["flavour_text"] = self._flavour_text(flavour["Text"])
        if kind not in self._IGNORE_DROP_LEVEL_CLASSES:
            fields["drop_level"] = item["DropLevel"]

        base = self._definition(item["InheritsFrom"], inherited=True)
        definition = self._definition(metadata, inherited=False)
        if definition is None:
            definition = base
        elif base is not None:
            definition.merge(base)

        sections = definition or {}
        mods = sections.get("Mods", {})
        if "enable_rarity" in mods:
            fields["drop_rarities_ids"] = ", ".join(mods["enable_rarity"])
        info = sections.get("Base", {})
        tags = [game_id(tag) for tag in item["TagsKeys"]]
        fields["tags"] = ", ".join([*tags, *info.get("tag", ())])
        fields["metadata_id"] = metadata
        if description := sections.get("Stack", {}).get("function_text"):
            text = self.rr["ClientStrings.dat64"].index["Id"][description]["Text"]
            fields["description"] = self._description(text)
        if help_text := info.get("description_text"):
            text = self.rr["ClientStrings.dat64"].index["Id"][help_text]["Text"]
            fields["help_text"] = self._keywords("<br>".join(text.splitlines()))

        for i, mod in enumerate(item[schema.implicits], 1):
            fields[f"implicit{i}"] = game_id(mod)
        return definition

    def _visible(self, items, options):
        raise NotImplementedError

    def _components(self, kind, definition):
        return self._cls_map.get(kind, ())

    def export(self, options: BuilderOptions, items: Sequence[Row], /) -> ExporterResult:
        self.parsed_args = options
        rows = list(self._visible(items, options))
        pages = ExporterResult()
        if not rows:
            return pages
        self._image_init(options)
        self.num_processed = 0
        inventory = options.gem_inventory
        for item in rows:
            name = item["Name"]
            kind = game_id(item[self.schema.item_class])
            gem = kind in self._gem_classes or (inventory and kind in self._inventory_classes)
            if self._compact_inventory and gem and options.format != "template":
                raise ValueError(
                    "PoE 2 gems export only as compact Item wikitext; omit --format lua"
                )
            if not name:
                pages.skipped.append((game_id(item), "The client has no item name"))
                console(
                    f'ITEM_SKIP id="{game_id(item)}" class="{kind}": empty item name',
                    msg=Msg.warning,
                )
                continue
            if not inventory or options.debug:
                self._print_item_rowid(len(rows), item)

            self._begin_item()
            fields = OrderedDict()
            try:
                definition = self._process_base_item_type(item, fields)
            except MissingBundleError as exc:
                raise MissingBundleError(f'Cannot export "{name}": {exc}') from exc
            components = self._components(kind, definition)
            variants = self._item_variants(
                fields, item, components, strict=self._strict_items or gem
            )
            reason = ". ".join(self.page_issues or ())
            if reason:
                console(f"{name}: {reason}", msg=Msg.warning)
            if not variants:
                reason = reason or f"Missing required {kind} data"
                pages.skipped.append((name, f"{reason} for {game_id(item)}"))
            for variant in variants:
                self._emit_item(pages, item, variant, kind, gem, reason)
        return pages

    def _emit_item(self, pages, item, fields, kind, gem, reason):
        options = self.parsed_args
        inventory = self._compact_inventory and options.gem_inventory
        page = (
            fields["name"] if inventory else self._process_name_conflicts(fields, item, self.lang)
        )
        # Picker labels distinguish local files, never automatic wiki targets.
        label = page
        if not label and options.exclude_gems:
            label = self._draft_names.get(game_id(item))
        if not label:
            pages.skipped.append((item["Name"], f"No unambiguous draft name for {game_id(item)}"))
            return
        icon = self._inventory_icon_name(fields, item, kind, label, options)
        dds = None
        if options.store_images or self._PLACEHOLDER_IMAGES:
            dds = item[self.schema.visual]["DDSFile"]
            if dds in self._PLACEHOLDER_IMAGES:
                warnings.warn(f'Item "{item["Name"]}" has placeholder icon art. Skipping.')
                return
        alternatives = ()
        if fields.get("cosmetic_type") == "Armour Skin" and "Armour" not in label:
            alternatives = (label + " Armour",)
        rendered = self._compact_gem(fields) if gem else fields
        Record(
            "gem" if gem else "item",
            game_id(item),
            rendered,
            [reason],
            title=label,
            alternatives=alternatives,
            match_only=not page,
            cleared=self._cleared(rendered),
        ).emit(pages, self.schema, options)
        if options.store_images:
            if not dds:
                warnings.warn(f'Missing 2d art inventory icon for item "{item["Name"]}"')
                return
            self._write_dds(
                data=self.file_system.get_file(dds),
                out_path=self._img_path / f"{icon} inventory icon.dds",
                parsed_args=options,
                process=self._get_icon_process(fields, item),
            )
