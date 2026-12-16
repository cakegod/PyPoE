"""PoE 2 modifier infoboxes."""

import re
from functools import cached_property

from PyPoE.game.constants.poe2 import MOD_DOMAIN
from PyPoE.game.constants.shared import MOD_STATS_RANGE
from PyPoE.game.formats.dat import DatValue, Table
from PyPoE.support.diagnostics import Msg, console
from PyPoE.wiki.columns import (
    Column,
    ColumnMap,
    add_weights,
    joined_ids,
    name_of,
    project,
)
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.poe2 import parser
from PyPoE.wiki.poe2.page_results import ExporterResult
from PyPoE.wiki.selection import ModSelection, Row

_RUNE_ICON = re.compile(r"<<ExpedRune\w+>>\s*")


def _mod_name(name: str) -> str:
    """A coloured tooltip has a one-line title above its effect descriptions."""
    if name.startswith("<"):
        title = _RUNE_ICON.sub("", name.splitlines()[0])
        if match := re.fullmatch(r"<rgb\(\d+,\d+,\d+\)>\{([^{}]+)\}", title):
            return parser.strip_keywords(match[1])
    return name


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
        Column("Level", "required_level"),
        Column("MaxLevel", "max_level", when=lambda level: level != 100),
        Column("Name", "name", _mod_name, when=bool),
        Column("ModType", "mod_type", name_of, when=bool),
        Column("ImplicitTags", "tags", joined_ids, when=bool),
    )

    @cached_property
    def inactive_ranges(self) -> dict[str, dict[str, tuple[int, int]]]:
        """Nonzero storage beyond the last stat declared by the modifier type."""
        return {}

    @cached_property
    def placeholder_names(self) -> list[str]:
        return []

    @cached_property
    def _granted_skills(self):
        return self._mod_skill_index("ModGrantedSkills.dat64")

    def _skills(self, mod):
        for row in mod["GrantedEffectsPerLevel"]:
            yield game_id(row["GrantedEffect"])
        for index, key in ((self._character_skills, "SkillGem"), (self._granted_skills, "Skill")):
            for row in index.get(mod, ()):
                gem = row[key]
                if not gem or len(gem["GemEffects"]) != 1:
                    raise ValueError(f"{game_id(mod)}: expected one effect for {key}")
                yield game_id(gem["GemEffects"][0]["GrantedEffect"])

    def _map_descriptions(self, mod, stats):
        domain = getattr(mod["Domain"], "name", None)
        if domain == "DESECRATED" and any(game_id(t) == "map" for t in mod["SpawnWeight_Tags"]):
            return "map_stat_descriptions.csd"
        if domain == "AREA" and self.specification.poe2_patch:
            # Endgame includes regular maps but overrides some of their wording.
            basic = self.tc["map_stat_descriptions.csd"]
            endgame = "endgame_map_stat_descriptions.csd"
            if any(
                not basic.describes(stat) and self.tc[endgame].describes(stat) for stat in stats
            ):
                return endgame
        return None

    def _mod_lines(self, mod, ranges, private, complete):
        stats, values = list(ranges), list(ranges.values())
        if getattr(mod["Domain"], "name", None) != "HEIST_AREA":
            return self._get_stats(
                stats,
                values,
                mod,
                self._map_descriptions(mod, stats),
                retained_private=private,
                standalone=complete,
            )

        # Map modifiers also carry contract-specific effects. Neither CSD
        # includes the other. Only route exact, otherwise missing tags.
        base = self.tc["map_stat_descriptions.csd"]
        extra = "heist_equipment_stat_descriptions.csd"
        normal, contract = [], []
        for key, value in zip(stats, values, strict=True):
            if (
                key in {"heist_contract_alert_level_+%_final", "heist_contract_lockdown_timer_+%"}
                and not base.describes(key)
                and not base.suppresses(key)
                and self.tc[extra].describes(key)
            ):
                contract.append((key, value))
            else:
                normal.append((key, value))
        lines = []
        for pairs, path in ((normal, "map_stat_descriptions.csd"), (contract, extra)):
            if pairs:
                keys, amounts = zip(*pairs, strict=True)
                lines.extend(
                    self._get_stats(
                        keys, amounts, mod, path, retained_private=private, standalone=complete
                    )
                )
        return lines

    def by_item(self, parsed_args):
        from PyPoE.wiki.poe2.items import item_implicit_mods

        return self.export(parsed_args, item_implicit_mods(self.rr))

    def export(self, parsed_args, mods):
        pages = ExporterResult()

        if not mods:
            console("No modifiers found.", msg=Msg.warning)
            return pages

        console(f"Found {len(mods)} mods. Processing...")
        for mod in mods:
            infobox = project(mod, self._COPY_KEYS)
            domain = mod["Domain"]
            # In 1.0, several old domain numbers changed meaning. Keep the
            # raw client number, and label it only on pages using the new IDs.
            if isinstance(domain, MOD_DOMAIN) and domain >= MOD_DOMAIN.REFORGED:
                infobox["domain_name"] = domain.name.replace("_", " ").title()

            self.page_issues = []
            columns = mod.keys()
            extra = mod["BuffTemplate2"] if "BuffTemplate2" in columns else ()
            buffs = [buff for buff in (mod["BuffTemplate"], *extra) if buff is not None]
            if len(buffs) > 1:
                self.page_issues.append("Multiple granted buffs cannot share one wiki field")
            elif buffs and buffs[0]["BuffDefinition"]:
                infobox["granted_buff_id"] = game_id(buffs[0]["BuffDefinition"])
                infobox["granted_buff_value"] = buffs[0]["AuraRadius"]
            if skills := dict.fromkeys(self._skills(mod)):
                infobox["granted_skill"] = ", ".join(skills)

            buff_stats = [stat for buff in buffs for stat in buff["StatsKey"]]
            # The wiki stores numeric slots independently of tooltip lines.
            # Keep zero and buff-owned ranges in source order; never present
            # a buff's values as a second, direct modifier effect.
            inactive = {}
            ranges = {}
            conflicts = set()
            public = set()
            linked = []
            last_link = 0
            for i in MOD_STATS_RANGE:
                key = f"Stat{i}"
                if key not in columns:
                    continue
                link = _stat_link(mod, key)
                low, high = mod[key + "Min"], mod[key + "Max"]
                if link is None:
                    if low or high:
                        inactive[i] = low, high
                    continue
                stat = game_id(link)
                if "IsPublic" not in link.keys() or link["IsPublic"] is not False:  # noqa: SIM118
                    public.add(stat)
                # Module:Util stops at the first missing ordinal.
                last_link = i
                linked.append(stat)
                slot = len(linked)
                infobox[f"stat{slot}_id"] = stat
                infobox[f"stat{slot}_min"] = low
                infobox[f"stat{slot}_max"] = high
                if link in buff_stats or stat in conflicts:
                    continue
                # CSD inputs are keyed by ID, not slot. Never choose one of
                # several different ranges or combine them without evidence.
                if ranges.setdefault(stat, (low, high)) != (low, high):
                    del ranges[stat]
                    conflicts.add(stat)
            # ModType independently enumerates the stat IDs in order, even
            # for a marker with no stats. Only that agreement establishes a
            # complete standalone record. Sparse clients keep strict checks.
            kind = mod["ModType"]
            complete = False
            if kind and "Stat" in kind.keys():  # noqa: SIM118
                declared = [game_id(stat) for stat in kind["Stat"]]
                if declared != linked:
                    self.page_issues.append("Linked stats disagree with ModType")
                else:
                    complete = True
            if inactive:
                if complete and min(inactive) > last_link:
                    self.inactive_ranges[game_id(mod)] = {
                        f"Stat{i}": value for i, value in inactive.items()
                    }
                else:
                    for i, value in inactive.items():
                        self.page_issues.append(
                            f"Stat{i} has a nonzero range but no stat ID {value}"
                        )
            for stat in sorted(conflicts):
                # The client reuses this private marker for unrelated amounts.
                # All slots survive but it has no shared value to translate.
                if not complete or stat != "dummy_stat_display_nothing" or stat in public:
                    self.page_issues.append(f"Conflicting ranges for {stat}; translation omitted")
            lines = self._mod_lines(mod, ranges, frozenset(ranges.keys() - public), complete)
            text = _RUNE_ICON.sub("", "<br>".join(lines))
            name = mod["Name"] or ""
            if complete and name == "TBD":
                # A name is optional. Leave any existing editor name alone.
                infobox.pop("name", None)
                self.placeholder_names.append(game_id(mod))
            unused = "[DNT-UNUSED]" in name or "[DNT-UNUSED]" in text
            if (not complete and name == "TBD") or (
                not unused and any(mark in name or mark in text for mark in ("[DNT", "[UNUSED"))
            ):
                self.page_issues.append("Client marks the modifier as unfinished or unused")
            if "<Monster Mod>" in text:
                self.page_issues.append("Client description has an unresolved monster modifier")
            if mod["Level"] < 0 or ("MaxLevel" in columns and mod["MaxLevel"] < mod["Level"]):
                self.page_issues.append("Invalid modifier level range")
            if (
                not complete
                and not text.strip()
                and (
                    ranges
                    or conflicts
                    or not (infobox.get("granted_skill") or infobox.get("granted_buff_id"))
                )
            ):
                self.page_issues.append("No modifier description for the client effect")
            infobox["stat_text"] = parser.process_keywords(text)
            add_weights(infobox, "spawn", mod["SpawnWeight_Tags"], mod["SpawnWeight_Values"])

            title = "Modifier:" + self._format_wiki_title(game_id(mod))
            suffix = " - unused" if unused else ""
            pages.add_template(
                ModWikiCondition(infobox, parsed_args),
                title=None if unused else title,
                draft_name=title if unused else None,
                out_file=f"mod_{infobox['id']}{suffix}.txt",
                hold=". ".join(self.page_issues),
            )

        return pages
