"""Build PoE Wiki modifier pages from PoE 1 records."""

from PyPoE.cli.console import Msg, console
from PyPoE.game.constants import poe1 as constants
from PyPoE.wiki.columns import (
    Column,
    ColumnMap,
    add_stat_ranges,
    add_weights,
    joined_ids,
    name_of,
    positive,
    project,
)
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe1 import parser
from PyPoE.wiki.poe1.publisher import ExporterResult
from PyPoE.wiki.selection import ModSelection


class ModWikiCondition(parser.WikiCondition):
    COPY_KEYS = ("tier_text",)
    COPY_CONDITIONS = {
        "tags": parser.WikiCondition.tagsets_equal,
    }

    NAME = "Mod"


class ModParser(ModSelection[ExporterResult], parser.BaseParser):
    _merge_custom_translations = True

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

    def export(self, parsed_args, mods):
        pages = ExporterResult()
        if not mods:
            console("No modifiers found.", msg=Msg.warning)
            return pages

        console(f"Found {len(mods)} mods. Processing...")
        prices = {}
        for mod in mods:
            data = project(mod, self._COPY_KEYS)
            buff = mod["BuffTemplate"]
            if buff and buff["BuffDefinitionsKey"]:
                data["granted_buff_id"] = game_id(buff["BuffDefinitionsKey"])
                data["granted_buff_value"] = buff["AuraRadius"]

            effects = mod["GrantedEffectsPerLevelKeys"]
            if effects:
                data["granted_skill"] = joined_ids(effect["GrantedEffect"] for effect in effects)

            # A zero local_display_ stat can still grant a skill.
            stats, values = self._read_mod_stats(
                mod, buff["StatsKey"] if buff else (), include_display=True
            )
            data["stat_text"] = "<br>".join(self._get_stats(stats, values, mod))
            add_stat_ranges(data, stats, values)
            for slot, effect in enumerate(effects, 1):
                data[f"granted_effect{slot}_id"] = game_id(effect["GrantedEffect"])
                data[f"granted_effect{slot}_level"] = effect["Level"]

            add_weights(data, "spawn", mod["SpawnWeight_TagsKeys"], mod["SpawnWeight_Values"])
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

            title = "Modifier:" + self._format_wiki_title(game_id(mod))
            condition = ModWikiCondition(data, parsed_args)
            pages.add_result(
                text=condition,
                out_file=f"mod_{data['id']}.txt",
                wiki_page=[{"page": title, "condition": condition}],
                wiki_message="Mod updater",
            )
        return pages
