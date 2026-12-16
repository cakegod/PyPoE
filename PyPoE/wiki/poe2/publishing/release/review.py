"""Read the CLI's release reports without retaining whole articles in memory."""

import json
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from enum import StrEnum
from hashlib import sha256
from pathlib import Path
from typing import BinaryIO

from mwparserfromhell import parse

from PyPoE.support.atomic import atomic_output
from PyPoE.wiki.poe2.publishing.article_review import article_diff
from PyPoE.wiki.poe2.publishing.release.selection import (
    ARTICLE_TOPICS,
    Selection,
    Upload,
    unique_uploads,
)
from PyPoE.wiki.poe2.publishing.release.shared_icons import apply_choice, shared_icons


class PublicationStatus(StrEnum):
    PUBLISHED = "Published"
    CURRENT = "Current"
    ARTWORK_VERIFIED = "Artwork verified"
    SAVED_WITH_ERRORS = "Saved with errors"
    UNVERIFIED = "Unverified"
    BLOCKED = "Blocked"
    FAILED = "Failed"


VERIFIED_STATUSES = frozenset(
    {
        PublicationStatus.PUBLISHED,
        PublicationStatus.CURRENT,
        PublicationStatus.ARTWORK_VERIFIED,
    }
)

_REVIEW_ROWS = {
    "artwork",
    "artwork_needed",
    "create",
    "update",
    "review",
    "error",
    "conflict",
    "blocked",
    "todo",
    "missing",
    "unmatched",
}


def valid_counts(counts: object) -> bool:
    """Only non-negative integer counts can establish a clean comparison."""
    return isinstance(counts, dict) and all(
        isinstance(values, dict) and all(type(n) is int and n >= 0 for n in values.values())
        for values in counts.values()
    )


def field_summary(before: str, after: str) -> str:
    """Show named, unambiguous top-level fields; always retain the complete diff."""

    def fields(text: str) -> dict[tuple[str, str], str]:
        result = {}
        seen = set()
        for template in parse(text).filter_templates(recursive=False):
            name = str(template.name).strip()
            if name in seen:
                raise ValueError("Repeated template")
            seen.add(name)
            for param in template.params:
                if param.showkey:
                    key = name, str(param.name).strip()
                    if key in result:
                        raise ValueError("Repeated parameter")
                    result[key] = str(param.value).strip()
        return result

    try:
        old, new = fields(before), fields(after)
    except (ValueError, RecursionError):
        return ""
    lines = []
    for key in sorted(old.keys() | new.keys()):
        if old.get(key) != new.get(key):
            name, field = key
            label = field.replace("_", " ")
            lines.append(
                f"{name} · {label[:1].upper()}{label[1:]}: {old.get(key, '(absent)')} → {new.get(key, '(removed)')}"
            )
    return "Field changes\n" + "\n".join(lines) + "\n\nFull wikitext diff\n" if lines else ""


@dataclass(frozen=True, slots=True)
class Decision:
    title: str
    status: str
    path: Path
    offset: int
    topic: str
    digest: bytes
    has_diff: bool = False
    outcome: str = ""
    uploads: tuple[Upload, ...] = ()
    artwork_notes: tuple[str, ...] = ()
    shared_icon: str = ""
    reuse_icon: Upload | None = None

    @property
    def selectable(self) -> bool:
        return not self.outcome and self.path.name == "plan.jsonl" and self.topic in ARTICLE_TOPICS

    def line(self, stream: BinaryIO) -> bytes:
        stream.seek(self.offset)
        line = stream.readline()
        if sha256(line).digest() != self.digest:
            raise ValueError(f"{self.path.name} changed. Open the preview again.")
        return line

    def detail(self, *, summarize: bool = False) -> str:
        if self.outcome:
            return self.outcome
        with self.path.open("rb") as stream:
            row = json.loads(self.line(stream))
        if self.path.name == "plan.jsonl":
            artwork = []
            if self.reuse_icon:
                artwork.append(f"Use existing file · {self.reuse_icon.name}")
            if self.uploads:
                artwork.extend(["Upload missing PNGs", *(file.name for file in self.uploads)])
            if self.artwork_notes:
                artwork.extend(["Needs manual review", *self.artwork_notes])
            if self.status == "Artwork":
                artwork.append("Article text is current. No page edit is needed.")
            if artwork:
                artwork.append("")
            summary = (
                field_summary(row["before"], row["after"]) if summarize and self.selectable else ""
            )
            return "\n".join(artwork) + summary + article_diff(row["before"], row["after"])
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
    artwork_only: int = 0

    @property
    def count(self) -> int:
        return self.updates + self.creates + self.artwork_only


@dataclass(slots=True)
class Review:
    directory: Path
    report: dict = field(default_factory=dict)
    totals: str = ""
    problems: list[Decision] = field(default_factory=list)
    changes: list[Decision] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    verified: set[tuple[str, str]] = field(default_factory=set)
    current: set[tuple[str, str]] = field(default_factory=set)
    verified_files: dict[str, str] = field(default_factory=dict)

    @property
    def completed(self) -> bool:
        return self.report.get("completed") is True and not self.errors

    def publication_results(self, selected: Collection[Decision]) -> list[Decision]:
        """Resolve only the requested titles. A proposal is not evidence of an edit."""
        # An error for a page must not be hidden by a later review note,
        # whatever order the problems arrived in.
        issues: dict[tuple[str, str], Decision] = {}
        for issue in self.problems:
            key = issue.topic, issue.title
            previous = issues.get(key)
            if previous is None or (issue.status == "error" and previous.status != "error"):
                issues[key] = issue
        results = []
        for original in selected:
            key = original.topic, original.title
            if key in self.verified and key in issues and issues[key].status == "error":
                status = PublicationStatus.SAVED_WITH_ERRORS
                try:
                    detail = issues[key].detail()
                except (OSError, ValueError, KeyError, TypeError):
                    detail = "The edit was saved. Check the page and the wiki report."
            elif key in self.verified:
                status, detail = (
                    PublicationStatus.PUBLISHED,
                    "The wiki returned the expected revision and content.",
                )
            elif key in self.current:
                status, detail = (
                    PublicationStatus.CURRENT,
                    "The reviewed text is already live. No edit was needed.",
                )
            elif self.report.get("publisher_login_failed"):
                status, detail = (
                    PublicationStatus.BLOCKED,
                    "Sign-in failed. Check Settings → Wiki account. No edits attempted.",
                )
            elif key in issues:
                issue = issues[key]
                try:
                    detail = issue.detail()
                except (OSError, ValueError, KeyError, TypeError):
                    detail = "Could not read the error details."
                if detail.startswith("Could not verify the saved revision"):
                    status = PublicationStatus.UNVERIFIED
                elif issue.status in {"conflict", "review", "blocked"}:
                    status = PublicationStatus.BLOCKED
                else:
                    status = PublicationStatus.FAILED
            else:
                status, detail = (
                    PublicationStatus.UNVERIFIED,
                    "No final result was recorded for this article.",
                )
            if original.uploads:
                files = []
                for file in original.uploads:
                    verified = self.verified_files.get(file.name) == file.sha256
                    files.append(f"{'Verified' if verified else 'Not verified'} · {file.name}")
                    if not verified and status in {
                        PublicationStatus.CURRENT,
                        PublicationStatus.PUBLISHED,
                    }:
                        status = PublicationStatus.UNVERIFIED
                if status == PublicationStatus.CURRENT:
                    status = PublicationStatus.ARTWORK_VERIFIED
                detail += "\n\n" + "\n".join(files)
            if status == PublicationStatus.UNVERIFIED:
                detail += "\nThe edit may have reached the wiki. Check the article before retrying."
            results.append(replace(original, status=status, outcome=detail))
        return sorted(results, key=lambda row: row.status in VERIFIED_STATUSES)

    def restore(self, path: Path) -> tuple[set[Decision], str]:
        """Restore only byte-identical rows of this comparison, never live authorization."""
        if path.is_symlink() or not path.is_file():
            raise ValueError("Saved review is missing or is a link. Save your marks again.")
        digest = sha256()
        hashes = []
        with path.open("rb") as stream:
            for line in stream:
                digest.update(line)
                hashes.append(sha256(line).digest())
        wanted = set(hashes)
        marked = {d for d in self.changes if d.selectable and d.digest in wanted}
        if not marked or len(marked) != len(hashes) or {d.digest for d in marked} != wanted:
            raise ValueError(
                "Saved review does not match this comparison. Open the full comparison instead."
            )
        return marked, digest.hexdigest()

    def with_shared_icons(
        self, chosen: Collection[Decision], icons: dict[str, str]
    ) -> list[Decision]:
        """Resolve the same pinned proposals that will be written after confirmation."""
        if set(icons) != shared_icons(chosen).keys():
            raise ValueError("Choose one name per shared inventory icon.")
        resolved = []
        with (self.directory / "plan.jsonl").open("rb") as source:
            for decision in chosen:
                if any(f.sha256 in icons for f in decision.uploads):
                    row = apply_choice(json.loads(decision.line(source)), icons)
                    status = (
                        "Update"
                        if row["page_id"] and row["before"] != row["after"]
                        else decision.status
                    )
                    decision = replace(
                        decision,
                        status=status,
                        uploads=Upload.for_article(row),
                        shared_icon=row["shared_icon"],
                    )
                resolved.append(decision)
        unique_uploads(f for d in resolved for f in d.uploads)
        return resolved

    def save_selection(
        self, chosen: Collection[Decision], *, icons: dict[str, str] | None = None
    ) -> SavedSelection:
        """Save exact marks or the explicitly confirmed shared-icon publication."""
        if not self.completed or self.report.get("mode") != "preview":
            raise ValueError("Choose a completed preview before saving changes.")
        wanted = set(chosen)
        if not wanted or not wanted.issubset(self.changes) or not all(d.selectable for d in wanted):
            raise ValueError("Choose article changes from this preview.")
        # Aliased rows have a new diff and cannot masquerade as restorable marks.
        if icons and set(icons) != shared_icons(wanted).keys():
            raise ValueError("The shared icons changed. Review the selection again.")
        stem = "publication" if icons else "reviewed"
        file = self.directory / f"{stem}.jsonl"
        n = 1
        while file.exists() or file.is_symlink():
            n += 1
            file = self.directory / f"{stem}-{n}.jsonl"
        plan = self.directory / "plan.jsonl"
        with atomic_output(file, overwrite=False) as temporary:
            with plan.open("rb") as source, temporary.open("wb") as target:
                for decision in self.changes:
                    if decision in wanted:
                        line = decision.line(source)
                        if icons and any(f.sha256 in icons for f in decision.uploads):
                            row = apply_choice(json.loads(line), icons)
                            line = (json.dumps(row, ensure_ascii=False) + "\n").encode()
                        target.write(line)
            selection = Selection.read(temporary, {d.topic for d in wanted}, create=True)
        creates = sum(not edit.page_id for edit in selection.pending.values())
        return SavedSelection(
            file,
            selection.digest,
            selection.edit_count - creates,
            creates,
            len(wanted) - selection.edit_count,
        )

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
            if not valid_counts(report.get("counts")):
                raise ValueError("Invalid comparison counts.")
            review.totals = "\n".join(
                f"{topic.title()}   "
                + " · ".join(f"{n:,} {status}" for status, n in counts.items())
                for topic, counts in report["counts"].items()
            )
            review.report = report
        except (OSError, ValueError, RecursionError) as exc:
            review.errors.append(f"Could not read report.json. {exc}")
        for name, entries in (("todos.jsonl", review.problems), ("plan.jsonl", review.changes)):
            path = directory / name
            try:
                with path.open("rb") as stream:
                    offset = 0
                    for line in stream:
                        row = json.loads(line)
                        if not isinstance(row, dict):
                            raise ValueError("Expected an article record")
                        uploads = Upload.for_article(row) if name == "plan.jsonl" else ()
                        if "shared_icon" in row and not any(
                            f.name == row["shared_icon"] for f in uploads
                        ):
                            raise ValueError("Invalid shared inventory icon")
                        notes = row.get("artwork_notes", [])
                        if not isinstance(notes, list) or not all(
                            isinstance(n, str) for n in notes
                        ):
                            raise ValueError("Invalid artwork notes")
                        status = (
                            row["status"]
                            if name == "todos.jsonl"
                            else "Artwork"
                            if uploads and row["before"] == row["after"]
                            else "Update"
                            if row["page_id"]
                            else "Create"
                        )
                        if not isinstance(row["title"], str) or not isinstance(status, str):
                            raise ValueError("Expected a page title and a decision.")
                        if name == "plan.jsonl" and not (
                            isinstance(row["before"], str) and isinstance(row["after"], str)
                        ):
                            raise ValueError("Expected article text for both sides of the diff.")
                        entries.append(
                            Decision(
                                row["title"],
                                status,
                                path,
                                offset,
                                str(row.get("topic", "")),
                                sha256(line).digest(),
                                bool(row.get("diff")),
                                uploads=uploads,
                                artwork_notes=tuple(notes),
                                shared_icon=row.get("shared_icon", ""),
                                reuse_icon=Upload.reused_icon(row),
                            )
                        )
                        offset += len(line)
            except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
                review.errors.append(f"Could not finish {name}. {exc}")
        if mode == "preview" and review.completed:
            # A file truncated at a line boundary is still valid JSONL.
            rows = Counter(
                (entry.topic, entry.status.lower())
                for group in (review.changes, review.problems)
                for entry in group
            )
            for topic, counts in review.report["counts"].items():
                for status, n in counts.items():
                    if status in _REVIEW_ROWS and n > rows[topic, status]:
                        review.errors.append(f"Missing {status} records for {topic}.")
        if mode == "publish" and review.report:
            try:
                with (directory / "coverage.jsonl").open("rb") as stream:
                    for line in stream:
                        record = json.loads(line)
                        if record["status"] == "saved":
                            review.verified.add((record["topic"], record["title"]))
                        elif record["status"] == "verified" and record["topic"] == "artwork":
                            review.verified_files[record["title"]] = record["sha256"]
                        elif record["status"] == "current" and "reviewed" in review.report:
                            review.current.add((record["topic"], record["title"]))
            except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
                review.errors.append(f"Could not finish coverage.jsonl. {exc}")
        review.problems.sort(key=lambda row: row.status not in {"error", "conflict", "blocked"})
        return review
