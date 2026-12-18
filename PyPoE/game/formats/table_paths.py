"""Resolve logical DAT names to client paths, independently of storage."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, TypeVar

from PyPoE.game.formats.identity import Language, TableName

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from PyPoE.game.storage.bundle import Index

_Table = TypeVar("_Table")
_SUFFIXES = (".datc64", ".dat64", ".dat")
_POE2_SEQUEL = 2


@dataclass(frozen=True, slots=True)
class TableFile:
    key: str
    path: str | None
    known: bool


def poe2_tables(index: Index, schema: Iterable[str]) -> Iterator[TableFile]:
    """Reconcile the selected schema and the actual English client directories.

    Yields:
        Each known or discovered table and its optional client path.
    """
    known: dict[str, str] = {key.casefold(): key for key in schema if key.endswith(".dat")}
    discovered: dict[str, str] = {}
    for directory in ("Data/Balance", "Data"):
        try:
            files = index.get_dir_record(directory).files
        except FileNotFoundError:
            continue
        for name in files:
            if name.endswith(_SUFFIXES):
                key = table_key(name)
                if key.casefold() not in discovered:
                    discovered[key.casefold()] = key
    # Also probe expected names directly. Some cached indices only have file hashes.
    for lower, key in sorted((discovered | known).items()):
        try:
            path, _ = find_table(key, index.get_file_record, sequel=2)
        except FileNotFoundError:
            path = None
        yield TableFile(key, path, lower in known)


def table_key(name: str) -> TableName:
    """Return the specification key for a bare name or a client path.

    Returns:
        The normalized table specification key.
    """
    basename = PurePosixPath(name.replace("\\", "/")).name
    for suffix in _SUFFIXES:
        if basename.endswith(suffix):
            basename = basename.removesuffix(suffix)
            break
    return TableName(basename + ".dat")


def table_is_64bit(path: str) -> bool:
    return path.endswith(_SUFFIXES[:2])


def table_candidates(
    name: str,
    *,
    sequel: int = 1,
    language: Language | None = None,
    prefer_x64: bool | None = None,
) -> tuple[str, ...]:
    """Return paths in lookup order; a path specified by the caller is exact.

    Returns:
        The candidate client paths in lookup order.
    """
    if "/" in name or "\\" in name:
        return (name.replace("\\", "/"),)

    stem = table_key(name).removesuffix(".dat")
    if prefer_x64 is None:
        prefer_x64 = sequel == _POE2_SEQUEL
    if table_is_64bit(name):
        suffixes = _SUFFIXES[:2]
    elif prefer_x64:
        suffixes = _SUFFIXES
    else:
        suffixes = (".dat", *_SUFFIXES[:2])

    roots = ("Data/Balance", "Data") if sequel == _POE2_SEQUEL else ("Data",)
    localized = (
        tuple(f"{root}/{language}" for root in roots)
        if language not in {None, "", "English"}
        else ()
    )
    return tuple(f"{root}/{stem}{suffix}" for root in (*localized, *roots) for suffix in suffixes)


def find_table(
    name: str,
    read: Callable[[str], _Table],
    *,
    sequel: int = 1,
    language: Language | None = None,
    prefer_x64: bool | None = None,
) -> tuple[str, _Table]:
    """Return the first (path, result) pair, preserving non-lookup errors.

    Returns:
        The path and decoded table returned by the reader.

    Raises:
        FileNotFoundError: No candidate path exists.
    """
    candidates = table_candidates(name, sequel=sequel, language=language, prefer_x64=prefer_x64)
    for path in candidates:
        try:
            return path, read(path)
        except FileNotFoundError:
            continue
    msg = f'Table "{name}" not found. Looked for: {", ".join(candidates)}.'
    raise FileNotFoundError(msg)
