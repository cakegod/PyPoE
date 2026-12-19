"""Typed reads of the game ``Id`` column at the wiki boundary."""

from typing import Protocol, runtime_checkable

from PyPoE.game.formats.dat import DatRecord, IndexResult
from PyPoE.game.formats.identity import GameId

_TWO_UNDERSCORES = 2


@runtime_checkable
class GameIdSource(Protocol):
    """A row-like value that can return its ``Id`` column."""

    def __getitem__(self, column: str, /) -> object: ...


def game_id(row: object) -> GameId:
    """Return the row's game ``Id`` as GameId.

    The value must be a string. The error names the table and row when the
    source carries them.

    Returns:
        The computed value.

    Raises:
        TypeError: Raised for invalid or unsupported input."""
    if not isinstance(row, GameIdSource):
        msg = f"Expected a row with an 'Id' column, got {type(row).__name__}"
        raise TypeError(msg)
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
    msg = f"Expected a string in {where} column 'Id'; got {type(value).__name__}"
    raise TypeError(msg)


def _title_identity(identity: str) -> str:
    """Encode underscores without losing bytes or creating ``~~~`` signatures.

    Returns:
        The computed value."""
    parts: list[str] = []
    i = 0
    while i < len(identity):
        char = identity[i]
        if char == "_":
            j = i + 1
            while j < len(identity) and identity[j] == "_":
                j += 1
            count = j - i
            parts.append(
                "~" if count == 1 else "~~" if count == _TWO_UNDERSCORES else f"~-{count}~"
            )
            i = j
            continue
        parts.append("-~" if char == "~" else "--" if char == "-" else char)
        i += 1
    return "".join(parts)


def data_title(namespace: str, identity: str) -> str:
    """Keep underscores distinct from spaces and avoid MediaWiki signature syntax.

    Returns:
        The computed value."""
    return namespace + ":" + _title_identity(identity)
