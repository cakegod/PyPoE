"""Utilities for dealing with monsters and related calculations.

Utilities for dealing with monsters and related calculations.
"""

from collections.abc import Iterable, Sequence

from PyPoE.game.constants import poe1 as constants
from PyPoE.game.formats.dat import DatRecord, IndexResult, RelationalReader
from PyPoE.game.formats.ot import OTFileCache

__all__ = []

DatRow = DatRecord | IndexResult
"""A table row: either the record itself or the index result holding it."""


class Monster:
    """A single monster variety, i.e. a row of MonsterVarieties.dat."""

    parent: "MonsterFactory"
    """Factory that loaded the game data this monster uses."""

    mv: DatRow
    """MonsterVarieties.dat row of this monster."""

    mt: DatRow
    """MonsterTypes.dat row this monster variety belongs to."""

    _level: int | None

    def __init__(self, parent: "MonsterFactory", mv: DatRow) -> None:
        self.parent = parent
        self.mv = mv
        self.mt = self.mv["MonsterTypesKey"]
        self._res = self.mt["MonsterResistancesKey"]
        self._ge = self.mv["GrantedEffectsKeys"]
        self._gepl = [
            gepl
            for gepl in parent.rr["GrantedEffectsPerLevel.dat"]
            if gepl["GrantedEffectsKey"] == self._ge
        ]
        self._mods = self.mv["ModsKeys"]

        self._level = None

    @property
    def level(self) -> int:
        if self._level is None:
            raise ValueError(
                "Set monster level first before performing actions that require monster level"
            )
        return self._level

    @level.setter
    def level(self, value: int) -> None:
        if value < 1 or value > 100:
            raise ValueError("Monster level must be 1-100")
        self._level = value

    def damage(self, map_tier: int | None = None) -> None:
        self.parent.rr["DefaultMonsterStats.dat"][self.level]


class MonsterFactory:
    """
    Handler for monsters.
    """

    _files: tuple[str, ...] = (
        "DefaultMonsterStats.dat",
        # Loads mods, stats, granted effects, etc
        "MonsterVarieties.dat",
        "GrantedEffectsPerLevel.dat",
    )

    rarity_mods: dict["constants.RARITY", Sequence[DatRow]]

    rr: RelationalReader
    """Relational reader the game data files are read from."""

    ot: OTFileCache
    """Cache the monsters' other files are looked up in."""

    def __init__(
        self,
        *args: object,
        relational_reader: RelationalReader,
        otfile_cache: OTFileCache,
        **kwargs: object,
    ) -> None:
        """

        Parameters
        ----------
        relational_reader : RelationalReader
            info
        otfile_cache : OTFileCache
            info
        """
        if isinstance(relational_reader, RelationalReader):
            self.rr = relational_reader
        else:
            raise ValueError("relational_reader must be a RelationalReader instance")
        if isinstance(otfile_cache, OTFileCache):
            self.ot = otfile_cache
        else:
            raise ValueError("otfile_cache must be a OTFileCache instance.")

        # Load files
        for fn in self._files:
            self.rr[fn]

        self.rarity_mods = {
            constants.RARITY.NORMAL: [],
        }
        for mod in self.rr["Mods.dat"]:
            if mod["Id"].startswith("MonsterMagic"):
                self.rarity_mods[constants.RARITY.MAGIC] = mod
            elif mod["Id"].startswith("MonsterRare"):
                self.rarity_mods[constants.RARITY.RARE] = mod
            elif mod["Id"].startswith("MonsterUnique"):
                self.rarity_mods[constants.RARITY.UNIQUE] = mod

    def monster(
        self,
        rowid: int | Iterable[int] | None = None,
        metaid: str | Iterable[str] | None = None,
        name: str | Iterable[str] | None = None,
        *args: object,
        **kwargs: object,
    ) -> list[Monster]:
        """
        Creates a list of Monster instances and returns them based on the
        passed search parameters.

        Parameters
        ----------
        rowid : int or Iterable[int]
            rowid or list of rowids to search for
        metaid : str or Iterable[str]
            Metadata id or list of metadata ids to search for
        name : str or Iterable[str]
            Name or list of monster names to search for
        args : Iterable
            Extra positional arguments to pass to the Monster instance
        kwargs : dict
            Extra keyword arguments to pass to the Monster instance

        Returns
        -------
        list[Monster]
            List of Monster instances.
        """
        mv: list[DatRow]
        if isinstance(rowid, int):
            mv = [
                self.rr["MonsterVarieties.dat"][rowid],
            ]
        elif isinstance(rowid, Iterable):
            mv = [self.rr["MonsterVarieties.dat"][rid] for rid in rowid]
        elif isinstance(metaid, str):
            mv = [
                self.rr["MonsterVarieties.dat"].index["Id"][metaid],
            ]
        elif isinstance(metaid, Iterable):
            mv = [self.rr["MonsterVarieties.dat"].index["Id"][mid] for mid in metaid]
        elif isinstance(name, str):
            mv = [m for m in self.rr["MonsterVarieties.dat"] if m["Name"] == name]
        elif isinstance(name, Iterable):
            mv = [m for m in self.rr["MonsterVarieties.dat"] if m["Name"] in name]
        else:
            raise ValueError(
                "One of rowid, metaid or name must be specified and be of the correct type"
            )

        return [Monster(*args, parent=self, mv=m, **kwargs) for m in mv]
