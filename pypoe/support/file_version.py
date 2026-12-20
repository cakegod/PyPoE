"""File identity stamps for cache keys."""

lazy from pathlib import Path


def file_version(path: Path, *, missing_ok: bool = False) -> tuple[int, int, int, int, int] | None:
    try:
        info = path.stat()
    except FileNotFoundError:
        if missing_ok:
            return None
        raise
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
