"""Random access to loose files and byte ranges inside Content.ggpk."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

if TYPE_CHECKING:
    from collections.abc import Generator


@dataclass(frozen=True, slots=True)
class LocalSpan:
    """A bounded file source with no open handle between reads."""

    path: str
    start: int
    length: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.length < 0:
            msg = "Invalid local file range"
            raise ValueError(msg)

    @classmethod
    def from_path(cls, source: str | Path | LocalSpan) -> LocalSpan:
        if isinstance(source, LocalSpan):
            return source
        return cls(str(Path(source).absolute()), 0, Path(source).stat().st_size)

    @contextmanager
    def open(self, offset: int = 0) -> Generator[BinaryIO, None, None]:
        if not 0 <= offset <= self.length:
            msg = "Offset outside local file range"
            raise ValueError(msg)
        with Path(self.path).open("rb") as stream:
            if stream.seek(self.start + offset) < 0:
                msg = "Could not seek in local source"
                raise OSError(msg)
            yield stream
