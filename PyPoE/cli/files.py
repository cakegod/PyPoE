"""Write CLI outputs without exposing partially written files."""

import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile


@contextmanager
def atomic_output(path, *, encoding="utf-8"):
    """Replace a file on success. Pass encoding=None for a binary stream."""
    target = Path(path).resolve()
    mode = "wb" if encoding is None else "w"
    output = NamedTemporaryFile(mode, dir=target.parent, encoding=encoding, delete=False)
    temporary = Path(output.name)
    try:
        with output:
            yield output
        if target.is_file():
            temporary.chmod(target.stat().st_mode)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
