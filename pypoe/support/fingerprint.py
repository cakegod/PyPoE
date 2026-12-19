"""File fingerprints for cache invalidation."""

from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable


def fingerprint_tree(folder: Path) -> bytes:
    """Hash names and metadata of files under a directory, rejecting links.

    Returns:
        The SHA-256 digest of the directory contents.

    Raises:
        OSError: Raised when an input is a symlink.
    """
    with os.scandir(folder) as files:
        entries = sorted(files, key=lambda entry: entry.name)
    digest = hashlib.sha256()
    for entry in entries:
        if entry.name == "__pycache__":
            continue
        if entry.is_symlink():
            raise OSError("Cannot fingerprint linked inputs")
        if entry.is_dir(follow_symlinks=False):
            digest.update(fingerprint_tree(Path(entry.path)))
        elif entry.is_file():
            st = entry.stat()
            digest.update(repr((entry.path, st.st_size, st.st_mtime_ns, st.st_ctime_ns)).encode())
    return digest.digest()


def fingerprint_paths(root: Path, relative_paths: Iterable[str]) -> bytes:
    """Hash explicit paths relative to root, preserving missing inputs.

    Returns:
        The SHA-256 digest of the named inputs.

    Raises:
        OSError: Raised when an input is linked or has an unsupported type.
    """
    digest = hashlib.sha256()
    checked: set[Path] = set()
    for relative in relative_paths:
        path = root / relative
        for parent in (path, *path.parents):
            if parent == root.parent:
                break
            if parent in checked:
                continue
            checked.add(parent)
            if parent.is_symlink():
                raise OSError("Cannot fingerprint linked inputs")
        try:
            st = path.lstat()
        except FileNotFoundError:
            # A missing input is part of the state: creating or removing it
            # must change the stamp instead of hiding a failure.
            digest.update(("missing:" + relative).encode())
            continue
        if stat.S_ISLNK(st.st_mode):
            raise OSError("Cannot fingerprint linked inputs")
        if stat.S_ISDIR(st.st_mode):
            digest.update(("directory:" + relative).encode())
            digest.update(fingerprint_tree(path))
        elif stat.S_ISREG(st.st_mode):
            digest.update(repr((relative, st.st_size, st.st_mtime_ns, st.st_ctime_ns)).encode())
        else:
            raise OSError(f"Cannot fingerprint non-file input: {path}")
    return digest.digest()
