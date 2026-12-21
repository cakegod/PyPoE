"""Resolve a player's command to the skill performed by the summoned creature."""

from pypoe.wiki.game_id import game_id
from pypoe.wiki.poe2.skill_stats import (
    Row,
    record_field,
    record_list_field,
)
from pypoe.wiki.skill_progression import StatValues
lazy from pypoe.game.formats.dat import RelationalReader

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


def is_command(effect: Row) -> bool:
    active = record_field(effect, "ActiveSkill")
    return active is not None and game_id(active) in {
        "command_minion",
        "command_minion_channelled",
    }


def _commandable(effect: Row) -> bool:
    owner = record_field(effect, "StatSet")
    return owner is not None and bool(StatValues.from_set(owner).values.get("is_commandable_skill"))


def _squire_target(rr: RelationalReader, offset: int) -> Row | None:
    if offset >= len(_SQUIRE):
        return None
    targets = rr["GrantedEffects.dat64"].index["Id"].get(_SQUIRE[offset])
    if not bool(targets):
        return None
    action = targets.only()
    return action if _commandable(action) else None


def command_target(rr: RelationalReader, command: Row) -> Row | None:
    """Apply the command's zero-based offset among the monster's commandable skills.

    Returns:
        The target skill row, or None when no commandable action matches.
    """
    minion = record_field(command, "MinionType")
    kind = game_id(minion) if minion is not None else None
    stset = record_field(command, "StatSet")
    stats = StatValues.from_set(stset).values if stset is not None else {}
    offset = stats.get("command_minion_skill_index_offset", 0)
    if not isinstance(offset, int) or offset < 0:
        return None
    if kind == "MercenaryCompanion":
        return _squire_target(rr, offset)
    path = _DJINNS.get(kind) if bool(kind) else _SUMMONS.get(game_id(command))
    if not bool(path):
        return None
    monsters = rr["MonsterVarieties.dat64"]
    monsters.ensure_index("Id")
    match = monsters.index["Id"].get("Metadata/Monsters/" + path)
    if not bool(match):
        return None
    actions = [
        effect
        for effect in record_list_field(match.only(), "GrantedEffects")
        if _commandable(effect)
    ]
    return actions[offset] if offset < len(actions) else None
