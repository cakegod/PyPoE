"""Shared destination checks and ordering for export commands."""

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Destination:
    """An output path that must not exist before an export writes it.

    Simple commands call ``check()`` to reject a conflict before reading game
    data. Page and table exports use ``after_validation()`` so semantic errors
    win, then reject a conflict before any write or expensive transfer.
    """

    path: Path | None
    kind: str = "destination"
    error: type[ValueError] = ValueError
    message: str = "{path} already exists. Choose a new {kind}."
    parent_message: str = "A parent is not a folder. Choose a different path."

    def exists(self) -> bool:
        return self.path is not None and (self.path.exists() or self.path.is_symlink())

    def parent_blocked(self) -> bool:
        return self.path is not None and any(
            parent.exists() and not parent.is_dir() for parent in self.path.parents
        )

    def check(self) -> None:
        if self.exists():
            raise self.error(self.message.format(path=self.path, kind=self.kind))
        if self.parent_blocked():
            raise self.error(self.parent_message)

    @contextmanager
    def after_validation(self) -> Generator[None]:
        completed = False
        try:
            yield
            completed = True
        finally:
            if completed:
                self.check()
