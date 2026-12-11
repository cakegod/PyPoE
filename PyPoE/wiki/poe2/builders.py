"""The PoE 2 release export suite, in release-run order."""

from PyPoE.wiki.poe2 import lua
from PyPoE.wiki.poe2.areas import AreaParser
from PyPoE.wiki.poe2.ascendancies import AscendancyParser
from PyPoE.wiki.poe2.items import ItemsParser
from PyPoE.wiki.poe2.mods import ModParser
from PyPoE.wiki.poe2.passives import AlternatePassiveSkillParser, PassiveSkillParser
from PyPoE.wiki.poe2.runner import BatchJob, BuilderCommand
from PyPoE.wiki.poe2.uniques import UniquesParser


def release_jobs() -> tuple[BatchJob, ...]:
    return (
        BatchJob(
            "items",
            BuilderCommand(ItemsParser, ItemsParser.by_rowid),
            25,
            "BaseItemTypes.dat",
        ),
        BatchJob(
            "uniques",
            BuilderCommand(UniquesParser, UniquesParser.all),
            optional_file=UniquesParser.DATA_FILE,
        ),
        BatchJob("mods", BuilderCommand(ModParser, ModParser.by_rowid), 250, "Mods.dat"),
        BatchJob(
            "passive",
            BuilderCommand(PassiveSkillParser, PassiveSkillParser.by_rowid),
            100,
            "PassiveSkills.dat",
        ),
        BatchJob(
            "alternate passive",
            BuilderCommand(AlternatePassiveSkillParser, AlternatePassiveSkillParser.by_rowid),
            100,
            "AlternatePassiveSkills.dat",
        ),
        BatchJob("area", BuilderCommand(AreaParser, AreaParser.by_rowid), 50, "WorldAreas.dat"),
        *(
            BatchJob(f"lua {name}", BuilderCommand(cls, cls.main))
            for name, cls in (
                ("ot", lua.OTStatsParser),
                ("minimap", lua.MinimapIconsParser),
                ("monster", lua.MonsterParser),
                ("packs", lua.MonsterPackParser),
                ("keywords", lua.KeywordParser),
                ("tags", lua.TagsParser),
                ("gemtags", lua.GemTagsParser),
            )
        ),
        BatchJob(
            "ascendancy",
            BuilderCommand(AscendancyParser, AscendancyParser.by_rowid),
            50,
            "Ascendancy.dat",
        ),
    )
