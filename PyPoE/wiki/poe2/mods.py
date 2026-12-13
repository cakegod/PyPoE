"""PoE 2 modifier infoboxes."""

from PyPoE.game.formats.dat import DatValue, Table
from PyPoE.support.diagnostics import Msg, console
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
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.page_results import ExporterResult
from PyPoE.wiki.selection import ModSelection, Row


def _stat_link(mod: Row, key: str):
    stat = mod[key]
    # The lenient reader returns None for both empty and out-of-range links,
    # and leaves the original index in place when the target table is missing.
    if stat is None:
        table = getattr(mod, "parent", None)
        if isinstance(table, Table) and table._defer_cells:
            raw = table.raw_cell(mod.rowid, table.table_columns[key]["index"])
            stat = raw.get_value() if isinstance(raw, DatValue) else raw
    if isinstance(stat, int):
        raise ValueError(f"{game_id(mod)}: {key} refers to unavailable Stats row {stat}.")
    return stat


class ModWikiCondition(parser.WikiCondition):
    NAME = "Mod"


class ModParser(ModSelection[ExporterResult], parser.BaseParser):
    _merge_custom_translations = True
    # Mod links use row numbers. Name and ID selectors request their own indexes.
    _index_on_demand = True

    _COPY_KEYS: ColumnMap = (
        Column("Id", "id"),
        Column("Families", "mod_groups", joined_ids, when=bool),
        Column("Domain", "domain"),
        Column("GenerationType", "generation_type"),
        Column("Level", "required_level", when=positive),
        Column("Name", "name", when=bool),
        Column("ModType", "mod_type", name_of, when=bool),
        Column("ImplicitTags", "tags", joined_ids, when=bool),
    )

    def export(self, parsed_args, mods):
        pages = ExporterResult()

        if not mods:
            console("No modifiers found.", msg=Msg.warning)
            return pages

        console(f"Found {len(mods)} mods. Processing...")
        for mod in mods:
            infobox = project(mod, self._COPY_KEYS)

            buff = mod["BuffTemplate"]
            if buff and buff["BuffDefinition"]:
                infobox["granted_buff_id"] = game_id(buff["BuffDefinition"])
                infobox["granted_buff_value"] = buff["AuraRadius"]
            if effects := mod["GrantedEffectsPerLevel"]:
                infobox["granted_skill"] = joined_ids(effect["GrantedEffect"] for effect in effects)

            stats, values = self._read_mod_stats(
                mod, buff["StatsKey"] if buff else [], read_stat=_stat_link
            )
            lines = self._get_stats(stats, values, mod)
            infobox["stat_text"] = parser.process_keywords("<br>".join(lines))
            add_stat_ranges(infobox, stats, values)
            add_weights(infobox, "spawn", mod["SpawnWeight_Tags"], mod["SpawnWeight_Values"])

            pages.add_template(
                ModWikiCondition(infobox, parsed_args),
                title="Modifier:" + self._format_wiki_title(game_id(mod)),
                out_file=f"mod_{infobox['id']}.txt",
            )

        return pages
