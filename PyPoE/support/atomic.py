"""Write complete files without destroying an existing result on failure."""

import errno
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile


@contextmanager
def atomic_output(target: Path, *, overwrite: bool = True) -> Generator[Path]:
    """Publish a complete file, optionally refusing even a racing destination."""
    with NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        yield temporary
        if overwrite:
            temporary.replace(target)
        else:
            # Checking exists() before replace() would still lose files created
            # while we were rendering. Link the finished inode or fail closed.
            try:
                target.hardlink_to(temporary)
            except FileExistsError as exc:
                raise ValueError(f"{target} already exists. Choose a new file.") from exc
            except OSError as exc:
                if exc.errno in {errno.ENOTSUP, errno.EPERM, errno.ENOSYS}:
                    raise OSError(
                        exc.errno,
                        "Cannot save safely here. Choose a writable folder that supports hard links",
                        target,
                    ) from exc
                raise OSError(exc.errno, exc.strerror, target) from exc
    finally:
        temporary.unlink(missing_ok=True)
