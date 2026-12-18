"""Build PoE Wiki modifier pages from PoE 1 records."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from typing_extensions import override

from PyPoE.game.constants import poe1 as constants
from PyPoE.wiki.columns import (
    Column,
    ColumnMap,
    add_stat_ranges,
    add_weights,
    copied,
    joined_ids,
    name_of,
    positive,
)
from PyPoE.wiki.game_id import GameIdSource, game_id
from PyPoE.wiki.mods import ModBuilder
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.parser import (
    as_row,
    index_rows,
    row_field,
    row_records,
    row_text,
    row_values,
    value_rows,
)

if TYPE_CHECKING:
    from PyPoE.wiki.model import Record
    from PyPoE.wiki.selection import Row


class ModParser(ModBuilder, parser.BaseParser):
    _COPY_KEYS: ClassVar[ColumnMap] = (
        *copied("Id", "Domain", "GenerationType"),
        Column("Level", "required_level", when=positive),
        Column("Name", "name", when=bool),
        Column("Families", "mod_groups", joined_ids, when=bool),
        Column("ModTypeKey", "mod_type", name_of, when=bool),
        Column("ImplicitTagsKeys", "tags", joined_ids, when=bool),
        # 0 for all modes, 1 for normal, 2 for Ruthless.
        Column("GameMode", "game_mode"),
    )

    def _sell_price(self, price_id: str) -> dict[str, object]:
        amounts = constants.MOD_SELL_PRICES.get(price_id)
        if not amounts:
            return {}
        items = self._index_for("BaseItemTypes.dat64", "Id")
        fields: dict[str, object] = {}
        for slot, (item, amount) in enumerate(amounts.items(), 1):
            rows = index_rows(items, item)
            if not rows:
                msg = f"Missing currency item {item!r}"
                raise KeyError(msg)
            fields[f"sell_price{slot}_name"] = row_text(rows[0], "Name")
            fields[f"sell_price{slot}_amount"] = amount
        return fields

    @override
    def _effects(self, mod: Row, record: Record) -> None:
        data = record.fields
        effects = row_records(mod, self.schema.granted_effects)
        granted_skills = [game_id(row_field(effect, "GrantedEffect")) for effect in effects]
        buff_stats = self._grants(mod, data, granted_skills)
        # A zero local_display_ stat can still grant a skill.
        stats, values = self._read_mod_stats(mod, buff_stats, include_display=True)
        data["stat_text"] = "<br>".join(self._get_stats(stats, values, mod))
        add_stat_ranges(data, stats, values)
        for slot, effect in enumerate(effects, 1):
            data[f"granted_effect{slot}_id"] = game_id(row_field(effect, "GrantedEffect"))
            data[f"granted_effect{slot}_level"] = row_field(effect, "Level")

    @override
    def _weights(
        self, mod: Row, fields: dict[str, object], prices: dict[str, dict[str, object]]
    ) -> None:
        super()._weights(mod, fields, prices)
        data = fields
        tags: list[GameIdSource] = list(value_rows(row_field(mod, "GenerationWeight_TagsKeys")))
        weights = [
            value for value in row_values(mod, "GenerationWeight_Values") if isinstance(value, int)
        ]
        add_weights(data, "generation", tags, weights)
        mod_type = as_row(row_field(mod, "ModTypeKey"))
        if mod_type is not None and row_text(mod_type, "Name") != "SellPriceIsWisdomFragment":
            for price in row_records(mod_type, "ModSellPriceTypesKeys"):
                key = game_id(price)
                if key not in prices:
                    prices[key] = self._sell_price(key)
                data.update(prices[key])
