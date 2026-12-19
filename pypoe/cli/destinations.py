"""Shared destination checks and ordering for export commands."""

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Destination:
    """An output path that must not exist before an export writes it.

    Simple commands call ``before_work()`` to reject a conflict before reading
    game data. Page and table exports use ``after_validation()`` so semantic
    errors win, then reject a conflict before any write or expensive transfer.
    """

    path: Path | None
    kind: str = "destination"
    error: type[ValueError] = ValueError
    message: str = "{path} already exists. Choose a new {kind}."

    def exists(self) -> bool:
        return self.path is not None and (self.path.exists() or self.path.is_symlink())

    def check(self) -> None:
        if self.exists():
            raise self.error(self.message.format(path=self.path, kind=self.kind))

    def before_work(self) -> None:
        self.check()

    @contextmanager
    def after_validation(self) -> Generator[None]:
        completed = False
        try:
            yield
            completed = True
        finally:
            if completed:
                self.check()
