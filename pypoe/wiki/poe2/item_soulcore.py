"""Soul-core and augment components for the PoE 2 item parser."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pypoe.export.draft import ItemHelp
from pypoe.wiki.columns import Column, positive
from pypoe.wiki.game_id import game_id
from pypoe.wiki.items import Component, poe2_component
from pypoe.wiki.poe2 import parser
from pypoe.wiki.poe2.item_constants import OPTIONAL_SOULCORE_CURRENCY
from pypoe.wiki.poe2.item_currency import ItemCurrencyMixin
from pypoe.wiki.poe2.item_rows import (
    RowLike,
    as_list,
    as_record,
    augment_limit,
    base_item_id,
    index_get,
    item_conditions,
    lookup,
    record,
    records,
    required_record,
    row_values,
    soulcore_type_id,
    soulcore_type_name,
    stat_values_from,
    text,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from pypoe.wiki.selection import Row


class ItemSoulcoreMixin(ItemCurrencyMixin):
    """Soul-core components for the item parser."""

    _item_help: ItemHelp

    def _augment_lines(self, links: Sequence[RowLike], amounts: Iterable[object]) -> list[str]:
        ids = [str(game_id(stat)) for stat in links]
        values = stat_values_from(amounts)
        if len(ids) != len(values) or len(set(ids)) != len(ids):
            self._item_issue("Augment stat IDs and values have different lengths or duplicate IDs")
            return []
        dictionary = self.tc["stat_descriptions.csd"]
        # A suffix increases both the suffix cap and the overall cap by one.
        # The Fox Idol grants the effect and enables its display. Each paired
        # effect is fully described by the first line only for equal unit flags.
        if (
            values == [1, 1]
            and tuple(ids)
            in {
                ("local_maximum_suffixes_allowed_+", "local_maximum_mods_allowed_+"),
                (
                    "local_non_fox_idols_gain_additional_socketable_mods",
                    "display_additional_socketable_mods_for_idols",
                ),
            }
            and dictionary.describes(ids[0])
            and not dictionary.describes(ids[1])
        ):
            lines = self._get_stats(ids[:1], values[:1], translation_file="stat_descriptions.csd")
            if lines:
                return lines
        # This private Buckler effect has no client prose. Distinguish an
        # editorial description from a visible, localized tooltip.
        hidden_buckler = (
            self.lang == "English"
            and ids == ["companions_gain_onslaught_when_you_parry"]
            and values == [1]
        )
        if (
            hidden_buckler
            and lookup(links[0], "IsPublic") is False
            and not dictionary.describes(ids[0])
            and not dictionary.suppresses(ids[0])
        ):
            return ["[Companion|Companions] gain [Onslaught] when you [Parry] (Hidden)"]
        item_conditions(ids, values)
        return self._get_stats(ids, values, translation_file="stat_descriptions.csd")

    def _soulcore_currency(
        self, infobox: dict[str, object], base_item_type: Row, soulcore_row: RowLike
    ) -> bool:
        cls = type(self)
        limit = lookup(soulcore_row, "Limit")
        if limit and game_id(limit) == "AncientAugment":
            if self.currency_row_exists(base_item_type):
                return bool(cls.currency_component(self, infobox, base_item_type))
            return bool(cls.optional_currency(self, infobox, base_item_type))
        if base_item_id(
            base_item_type
        ) in OPTIONAL_SOULCORE_CURRENCY and not self.currency_row_exists(base_item_type):
            return bool(cls.optional_currency(self, infobox, base_item_type))
        return bool(cls.currency_component(self, infobox, base_item_type))

    def _soulcore_ancient_help(self, infobox: dict[str, object], soulcore_row: RowLike) -> None:
        limit = lookup(soulcore_row, "Limit")
        if not (limit and game_id(limit) == "AncientAugment"):
            return
        directions = record(soulcore_row, "Description")
        direction_text = text(directions, "Text")
        if directions is not None and direction_text:
            self._item_help = ItemHelp(inherited=text(infobox, "help_text"))
            infobox["help_text"] = parser.process_keywords(direction_text)

    def _soulcore_lines(self, soulcore_row: RowLike) -> tuple[list[str], list[str], list[RowLike]]:
        ordinary: list[str] = []
        bonded: list[str] = []
        # Group translated lines by destination, keeping client order within each group.
        index = self._index_for("SoulCoreStats.dat64", "SoulCore")
        targets = row_values(index_get(index, soulcore_row))
        for row in targets:
            category = required_record(row, "StatCategory")
            classes = records(category, "TargetItemClasses")
            target = text(category, "Display") or (text(classes[0], "Name") if classes else "")
            for field, lines in (("Stats", ordinary), ("BondedStats", bonded)):
                entries = records(row, field)
                if not entries:
                    continue
                rendered = self._augment_lines(entries, as_list(row, field + "Values"))
                if rendered:
                    lines.append(f"{target}: {'<br>'.join(rendered)}")
        return ordinary, bonded, targets

    def _soulcore_help(self, infobox: dict[str, object], target: RowLike) -> None:
        classes = required_record(target, "StatCategory")
        class_rows = records(classes, "TargetItemClasses")
        help_text = text(infobox, "help_text")
        if len(class_rows) != 1 or "in a Weapon or Armour " not in help_text:
            return
        # The editor may have named the sole permitted equipment class.
        name = base_item_id(class_rows[0])
        if not name:
            return
        lower = name.casefold()
        phrase = (
            f"in {name} "
            if lower.endswith("s")
            else f"in {'an' if lower[0] in 'aeiou' else 'a'} {name} "
        )
        previous = self._item_help
        expanded = (previous.expanded or help_text).replace("in a Weapon or Armour ", phrase)
        self._item_help = ItemHelp(expanded=expanded, inherited=previous.inherited)

    def _type_soulcore_extra(
        self,
        infobox: dict[str, object],
        base_item_type: Row,
        soulcore: object,
    ) -> bool:
        soulcore_row = as_record(soulcore)
        if soulcore_row is None:
            raise TypeError(f"Expected soulcore record, got {type(soulcore).__name__}")
        # Ancient Augments carry their directions on SoulCores itself. They
        # have a limit and dedicated effects, but no currency stack record.
        handled = self._soulcore_currency(infobox, base_item_type, soulcore_row)
        self._soulcore_ancient_help(infobox, soulcore_row)
        # Some have extra desc that is not in game
        if text(infobox, "description"):
            del infobox["description"]
        ordinary, bonded, targets = self._soulcore_lines(soulcore_row)
        directions = record(soulcore_row, "Description")
        if self.lang == "English" and len(targets) == 1 and not directions:
            self._soulcore_help(infobox, targets[0])
        if ordinary:
            infobox["augment_stat_text"] = parser.process_keywords("<br>".join(ordinary))
        if bonded:
            infobox["augment_stat_text_bonded"] = parser.process_keywords("<br>".join(bonded))
        return bool(handled)

    _type_soulcore: Component = poe2_component(
        "SoulCores",
        Column("RequiredLevel", "required_level", when=positive),
        Column(
            "Limit",
            "augment_limit",
            augment_limit,
            when=bool,
        ),
        Column("Type", "augment_type_id", soulcore_type_id, when=bool),
        Column("Type", "augment_type", soulcore_type_name, when=bool),
        extra=_type_soulcore_extra,
    )

    soulcore_component: Component = _type_soulcore
