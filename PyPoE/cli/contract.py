"""Typed, shell-independent requests for the offline unique workflow.

These are the target resource-first spellings, not a second CLI dispatcher.
Building a request does not read settings, access a snapshot, or run the task.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal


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
        args = ["unique", self.action]
        for flag, path in (("--unique-snapshot", self.snapshot), ("--output", self.output)):
            if path is not None:
                value = str(path)
                if value.startswith("-"):
                    args.append(f"{flag}={value}")
                else:
                    args.extend((flag, value))
        if self.operand:
            if self.operand.startswith("-"):
                args.append("--")
            args.append(self.operand)
        return tuple(args)


def unique_find(query: str, *, snapshot: Path | None = None) -> UniqueInvocation:
    """An empty query lists canonical names, not aliases."""
    return UniqueInvocation("find", query, snapshot)


def unique_export(
    name: str, *, snapshot: Path | None = None, output: Path | None = None
) -> UniqueInvocation:
    """Export one exact unique name; a dash and an omitted output both print."""
    return UniqueInvocation("export", name, snapshot, output)
