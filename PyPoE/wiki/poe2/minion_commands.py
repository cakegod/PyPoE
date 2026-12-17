"""Resolve a player's command to the skill performed by the summoned creature."""

from PyPoE.game.formats.dat import DatRecord, RelationalReader
from PyPoE.wiki.game_id import game_id
from PyPoE.wiki.skill_progression import StatValues

# The command identifies a minion type or summon, not a row in MonsterVarieties.
# Keep these links independent of translated names and row numbers.
_DJINNS = {
    "DjinnWater": "MarakethWaterDjinn/WaterDjinn",
    "DjinnFire": "MarakethTimeDjinn/FireDjinn",
    "DjinnSand": "MarakethSamdDjinn/SandDjinn",
}
_SUMMONS = {
    "CommandSkeletalReaversPlayer": "Skeletons/PlayerSummoned/SkeletonReaverPlayerSummoned",
    "CommandSkeletalBrutesPlayer": "Skeletons/PlayerSummoned/SkeletonBrutePlayerSummoned_",
    "CommandSkeletalSniperPlayer": "Skeletons/PlayerSummoned/SkeletonArcherPlayerSummoned",
    "CommandSkeletalFrostMagePlayer": "Skeletons/PlayerSummoned/SkeletonFrostMagePlayerSummoned",
    "CommandSkeletalStormMagePlayer": "Skeletons/PlayerSummoned/SkeletonStormMagePlayerSummoned_",
    "CommandSkeletalArsonistPlayer": "Skeletons/PlayerSummoned/SkeletonArsonistPlayerSummoned",
    "CommandPackleaderPlayer": "UniqueItemMonsters/AzmerianPackleader/PackleaderWolfMinion",
    "CommandMistRavenPlayer": "UniqueItemMonsters/MistRavenCompanion/MistRavenCompanion",
    "CommandMadFlightPlayer": "Daemon/TangmazuRavensDaemon/TangmazuRavensDaemon",
    "CommandInfernalHoundPlayer": "Hellhound/HellhoundPlayerSummoned",
    "CommandCorpseBeetleExplodePlayer": "Monsters/CorpseBeetlePlayerSummoned",
    "CommandDeathFromAbovePlayer": "Daemon/ArtilleryPlayer/SummonArtilleryDaemon",
}

# The Squire is a player clone. His variety lists only a basic melee attack.
_SQUIRE = ("LeapSlamSquire", "ShieldWallSquire", "WarcrySquire")


def is_command(effect: DatRecord) -> bool:
    active = effect["ActiveSkill"]
    return active is not None and game_id(active) in ("command_minion", "command_minion_channelled")


def _commandable(effect: DatRecord) -> bool:
    owner = effect["StatSet"]
    return owner is not None and bool(StatValues.from_set(owner).values.get("is_commandable_skill"))


def command_target(rr: RelationalReader, command: DatRecord) -> DatRecord | None:
    """Apply the command's zero-based offset among the monster's commandable skills."""
    kind = game_id(command["MinionType"]) if command["MinionType"] is not None else None
    stats = StatValues.from_set(command["StatSet"]).values
    offset = stats.get("command_minion_skill_index_offset", 0)
    if not isinstance(offset, int) or offset < 0:
        return None
    if kind == "MercenaryCompanion":
        if offset >= len(_SQUIRE):
            return None
        targets = rr["GrantedEffects.dat64"].index["Id"].get(_SQUIRE[offset])
        if not targets:
            return None
        action = targets.only()
        return action if _commandable(action) else None
    path = _DJINNS.get(kind) if kind else _SUMMONS.get(game_id(command))
    if not path:
        return None
    monsters = rr["MonsterVarieties.dat64"]
    monsters.ensure_index("Id")
    match = monsters.index["Id"].get("Metadata/Monsters/" + path)
    if not match:
        return None
    actions = [e for e in match.only()["GrantedEffects"] if e is not None and _commandable(e)]
    return actions[offset] if offset < len(actions) else None
