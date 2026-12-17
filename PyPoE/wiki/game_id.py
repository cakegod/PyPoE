"""Typed reads of the game ``Id`` column at the wiki boundary."""

from typing import Protocol

from PyPoE.game.formats.dat import DatRecord, IndexResult
from PyPoE.game.formats.identity import GameId


class GameIdSource(Protocol):
    """A row-like value that can return its ``Id`` column."""

    def __getitem__(self, column: str, /) -> object: ...


def game_id(row: GameIdSource) -> GameId:
    """Return the row's game ``Id`` as GameId.

    The value must be a string. The error names the table and row when the
    source carries them.
    """
    value = row["Id"]
    if isinstance(value, str):
        return GameId(value)

    if isinstance(row, DatRecord):
        where = f"{row.parent.file_name} row {row.rowid}"
    elif isinstance(row, IndexResult) and len(row) == 1:
        record = row.only()
        where = f"{record.parent.file_name} row {record.rowid}"
    else:
        where = "row"
    raise TypeError(f"Expected a string in {where} column 'Id'; got {type(value).__name__}")


def data_title(namespace: str, identity: str) -> str:
    """Keep underscores distinct from spaces and avoid MediaWiki signature syntax."""
    return namespace + ":" + identity.replace("_", "~").replace("~~~", "_~~_~~_")
