"""PoE 2 wiki command registry, in release-run order."""

from PyPoE.cli.exporter.poe2wiki.parsers.area import AreaCommandHandler
from PyPoE.cli.exporter.poe2wiki.parsers.ascendancy import AscendancyCommandHandler
from PyPoE.cli.exporter.poe2wiki.parsers.incursion import IncursionCommandHandler
from PyPoE.cli.exporter.poe2wiki.parsers.item import ItemsHandler
from PyPoE.cli.exporter.poe2wiki.parsers.lua import LuaHandler
from PyPoE.cli.exporter.poe2wiki.parsers.mods import ModsHandler
from PyPoE.cli.exporter.poe2wiki.parsers.monster import MonsterCommandHandler
from PyPoE.cli.exporter.poe2wiki.parsers.passives import PassiveSkillCommandHandler
from PyPoE.cli.exporter.poe2wiki.parsers.skill import SkillHandler
from PyPoE.cli.exporter.poe2wiki.parsers.unique import UniquesHandler, UniquesParser
from PyPoE.cli.exporter.poe2wiki.runner import BatchJob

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
