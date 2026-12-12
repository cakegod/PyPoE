"""Item selection and joins shared by the two game schemas."""

import re
import warnings
from collections.abc import Callable

from PyPoE.cli.core import console
from PyPoE.cli.exporter.wiki_common.columns import Column, project


def item_table(
    table: str,
    columns: tuple[Column, ...] = (),
    *,
    key: str | None = None,
    source: str | None = None,
    enrich: Callable | None = None,
    optional: bool = False,
    warn: bool = True,
):
    """Join one table to the base item, then apply its fields and any custom rule."""

    def apply(parser, infobox, base_item_type, extended_type=None):
        row = base_item_type
        if table != "BaseItemTypes.dat64":
            reference = extended_type or base_item_type
            value = reference[source] if source else reference
            matches = parser.rr[table].lookup(key or parser.base_item_key, value)
            if not matches:
                if warn:
                    warnings.warn(f'Missing {table} info for "{base_item_type["Name"]}"')
                return optional
            row = matches.only()
        infobox.update(project(row, columns))
        if enrich:
            enrich(parser, infobox, base_item_type, row)
        return True

    return apply


class ItemSelection:
    """Select base items before running the game's item-specific export rules."""

    base_item_key: str
    item_class_key: str
    table = "BaseItemTypes.dat64"

    def _in_skip_list(self, item):
        if not item:
            return False
        item_id = item["Id"]
        item_class = item[self.item_class_key]["Id"]
        return (
            item_class in self._EXCLUDE_CLASSES
            or item_id in self._SKIP_ITEMS_BY_ID
            or any(
                re.search(pattern, item_id, re.IGNORECASE)
                for pattern in self._ITEM_SKIP_PATTERNS.get(item_class, ())
            )
        )

    def by_rowid(self, args):
        return self._export(args, self.rr[self.table][args.start : args.end])

    def by_id(self, args):
        return self._export(args, self._column_index_filter(self.table, "Id", args.id))

    def by_name(self, args):
        return self._export(args, self._column_index_filter(self.table, "Name", args.name))

    def by_filter(self, args):
        name = re.compile(args.re_name) if args.re_name else None
        metadata = re.compile(args.re_id) if args.re_id else None
        classes = set(args.item_class_id or ())
        if args.item_class and not classes:
            index = self.rr["ItemClasses.dat64"].index_for("Name")
            classes = {index[label][0]["Id"] for label in args.item_class}
        items = [
            item
            for item in self.rr[self.table]
            if (not name or name.match(item["Name"]))
            and (not metadata or metadata.match(item["Id"]))
            and (not classes or item[self.item_class_key]["Id"] in classes)
        ]
        return self._export(args, items)

    def _print_item_rowid(self, export_row_count, base_item_type):
        if export_row_count <= 100 or self.num_processed % 500 == 0:
            console(f"Processing item with rowid {base_item_type.rowid}: {base_item_type['Name']}")
        self.num_processed += 1
