"""Build PoE Wiki modifier pages from PoE 1 records."""

from PyPoE.game.constants import poe1 as constants
from PyPoE.wiki.columns import (
    Column,
    ColumnMap,
    add_stat_ranges,
    add_weights,
    joined_ids,
    name_of,
    positive,
)
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.mods import ModBuilder
from PyPoE.wiki.poe1 import parser


class ModParser(ModBuilder, parser.BaseParser):
    _COPY_KEYS: ColumnMap = (
        Column("Id", "id"),
        Column("Domain", "domain"),
        Column("GenerationType", "generation_type"),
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
        fields = {}
        for slot, (item, amount) in enumerate(amounts.items(), 1):
            fields[f"sell_price{slot}_name"] = items[item]["Name"]
            fields[f"sell_price{slot}_amount"] = amount
        return fields

    def _effects(self, mod, record):
        data = record.fields
        effects = mod[self.schema.granted_effects]
        buff_stats = self._grants(mod, data, [game_id(row["GrantedEffect"]) for row in effects])
        # A zero local_display_ stat can still grant a skill.
        stats, values = self._read_mod_stats(mod, buff_stats, include_display=True)
        data["stat_text"] = "<br>".join(self._get_stats(stats, values, mod))
        add_stat_ranges(data, stats, values)
        for slot, effect in enumerate(effects, 1):
            data[f"granted_effect{slot}_id"] = game_id(effect["GrantedEffect"])
            data[f"granted_effect{slot}_level"] = effect["Level"]

    def _weights(self, mod, fields, prices):
        super()._weights(mod, fields, prices)
        data = fields
        add_weights(
            data, "generation", mod["GenerationWeight_TagsKeys"], mod["GenerationWeight_Values"]
        )
        mod_type = mod["ModTypeKey"]
        if mod_type and mod_type["Name"] != "SellPriceIsWisdomFragment":
            for price in mod_type["ModSellPriceTypesKeys"]:
                key = game_id(price)
                if key not in prices:
                    prices[key] = self._sell_price(key)
                data.update(prices[key])
