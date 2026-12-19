"""Map and essence components for the PoE 2 item parser."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pypoe.wiki.columns import Column
from pypoe.wiki.game_id import game_id
from pypoe.wiki.items import Component, poe2_component
from pypoe.wiki.parser_base import StatValues, mod_slots
from pypoe.wiki.poe2 import parser
from pypoe.wiki.poe2.item_parser_base import ItemParserBase
from pypoe.wiki.poe2.item_rows import (
    RowLike,
    as_list,
    as_record,
    index_get,
    item_conditions,
    lookup,
    record,
    row_values,
    text,
)

if TYPE_CHECKING:
    from pypoe.wiki.selection import Row


class ItemEssenceMixin(ItemParserBase):
    """Map and essence components for the item parser."""

    def _type_map_extra(
        self,
        infobox: dict[str, object],
        _base_item_type: Row,
        waystone: object,
    ) -> bool:
        waystone_row = as_record(waystone)
        if waystone_row is None:
            raise TypeError(f"Expected waystone record, got {type(waystone).__name__}")
        number = lookup(waystone_row, "Tier")
        tier_raw = (
            index_get(self._index_for("MapTiers.dat64", "Tier"), number)
            if type(number) is int
            else None
        )
        tier = as_record(tier_raw)
        level = lookup(tier, "Level") if tier is not None else None
        if type(level) is int and level >= 0:
            infobox["map_area_level"] = level
        elif self.page_issues is not None:
            self.page_issues.append("Missing or ambiguous map area level")
        return True

    _type_map: Component = poe2_component(
        "Maps", Column("Tier", "map_tier"), extra=_type_map_extra, missing="warn"
    )

    def _essence_target(self, raw_target: object) -> str:
        target_row = as_record(raw_target)
        if type(raw_target) is int:
            try:
                target_row = as_record(self.rr["EssenceTargetItemCategories.dat64"][raw_target])
            except (KeyError, FileNotFoundError):
                target_row = None
        return parser.process_keywords(text(target_row, "Text")) if target_row else ""

    def _essence_mod_text(self, mod: RowLike) -> str:
        desc = text(mod, "Text")
        # Extract from Mod or DisplayMod if no explicit text
        if desc:
            return desc
        for mod_key in ("Mod", "DisplayMod"):
            effect = as_record(lookup(mod, mod_key))
            if effect is None:
                continue
            ids, values = self._read_mod_stats(effect)
            kind = record(effect, "ModType")
            stat_values: list[int | StatValues] = [*values]
            if kind is not None:
                linked = [
                    game_id(stat)
                    for _, _, stat, _ in mod_slots(effect, linked_only=True)
                    if stat is not None
                ]
                if linked == [game_id(s) for s in as_list(kind, "Stat")]:
                    item_conditions(ids, stat_values)
            return "<br>".join(self._get_stats(ids, stat_values, mod=effect))
        return desc

    def _essence_line(self, mod: RowLike) -> str | None:
        target = self._essence_target(lookup(mod, "TargetItemCategory"))
        mod_text = parser.process_keywords(self._essence_mod_text(mod) or "")
        line = ": ".join(filter(None, (target, mod_text)))
        return line or None

    def _type_essence_extra(
        self,
        infobox: dict[str, object],
        _base_item_type: Row,
        essence: object,
    ) -> bool:
        essence_row = as_record(essence)
        if essence_row is None:
            raise TypeError(f"Expected essence record, got {type(essence).__name__}")
        lines: list[str] = []
        intro = text(infobox, "description")
        if intro:
            lines.append(intro)
        essence_index = self._index_for("EssenceMods.dat64", "Essence")
        lines.extend(
            line
            for mod in row_values(index_get(essence_index, essence_row))
            if (line := self._essence_line(mod)) is not None
        )
        if lines:
            infobox["description"] = "<br>".join(lines)
        return True

    _type_essence: Component = poe2_component(
        "Essences",
        Column("MonsterMod", "essence_monster_modifier_ids", game_id, when=bool),
        extra=_type_essence_extra,
        missing="ignore",
    )

    map_component: Component = _type_map
    essence_component: Component = _type_essence
