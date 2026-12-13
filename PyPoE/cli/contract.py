"""Typed, shell-independent requests for the offline unique and table workflows.

Building a request does not read settings, access a snapshot, or run the task.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal


def _option(flag: str, value: str | Path | None) -> tuple[str, ...]:
    if value is None:
        return ()
    text = str(value)
    return (f"{flag}={text}",) if text.startswith("-") else (flag, text)


def _operand(value: str) -> tuple[str, ...]:
    if not value:
        return ()
    return ("--", value) if value.startswith("-") else (value,)


def validate_unique_name(name: str) -> None:
    if not name.strip():
        raise ValueError("Choose one unique name to export.")


@dataclass(frozen=True, slots=True)
class UniqueInvocation:
    """One unique lookup or single-draft export. None means bundled / stdout."""

    action: Literal["find", "export"]
    operand: str
    snapshot: Path | None = None
    output: Path | None = None

    def __post_init__(self) -> None:
        if self.output == Path("-"):
            object.__setattr__(self, "output", None)
        if self.action == "find":
            if self.output is not None:
                raise ValueError("A unique search prints names to stdout.")
        elif self.action == "export":
            validate_unique_name(self.operand)
        else:
            raise ValueError("Expected a unique search or export.")
        if any("\x00" in str(value) for value in (self.operand, self.snapshot, self.output)):
            raise ValueError("Command arguments cannot contain NUL.")

    @property
    def argv(self) -> tuple[str, ...]:
        """Canonical arguments without an executable or any shell quoting."""
        return (
            "unique",
            self.action,
            *_option("--unique-snapshot", self.snapshot),
            *_option("--output", self.output),
            *_operand(self.operand),
        )


def unique_find(query: str, *, snapshot: Path | None = None) -> UniqueInvocation:
    """An empty query lists canonical names, not aliases."""
    return UniqueInvocation("find", query, snapshot)


def unique_export(
    name: str, *, snapshot: Path | None = None, output: Path | None = None
) -> UniqueInvocation:
    """Export one exact unique name; a dash and an omitted output both print."""
    return UniqueInvocation("export", name, snapshot, output)


@dataclass(frozen=True, slots=True)
class TableInvocation:
    """One local schema lookup or a single-table JSON export."""

    argv: tuple[str, ...]

    def __post_init__(self) -> None:
        if any("\x00" in token for token in self.argv):
            raise ValueError("Command arguments cannot contain NUL.")


def _game(game: int) -> str:
    if type(game) is not int or game not in (1, 2):
        raise ValueError("Choose game 1 or 2.")
    return str(game)


def table_find(query: str, *, game: int, patch: str | None = None) -> TableInvocation:
    """Look up bundled schema labels, not the contents of a game installation."""
    if patch is not None:
        from PyPoE.game.source.builds import PatchVersion

        if game != 2:
            raise ValueError("Table names vary by patch only for PoE 2.")
        patch = PatchVersion(patch).value
    return TableInvocation(
        ("table", "find", "--game", _game(game), *_option("--patch", patch), *_operand(query))
    )


def table_export(
    name: str,
    *,
    game: int,
    data_dir: Path,
    language: str,
    compact: bool = False,
    objects: bool = False,
    output: Path | None = None,
) -> TableInvocation:
    """Request JSON for exactly one table without consulting saved preferences."""
    if not name.strip() or not language.strip():
        raise ValueError("Choose one table and a language.")
    args = [
        "table",
        "export",
        "--game",
        _game(game),
        "--format",
        "json",
        *_option("--data-dir", data_dir),
        *_option("--language", language),
    ]
    if compact:
        args.append("--compact")
    if objects:
        args.append("--objects")
    if output != Path("-"):
        args.extend(_option("--output", output))
    return TableInvocation((*args, *_operand(name)))
