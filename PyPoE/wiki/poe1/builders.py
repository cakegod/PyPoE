"""PoE 1 wiki command registry."""

from PyPoE.wiki.poe1.areas import AreaCommandHandler
from PyPoE.wiki.poe1.incursion import IncursionCommandHandler
from PyPoE.wiki.poe1.items import ItemsHandler
from PyPoE.wiki.poe1.lua import LuaHandler
from PyPoE.wiki.poe1.maps import MapsHandler
from PyPoE.wiki.poe1.masteries import MasteryCommandHandler
from PyPoE.wiki.poe1.mods import ModsHandler
from PyPoE.wiki.poe1.monsters import MonsterCommandHandler
from PyPoE.wiki.poe1.passives import PassiveSkillCommandHandler
from PyPoE.wiki.poe1.skills import SkillHandler

__all__ = ["WIKI_HANDLERS"]

WIKI_HANDLERS = [
    AreaCommandHandler,
    IncursionCommandHandler,
    ItemsHandler,
    LuaHandler,
    MapsHandler,
    MasteryCommandHandler,
    ModsHandler,
    MonsterCommandHandler,
    PassiveSkillCommandHandler,
    SkillHandler,
]
