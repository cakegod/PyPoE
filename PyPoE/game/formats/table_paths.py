"""Resolve logical DAT names to client paths, independently of storage."""

from collections.abc import Callable
from pathlib import PurePosixPath
from typing import TypeVar

from PyPoE.game.formats.identity import Language, TableName

_Table = TypeVar("_Table")
_SUFFIXES = (".datc64", ".dat64", ".dat")


def table_key(name: str) -> TableName:
    """Return the specification key for a bare name or a client path."""
    basename = PurePosixPath(name).name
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
    """Return paths in lookup order; a path specified by the caller is exact."""
    if "/" in name:
        return (name,)

    stem = table_key(name).removesuffix(".dat")
    if prefer_x64 is None:
        prefer_x64 = sequel == 2
    if table_is_64bit(name):
        suffixes = _SUFFIXES[:2]
    elif prefer_x64:
        suffixes = _SUFFIXES
    else:
        suffixes = (".dat", *_SUFFIXES[:2])

    roots = ("Data/Balance", "Data") if sequel == 2 else ("Data",)
    localized = (
        tuple(f"{root}/{language}" for root in roots)
        if language not in (None, "", "English")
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
    """Return the first (path, result) pair, preserving non-lookup errors."""
    candidates = table_candidates(name, sequel=sequel, language=language, prefer_x64=prefer_x64)
    for path in candidates:
        try:
            return path, read(path)
        except FileNotFoundError:
            continue
    raise FileNotFoundError(f'Table "{name}" not found. Looked for: {", ".join(candidates)}.')
