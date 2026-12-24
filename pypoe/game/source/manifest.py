"""Read and validate cached builds, for unmigrated exporters."""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, cast

from pypoe.game.source.builds import PatchVersion
from pypoe.game.storage.bundle import Index
from pypoe.support.strict_json import loads as strict_loads

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True, slots=True)
class FileDigest:
    size: int
    sha256: str

    def __post_init__(self) -> None:
        if self.size < 0 or not re.fullmatch(r"[0-9a-f]{64}", self.sha256):
            raise ValueError("Invalid file size or SHA-256 digest")

    @classmethod
    def from_file(cls, path: Path) -> FileDigest:
        return cls(path.stat().st_size, sha256(path))

    @classmethod
    def from_json(cls, entry: object) -> FileDigest | None:
        if not isinstance(entry, dict):
            return None
        data = cast("Mapping[object, object]", entry)
        size = data.get("size")
        digest = data.get("sha256")
        if not isinstance(size, int) or isinstance(size, bool) or not isinstance(digest, str):
            return None
        try:
            return cls(size, digest)
        except ValueError:
            return None


@dataclass(frozen=True, slots=True)
class CacheManifest:
    patch: PatchVersion
    files: dict[str, FileDigest]
    tables: dict[str, str]
    partial: bool = False

    @property
    def size(self) -> int:
        return sum(entry.size for entry in self.files.values())


def sha256(path: str | Path) -> str:
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def bundle_path(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if (
        path.is_absolute()
        or ".." in path.parts
        or path.as_posix() != name
        or not re.fullmatch(r"[A-Za-z0-9_./ -]+\.bundle\.bin", name)
    ):
        raise ValueError(f"Invalid bundle path in index: {name!r}")
    return path


def load_manifest(path: Path) -> CacheManifest | None:
    try:
        manifest = strict_loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError, OSError, ValueError, TypeError:
        return None
    patch = manifest.get("patch")
    files = manifest.get("files")
    tables = manifest.get("tables")
    if not isinstance(patch, str) or not isinstance(files, dict) or not isinstance(tables, dict):
        return None
    file_map = cast("Mapping[object, object]", files)
    table_map = cast("Mapping[object, object]", tables)
    try:
        version = PatchVersion(patch)
    except ValueError:
        return None
    valid_files: dict[str, FileDigest] = {}
    for key, entry in file_map.items():
        if isinstance(key, str):
            digest = FileDigest.from_json(entry)
            if digest is not None:
                valid_files[key] = digest
    valid_tables: dict[str, str] = {
        key: value
        for key, value in table_map.items()
        if isinstance(key, str) and isinstance(value, str)
    }
    return CacheManifest(version, valid_files, valid_tables, manifest.get("partial") is True)


def checked_manifest(root: Path, requested: PatchVersion | None) -> CacheManifest | None:
    """Allow a missing manifest, but reject invalid or conflicting build metadata.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    path = root / "manifest.json"
    if not path.is_file():
        return None
    manifest = load_manifest(path)
    if manifest is None:
        raise ValueError(f"Invalid patch manifest: {path}")
    if requested is not None and manifest.patch != requested:
        raise ValueError(
            f"Requested build {requested.value}, cache contains {manifest.patch.value}"
        )
    return manifest


def client_build(root: Path, requested: PatchVersion | None = None) -> PatchVersion | None:
    """Choose a layout from the cache manifest, explicit build or versioned folder.

    Returns:
        The computed value.
    """
    if manifest := checked_manifest(root, requested):
        return manifest.patch
    return _folder_build(root, requested)


def _folder_build(root: Path, requested: PatchVersion | None) -> PatchVersion | None:
    try:
        detected = PatchVersion(root.name)
    except ValueError:
        # An explicit layout is needed only if the folder doesn't identify one.
        return requested
    if requested is not None and detected != requested:
        raise ValueError(f"Requested build {requested.value}, folder identifies {detected.value}")
    return detected


# Keep the original public name for callers selecting PoE 2 layouts.
poe2_build = client_build


def pinned_index_sha256(root: Path, patch: PatchVersion) -> str:
    """Reject a mislabeled or replaced cache before selecting schemas or CDN data.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    # FileSystem prefers the archive; never pin a different, loose index.
    if (root / "Content.ggpk").exists() and (root / Index.PATH).exists():
        raise ValueError(
            f"{root} contains both Content.ggpk and {Index.PATH}; use a separate cache"
        )
    manifest = checked_manifest(root, patch)
    if manifest is None:
        folder_patch = _folder_build(root, patch)
        if folder_patch is not None and folder_patch != patch:
            raise ValueError(f"Folder build does not match {patch.value}")
    digest = sha256(root / Index.PATH)
    if manifest is not None:
        index = manifest.files.get(Index.PATH)
        if index is None or index.sha256 != digest:
            raise ValueError(f"Bundle index does not match the manifest for {patch.value}")
    return digest


def _cache_file_name(name: str) -> str | None:
    """Return a safe normalized cache key, or None for a malformed name.

    Returns:
        The computed value.
    """
    if name == Index.PATH:
        return name
    if not name.startswith("Bundles2/"):
        return None
    try:
        relative = bundle_path(name.removeprefix("Bundles2/"))
    except ValueError:
        return None
    normalized = f"Bundles2/{relative.as_posix()}"
    return normalized if normalized == name else None


def _size_matches(cache: Path, name: str, entry: FileDigest) -> bool:
    try:
        path = cache / name
        return path.is_file() and path.stat().st_size == entry.size
    except OSError:
        return False


def download_needed(cache: Path) -> bool:
    """Spot partial downloads before a guided draft. Full hashes belong to build verify.

    Returns:
        The computed value.
    """
    manifest = load_manifest(cache / "manifest.json")
    if not manifest or manifest.partial or Index.PATH not in manifest.files or not manifest.tables:
        return True
    for name, entry in manifest.files.items():
        if _cache_file_name(name) is None or not _size_matches(cache, name, entry):
            return True
    for bundle in manifest.tables.values():
        try:
            path = f"Bundles2/{bundle_path(bundle)}"
        except ValueError:
            return True
        entry = manifest.files.get(path)
        if entry is None or not _size_matches(cache, path, entry):
            return True
    return False
