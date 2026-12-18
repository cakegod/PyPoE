"""Shared joins, item variants and page naming for both wiki builders."""

from __future__ import annotations

import re
import warnings
from collections.abc import Callable, Collection, Mapping, Sequence
from functools import cached_property, partial
from typing import Literal, Protocol, TypeAlias

from PIL.Image import Image as PILImage

from PyPoE.export.context import wiki_reader
from PyPoE.export.draft import ItemHelp
from PyPoE.export.options import BuilderOptions
from PyPoE.export.render import ExporterResult
from PyPoE.game.formats.common import ParserError
from PyPoE.game.formats.dat import DatRecord, IndexResult, RelationalReader
from PyPoE.game.formats.identity import GameId, Language
from PyPoE.game.formats.it import ITFile
from PyPoE.game.storage.filesystem import MissingBundleError
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki import item_fields
from PyPoE.wiki.columns import Column, project
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.item_rules import DEFAULT, ItemRule
from PyPoE.wiki.model import POE1, POE2, Record
from PyPoE.wiki.numeric import OMITTED_ZERO
from PyPoE.wiki.parser_base import WikiParser
from PyPoE.wiki.selection import Row, TableSelection, filter_ids

Fields: TypeAlias = dict[str, object]
ComponentResult: TypeAlias = bool | list[Fields]


class Component(Protocol):
    def __call__(
        self,
        parser: ItemBuilder,
        fields: Fields,
        item: Row,
        linked: Row | None = None,
    ) -> ComponentResult: ...


ComponentFactory: TypeAlias = Callable[..., Component]


def _component(
    table: str,
    *columns: Column,
    key: str,
    single: bool,
    source: str | None = None,
    extra: Callable[[ItemBuilder, Fields, Row, object], object] | None = None,
    missing: Literal["skip", "warn", "ignore"] = "skip",
) -> Component:
    """Join from the item (or the previous component) and project in declaration order."""
    table += ".dat64"

    def apply(
        parser: ItemBuilder,
        fields: Fields,
        item: Row,
        linked: Row | None = None,
    ) -> ComponentResult:
        origin = item if linked is None else linked
        lookup = origin[source] if source else origin.rowid
        try:
            matches = parser._index_for(table, key).get(lookup)
        except (FileNotFoundError, KeyError):
            if not single or missing != "warn":
                raise
            matches = None
        if not matches:
            if missing != "ignore":
                if parser.page_issues is not None:
                    parser.page_issues.append(f"No matching {table} record")
                if parser.page_issues is None or not single:
                    warnings.warn(f'Missing {table} info for "{item["Name"]}"')
            return missing != "skip"

        if single and not isinstance(matches, DatRecord):
            if len(matches) != 1:
                msg = f"Multiple {table} matches found for {game_id(item)}"
                raise ValueError(msg)
            matches = matches[0]
        if columns:
            row = matches if isinstance(matches, (DatRecord, IndexResult)) else matches[0]
            accept = parser._accept_item_value if parser.page_issues is not None else None
            fields.update(project(row, columns, accept=accept))
        return extra is None or extra(parser, fields, item, matches) is not False

    return apply


poe1_component = partial(_component, key=POE1.base_item, single=False)
poe2_component = partial(_component, key=POE2.base_item, single=True)


def equipment(
    join: Callable[..., Component],
    *,
    weapons: Sequence[str],
    level: Component,
    attributes: Component,
    buffs: Component,
    buff_key: str,
    defence: Sequence[Column],
    armour_class: str,
    damage: Sequence[Column] = item_fields.WEAPON,
    inherent_skill: Component | None = None,
    extra_shields: Sequence[str] = (),
    extra_flasks: Sequence[str] = (),
) -> dict[str, tuple[Component, ...]]:
    """Shields extend armour. Flasks require a level but not attributes or skills."""
    requirements = (level, attributes)
    if inherent_skill:
        requirements = (inherent_skill, *requirements)
    shields = ("Shield", *extra_shields)
    flasks = ("LifeFlask", "ManaFlask", "UtilityFlask", *extra_flasks)
    armour = (*requirements, join("ArmourTypes", *defence))
    flask = join("Flasks", *item_fields.flask(buff_key), extra=buffs)
    charges = join("ComponentCharges", *item_fields.CHARGES, key="BaseItemTypesKey", source="Id")
    return {
        **dict.fromkeys(("Gloves", "Boots", "Body Armour", "Helmet", armour_class), armour),
        **dict.fromkeys(shields, (*armour, join("ShieldTypes", *item_fields.SHIELD))),
        **dict.fromkeys(weapons, (*requirements, join("WeaponTypes", *damage))),
        **dict.fromkeys(flasks, (level, flask, charges)),
    }


class ItemBuilder(TableSelection, WikiParser):
    """One path from native rows to item and gem drafts for both games."""

    _strict_items = True
    _description: Callable[[str], str] = staticmethod(str)
    _gem_classes: Collection[str]
    _PLACEHOLDER_IMAGES: Collection[str] = ()
    _cls_map: Mapping[str, Sequence[Callable]]
    _draft_names: Mapping[str, str] = {}
    _compact_gem: Callable[[Fields], Fields] | None = None

    def _get_icon_process(
        self, fields: Fields, item: Row, /
    ) -> Callable[[PILImage], PILImage] | None:
        raise NotImplementedError

    _rules: Mapping[str, ItemRule]

    num_processed: int
    page_issues: list[str] | None
    _item_help: ItemHelp
    _source_numbers: dict[str, int]
    table_name = "BaseItemTypes.dat64"

    def _in_skip_list(self, item: Row) -> bool:
        raise NotImplementedError

    def _items_named(self, reader: RelationalReader, name: str) -> list[DatRecord]:
        table = reader[self.table_name]
        table.ensure_index("Name")
        return [item for item in table.index["Name"].get(name, ()) if not self._in_skip_list(item)]

    def by_filter(self, parsed_args: BuilderOptions) -> ExporterResult:
        rows = self.rr[self.table_name]
        if parsed_args.re_name:
            match = re.compile(parsed_args.re_name).match
            rows = (row for row in rows if isinstance(name := row["Name"], str) and match(name))
        rows = filter_ids(rows, parsed_args.re_id)
        class_ids = self._parse_class_filter(parsed_args)
        if class_ids:
            rows = (
                row
                for row in rows
                if isinstance(cls := row[self.schema.item_class], (DatRecord, IndexResult))
                and game_id(cls) in class_ids
            )
        return self.export(parsed_args, list(rows))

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
                msg = f"No matching item class for {flag} {term!r}."
                raise ValueError(msg)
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
        self._item_help = ItemHelp()
        self._source_numbers: dict[str, int] = {}

    def _cleared(self, fields: Mapping[str, object]) -> frozenset[str]:
        return frozenset(
            key
            for key, value in self._source_numbers.items()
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
        if self._source_numbers.setdefault(key, value) != value:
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
        raise NotImplementedError

    def _item_rule(self, item: Row, language: str) -> ItemRule:
        return self._rules.get(game_id(item), DEFAULT)

    def _process_name_conflicts(
        self, infobox: Fields, base_item_type: Row, language: str
    ) -> str | None:
        reader = self.rr if language == self.lang else self.english_reader
        item = reader[self.table_name][base_item_type.rowid]
        rule = self._item_rule(item, language)
        title = rule if language == "English" else DEFAULT
        name = infobox.get("name")
        if not isinstance(name, str):
            raw_name = item["Name"]
            name = raw_name if isinstance(raw_name, str) else str(raw_name)
        if title.page:
            name = infobox["inventory_icon"] = title.page
        if title.name:
            name = infobox["name"] = title.name
        suffix = title.suffix
        if suffix is not None:
            name += suffix
            if suffix or self.game == 1:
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
        if rule.icon:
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
        """Set the wiki art fields and return the inventory icon's file stem."""
        if self.lang != "English" and parsed_args.english_file_link:
            # Looking up an English image must not change the localized name or page.
            english = {}
            if "base_item_id" in infobox and (icon := infobox.get("inventory_icon")):
                english["name"] = icon
            title = self._process_name_conflicts(english, item, "English")
            key = "card_art" if class_id == "DivinationCard" else "inventory_icon"
            infobox[key] = (
                english.get("inventory_icon")
                or title
                or self.english_reader[self.table_name][item.rowid]["Name"]
            )

        raw_icon = infobox.get("inventory_icon")
        name = raw_icon if isinstance(raw_icon, str) and raw_icon else page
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
                        msg = f'Cannot export "{item["Name"]}": {exc}'
                        raise MissingBundleError(msg) from exc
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

    def _definition(self, name: str, *, inherited: bool) -> ITFile | None:
        """Only the item-specific file itself is optional, not its dependencies."""
        try:
            if inherited:
                return self.data_context.it[name + ".it"]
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

    def _process_base_item_type(self, item: Row, fields: Fields) -> ITFile | None:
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

    def _type_gem(self, fields: Fields, item: Row) -> bool | list[Fields]:
        key = self.schema.base_item
        gems = self._index_for("SkillGems.dat64", key).get(item.rowid)
        if not gems:
            return False
        if self.game == 1 and len(gems) != 1:
            msg = f"Multiple SkillGems rows for {game_id(item)}"
            raise ValueError(msg)

        variants = []
        style = self._constants.GEM_STYLES.DEFAULT
        for gem, effect in item_fields.gem_effects(gems, style, strict=self._strict_items):
            variant = fields.copy()
            if gem["IsVaalVariant"]:
                variant["is_vaal_skill_gem"] = True
            if vaal := gem["VaalVariant_" + key]:
                variant["vaal_variant_id"] = game_id(vaal)
            if self._gem_effect(variant, item, gem, effect):
                if effect["Name"] and self.lang != "English" and self.parsed_args.english_file_link:
                    variant["inventory_icon"] = self.english_reader["GemEffects.dat64"][
                        effect.rowid
                    ]["Name"]
                variants.append(variant)
        return variants

    def _gem_effect(self, fields: Fields, item: Row, gem: DatRecord, effect: DatRecord, /) -> bool:
        raise NotImplementedError

    def _visible(self, items: Sequence[Row], options: BuilderOptions) -> Sequence[Row]:
        raise NotImplementedError

    def _components(self, kind: str, definition: ITFile | None) -> Sequence[Component]:
        return self._cls_map.get(kind, ())

    def export(self, options: BuilderOptions, items: Sequence[Row], /) -> ExporterResult:
        self.parsed_args = options
        rows = list(self._visible(items, options))
        pages = ExporterResult()
        if not rows:
            return pages
        self._image_init(options)
        self.num_processed = 0
        inventory = options.item_scope == "gems"
        for item in rows:
            name = item["Name"]
            kind = game_id(item[self.schema.item_class])
            gem = kind in self._gem_classes
            if self._compact_gem and gem and options.format != "template":
                msg = "PoE 2 gems export only as compact Item wikitext; omit --format lua"
                raise ValueError(msg)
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
            fields = {}
            try:
                definition = self._process_base_item_type(item, fields)
            except MissingBundleError as exc:
                msg = f'Cannot export "{name}": {exc}'
                raise MissingBundleError(msg) from exc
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

    def _emit_item(
        self,
        pages: ExporterResult,
        item: Row,
        fields: Fields,
        kind: str,
        gem: bool,
        reason: str,
    ) -> None:
        options = self.parsed_args
        inventory = self._compact_gem and options.item_scope == "gems"
        page = (
            fields["name"] if inventory else self._process_name_conflicts(fields, item, self.lang)
        )
        # Picker labels distinguish local files, never automatic wiki targets.
        label = page
        if not label and options.item_scope == "items":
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
        rendered = self._compact_gem(fields) if gem and self._compact_gem else fields
        Record(
            "gem" if gem else "item",
            game_id(item),
            rendered,
            [reason] if reason else [],
            title=label,
            match_only=not page,
            cleared=self._cleared(rendered),
            item_help=self._item_help,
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
