from collections.abc import Callable
from pathlib import Path
from typing import Protocol, TypeAlias

from PyPoE.game.formats.dat import Table


class ProcessResult(Protocol):
    returncode: int
    stdout: str
    stderr: str


TableValue: TypeAlias = str | int | list[int]


class TableWriter(Protocol):
    def __call__(self, name: str, layout: str, *rows: tuple[TableValue, ...]) -> None: ...


PoeTables: TypeAlias = tuple[Path, TableWriter]
ExporterCli: TypeAlias = Callable[..., ProcessResult]
ReadTable: TypeAlias = Callable[[str], Table]
