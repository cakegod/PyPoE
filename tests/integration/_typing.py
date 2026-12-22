from collections.abc import Callable
from pathlib import Path
from typing import Protocol, cast

import msgspec

from pypoe.game.formats.dat import Table


class ProcessResult(Protocol):
    returncode: int
    stdout: str
    stderr: str


type TableValue = str | int | list[int]


class TableWriter(Protocol):
    def __call__(self, name: str, layout: str, *rows: tuple[TableValue, ...]) -> None: ...


type PoeTables = tuple[Path, TableWriter]
type ExporterCli = Callable[..., ProcessResult]
type ReadTable = Callable[[str], Table]


def decode_object(data: str | bytes) -> dict[str, object]:
    return msgspec.json.decode(data, type=dict[str, object])


def decode_objects(data: str | bytes) -> list[dict[str, object]]:
    return msgspec.json.decode(data, type=list[dict[str, object]])


def object_dict(value: object) -> dict[str, object]:
    return msgspec.convert(value, type=dict[str, object])


def object_list(value: object) -> list[object]:
    return msgspec.convert(value, type=list[object])


def attr(obj: object, name: str) -> object:
    """Read a dynamic attribute without suppressing strict typing.

    Returns:
        The attribute value as an object.
    """
    return cast("object", getattr(obj, name))
