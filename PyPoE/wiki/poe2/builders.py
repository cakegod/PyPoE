"""PoE 2 wiki command registry, in release-run order."""

from PyPoE.wiki.poe2.areas import AreaCommandHandler
from PyPoE.wiki.poe2.ascendancies import AscendancyCommandHandler
from PyPoE.wiki.poe2.incursion import IncursionCommandHandler
from PyPoE.wiki.poe2.items import ItemsHandler
from PyPoE.wiki.poe2.lua import LuaHandler
from PyPoE.wiki.poe2.mods import ModsHandler
from PyPoE.wiki.poe2.monsters import MonsterCommandHandler
from PyPoE.wiki.poe2.passives import PassiveSkillCommandHandler
from PyPoE.wiki.poe2.runner import BatchJob
from PyPoE.wiki.poe2.skills import SkillHandler
from PyPoE.wiki.poe2.uniques import UniquesHandler, UniquesParser

# Batch jobs invoke the same registered builder commands as a single export.
# Chunking caps memory use. Skill and Monster page commands are standalone only.
WIKI_BUILDERS = (
    (
        ItemsHandler,
        (
            BatchJob(
                "items", ("items", "item", "rowid", "--omit-skill-data"), 25, "BaseItemTypes.dat"
            ),
        ),
    ),
    (UniquesHandler, (BatchJob("uniques", ("uniques",), optional_file=UniquesParser.DATA_FILE),)),
    (ModsHandler, (BatchJob("mods", ("mods", "rowid"), 250, "Mods.dat"),)),
    (
        PassiveSkillCommandHandler,
        (
            BatchJob("passive", ("passive", "passive", "rowid"), 100, "PassiveSkills.dat"),
            BatchJob(
                "alternate passive",
                ("passive", "alternate", "rowid"),
                100,
                "AlternatePassiveSkills.dat",
            ),
        ),
    ),
    (AreaCommandHandler, (BatchJob("area", ("area", "rowid"), 50, "WorldAreas.dat"),)),
    (
        IncursionCommandHandler,
        (
            BatchJob(
                "incursion rooms",
                ("incursion", "rooms", "rowid"),
                100,
                "IncursionRooms.dat",
                optional_table=True,
            ),
        ),
    ),
    (
        LuaHandler,
        tuple(
            BatchJob(f"lua {name}", ("lua", name))
            for name in ("ot", "minimap", "monster", "packs", "keywords", "tags", "gemtags")
        ),
    ),
    (
        AscendancyCommandHandler,
        (BatchJob("ascendancy", ("ascendancy", "rowid"), 50, "Ascendancy.dat"),),
    ),
    (MonsterCommandHandler, ()),
    (SkillHandler, ()),
)
