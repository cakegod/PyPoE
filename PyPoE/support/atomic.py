"""Write complete files without destroying an existing result on failure."""

import errno
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory


@contextmanager
def atomic_output(target: Path, *, overwrite: bool = True) -> Generator[Path]:
    """Publish a complete file, optionally refusing even a racing destination.

    Raises:
        OSError: Raised when the operation cannot complete.
        ValueError: Raised when the operation cannot complete.

    Yields:
        The computed value.
    """
    with NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        yield temporary
        if overwrite:
            published = temporary.replace(target)
            if published != target:
                msg = f"Could not publish {target}"
                raise OSError(msg)
        else:
            # Checking exists() before replace() would still lose files created
            # while we were rendering. Link the finished inode or fail closed.
            try:
                target.hardlink_to(temporary)
            except FileExistsError as exc:
                msg = f"{target} already exists. Choose a new file."
                raise ValueError(msg) from exc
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


def require_new(target: Path, label: str = "destination") -> None:
    if target.exists() or target.is_symlink():
        msg = f"{target} already exists. Choose a new {label}."
        raise ValueError(msg)


@contextmanager
def new_directory(target: Path) -> Generator[Path]:
    """Stage local drafts together. Only expose the folder once every file is closed.

    Raises:
        OSError: Raised when the operation cannot complete.
        ValueError: Raised when the operation cannot complete.

    Yields:
        The computed value.
    """
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".pypoe-", dir=target.parent) as temp:
            staged = Path(temp) / "drafts"
            staged.mkdir()
            yield staged
            require_new(target)
            published = staged.rename(target)
            if published != target:
                msg = f"Could not publish {target}"
                raise OSError(msg)
    except OSError as exc:
        msg = f"Export incomplete. Could not save {target}. {exc.strerror or exc}"
        raise ValueError(msg) from exc
