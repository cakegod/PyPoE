"""Write complete files without destroying an existing result on failure."""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile


@contextmanager
def atomic_output(target: Path) -> Generator[Path]:
    with NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        yield temporary
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
