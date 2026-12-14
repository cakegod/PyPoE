"""Read the CLI's release reports without retaining whole articles in memory."""

import json
from collections.abc import Collection
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import BinaryIO

from PyPoE.support.atomic import atomic_output
from PyPoE.wiki.poe2.publishing.article_review import article_diff
from PyPoE.wiki.poe2.publishing.release.selection import ARTICLE_TOPICS, Selection


@dataclass(frozen=True, slots=True)
class Decision:
    title: str
    status: str
    path: Path
    offset: int
    topic: str
    digest: bytes
    has_diff: bool = False

    @property
    def selectable(self) -> bool:
        return self.path.name == "plan.jsonl" and self.topic in ARTICLE_TOPICS

    def line(self, stream: BinaryIO) -> bytes:
        stream.seek(self.offset)
        line = stream.readline()
        if sha256(line).digest() != self.digest:
            raise ValueError(f"{self.path.name} changed. Open the preview again.")
        return line

    def detail(self) -> str:
        with self.path.open("rb") as stream:
            row = json.loads(self.line(stream))
        if self.path.name == "plan.jsonl":
            return article_diff(row["before"], row["after"])
        extra = (
            f"{key.replace('_', ' ').capitalize()}  {value}"
            for key, value in row.items()
            if key not in {"title", "reason", "status", "diff"}
        )
        diff = row.get("diff", "")
        return "\n".join([row.get("reason", self.status), "", *extra, "", diff]).rstrip()


@dataclass(frozen=True, slots=True)
class SavedSelection:
    path: Path
    digest: str
    updates: int
    creates: int

    @property
    def count(self) -> int:
        return self.updates + self.creates


@dataclass(slots=True)
class Review:
    directory: Path
    report: dict = field(default_factory=dict)
    totals: str = ""
    problems: list[Decision] = field(default_factory=list)
    changes: list[Decision] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def completed(self) -> bool:
        return self.report.get("completed") is True and not self.errors

    def save_selection(self, chosen: Collection[Decision]) -> SavedSelection:
        """Copy the exact selected rows, preserving preview order across filtered pages."""
        if not self.completed or self.report.get("mode") != "preview":
            raise ValueError("Choose a completed preview before saving changes.")
        wanted = set(chosen)
        if not wanted or not wanted.issubset(self.changes) or not all(d.selectable for d in wanted):
            raise ValueError("Choose article changes from this preview.")
        file = self.directory / "reviewed.jsonl"
        n = 1
        while file.exists() or file.is_symlink():
            n += 1
            file = self.directory / f"reviewed-{n}.jsonl"
        plan = self.directory / "plan.jsonl"
        with atomic_output(file, overwrite=False) as temporary:
            with plan.open("rb") as source, temporary.open("wb") as target:
                for decision in self.changes:
                    if decision in wanted:
                        target.write(decision.line(source))
            selection = Selection.read(temporary, {d.topic for d in wanted}, create=True)
        creates = sum(not edit.page_id for edit in selection.pending.values())
        return SavedSelection(file, selection.digest, len(wanted) - creates, creates)

    @classmethod
    def read(cls, directory: Path, *, mode: str = "preview") -> "Review":
        """An interrupted run may still have usable rows before a truncated line."""
        review = cls(directory)
        try:
            report = json.loads((directory / "report.json").read_bytes())
            if not isinstance(report, dict) or report.get("run_id") != directory.name:
                raise ValueError("The report belongs to a different run.")
            if report.get("mode") != mode:
                raise ValueError(f"Expected a release {mode} report.")
            review.totals = "\n".join(
                f"{topic.title()}   "
                + " · ".join(f"{n:,} {status}" for status, n in counts.items())
                for topic, counts in report["counts"].items()
            )
            review.report = report
        except (OSError, ValueError, AttributeError, TypeError, KeyError) as exc:
            review.errors.append(f"Could not read report.json. {exc}")
        for name, entries in (("todos.jsonl", review.problems), ("plan.jsonl", review.changes)):
            path = directory / name
            try:
                with path.open("rb") as stream:
                    offset = 0
                    for line in stream:
                        row = json.loads(line)
                        status = (
                            row["status"]
                            if name == "todos.jsonl"
                            else ("Update" if row["page_id"] else "Create")
                        )
                        if not isinstance(row["title"], str) or not isinstance(status, str):
                            raise ValueError("Expected a page title and a decision.")
                        entries.append(
                            Decision(
                                row["title"],
                                status,
                                path,
                                offset,
                                str(row.get("topic", "")),
                                sha256(line).digest(),
                                bool(row.get("diff")),
                            )
                        )
                        offset += len(line)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                review.errors.append(f"Could not finish {name}. {exc}")
        review.problems.sort(key=lambda row: row.status not in {"error", "conflict", "blocked"})
        return review
