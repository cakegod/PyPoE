"""Read the CLI's release reports without retaining whole articles in memory."""

from collections import Counter
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field, replace
from enum import StrEnum
from hashlib import sha256
from pathlib import Path
from typing import BinaryIO, Protocol, cast

from mwparserfromhell import parse
from mwparserfromhell.nodes import Template

from PyPoE.export.catalog import ARTICLE_TOPICS
from PyPoE.support.atomic import atomic_output
from PyPoE.wiki.poe2.publishing.article_review import article_diff
from PyPoE.wiki.release import PROBLEMS, run_name
from PyPoE.wiki.release._errors import invalid_value
from PyPoE.wiki.release.diagnostics import (
    is_object_dict,
    load_row,
    object_list,
    object_row,
    string_list,
    string_lists,
    warning_detail,
    warning_search,
    warning_summary,
)
from PyPoE.wiki.release.selection import WRITE_TOPICS, PlanRow, Selection
from PyPoE.wiki.release.shared_icons import Upload, is_shared_icon, shared_icons, unique_uploads
from PyPoE.wiki.sites import SITES, Site

_MIN_ISSUE_PARTS = 2
_MIN_SOURCE_PARTS = 2


class _TemplateFilter(Protocol):
    def filter_templates(self, *, recursive: bool = ...) -> list[Template]: ...


class PublicationStatus(StrEnum):
    PUBLISHED = "Published"
    PENDING = "Verification pending"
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

_REVIEW_ROWS = PROBLEMS | {"artwork", "create", "update"}


def _row(value: object) -> dict[str, object]:
    return object_row(value)


def _text(row: dict[str, object], key: str, default: str = "") -> str:
    value = row.get(key)
    return value if isinstance(value, str) else default


def valid_counts(counts: object) -> bool:
    """Only non-negative integer counts can establish a clean comparison.

    Returns:
        The computed value."""
    if not is_object_dict(counts):
        return False
    for values_value in counts.values():
        if not is_object_dict(values_value):
            return False
        for n in values_value.values():
            if type(n) is not int or n < 0:
                return False
    return True


def field_summary(before: str, after: str) -> str:
    """Show named, unambiguous top-level fields; always retain the complete diff.

    Returns:
        The computed value."""

    def fields(text: str) -> dict[tuple[str, str], str]:
        result: dict[tuple[str, str], str] = {}
        seen: set[str] = set()
        for template in cast("_TemplateFilter", parse(text)).filter_templates(recursive=False):
            name = str(template.name).strip()
            if name in seen:
                msg = "Repeated template"
                raise ValueError(msg)
            seen.add(name)
            for param in template.params:
                if param.showkey:
                    key = name, str(param.name).strip()
                    if key in result:
                        msg = "Repeated parameter"
                        raise ValueError(msg)
                    result[key] = str(param.value).strip()
        return result

    try:
        old, new = fields(before), fields(after)
    except (ValueError, RecursionError):
        return ""
    lines: list[str] = []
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
    reason_code: str = ""
    summary: str = ""
    search: str = ""

    @property
    def selectable(self) -> bool:
        return not self.outcome and self.path.name == "plan.jsonl" and self.topic in WRITE_TOPICS

    def line(self, stream: BinaryIO) -> bytes:
        position = stream.seek(self.offset)
        if position != self.offset:
            msg = f"{self.path.name} changed. Open the preview again."
            raise ValueError(msg)
        line = stream.readline()
        if sha256(line).digest() != self.digest:
            msg = f"{self.path.name} changed. Open the preview again."
            raise ValueError(msg)
        return line

    def issue_detail(self, fallback: str) -> str:
        """A missing note must not erase the recorded result for any page.

        Returns:
            The computed value."""
        try:
            return self.detail() or fallback
        except (OSError, ValueError, KeyError, TypeError):
            return fallback

    def detail(self, *, summarize: bool = False) -> str:
        if self.outcome:
            return self.outcome
        with self.path.open("rb") as stream:
            row = load_row(self.line(stream))
        if self.path.name == "plan.jsonl":
            artwork: list[str] = []
            if self.reuse_icon:
                artwork.append(f"Use existing file · {self.reuse_icon.name}")
            if self.uploads:
                artwork.extend(["Upload missing PNGs", *(file.name for file in self.uploads)])
            if self.artwork_notes:
                artwork.extend(["Needs manual review", *self.artwork_notes])
            if self.status == "Artwork" and self.topic != "artwork":
                artwork.append("Article text is current. No page edit is needed.")
            if artwork:
                artwork.append("")
            before, after = row.get("before"), row.get("after")
            before_text = before if isinstance(before, str) else ""
            after_text = after if isinstance(after, str) else ""
            summary = (
                field_summary(before_text, after_text)
                if summarize and self.topic in ARTICLE_TOPICS
                else ""
            )
            return (
                "\n".join(artwork)
                + summary
                + (article_diff(before_text, after_text) if after_text != before_text else "")
            )
        if self.status in {"review", "conflict"} and self.path.name == "todos.jsonl":
            return warning_detail(row)
        extra = (
            f"{key.replace('_', ' ').capitalize()}  {value}"
            for key, value in row.items()
            if key not in {"title", "reason", "status", "diff"}
        )
        diff_value = row.get("diff", "")
        reason_value = row.get("reason", self.status)
        diff = diff_value if isinstance(diff_value, str) else ""
        reason_text = reason_value if isinstance(reason_value, str) else str(reason_value)
        return "\n".join([reason_text, "", *extra, "", diff]).rstrip()


@dataclass(frozen=True, slots=True)
class SavedSelection:
    path: Path
    digest: str
    updates: int
    creates: int
    artwork_only: int = 0

    @classmethod
    def from_marks(cls, path: Path, digest: str, marked: Collection[Decision]) -> "SavedSelection":
        counts = Counter(row.status for row in marked)
        return cls(path, digest, counts["Update"], counts["Create"], counts["Artwork"])

    @property
    def count(self) -> int:
        return self.updates + self.creates + self.artwork_only

    def matches(self, review: "Review", chosen: Collection[Decision]) -> bool:
        try:
            return review.restore(self.path) == (set(chosen), self.digest)
        except (OSError, ValueError):
            return False


@dataclass(slots=True)
class Review:
    directory: Path
    report: dict[str, object] = field(default_factory=dict)
    totals: str = ""
    problems: list[Decision] = field(default_factory=list)
    changes: list[Decision] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    verified: set[tuple[str, str]] = field(default_factory=set)
    current: set[tuple[str, str]] = field(default_factory=set)
    verified_files: dict[str, str] = field(default_factory=dict)
    references: list[Decision] = field(default_factory=list)
    matched: list[Decision] = field(default_factory=list)
    images: dict[str, dict[str, object]] = field(default_factory=dict)
    article_images: dict[str, list[str]] = field(default_factory=dict)
    image_folder: Path | None = None

    def load_artwork(self, folder: Path, *, saved: bool = False) -> None:
        """Add read-only image references. Only plan.jsonl can propose uploads.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        from PyPoE.wiki.artwork import load_plan
        from PyPoE.wiki.images import file_name

        site = self.site
        plan_value, digest = load_plan(folder, site)
        plan = _row(plan_value)
        self.image_folder = folder
        if saved:
            self.report = {
                "build": plan["build"],
                "topics": ["artwork"],
                "completed": True,
                "game": site.game,
                "site": site.api,
            }
        else:
            artwork = _row(self.report.get("artwork", {}))
            if plan["build"] != self.report.get("build") or digest != artwork.get("plan_sha256"):
                msg = "Artwork changed since comparison. Check the files again."
                raise ValueError(msg)
        path = folder / "plan.json"
        if saved:
            raw_issues = object_list(plan.get("issues", []))
            if raw_issues is None:
                msg = "Invalid artwork issue list."
                raise ValueError(msg)
            for raw_issue in raw_issues:
                issue = string_list(raw_issue)
                if issue is None or len(issue) < _MIN_ISSUE_PARTS:
                    msg = "Invalid artwork issue entry."
                    raise ValueError(msg)
                self.problems.append(
                    Decision(issue[0], "review", path, 0, "artwork", b"", outcome=issue[1])
                )
        known = {d.title for d in self.problems + self.changes}
        articles = not saved and self.report.get("topics") != ["artwork"]
        raw_files = object_list(plan.get("files", []))
        if raw_files is None:
            msg = "Invalid artwork file list."
            raise ValueError(msg)
        for raw_row in raw_files:
            row = _row(raw_row)
            raw_name = row.get("name")
            name = file_name(raw_name)
            title = "File:" + name
            owners_value = row.get("owners")
            targets_value = row.get("targets", [])
            sources_value = row.get("sources")
            status_value = row.get("status")
            owners = string_list(owners_value)
            targets = string_list(targets_value)
            sources = string_lists(sources_value)
            msg = f"Invalid or repeated artwork entry for {name}."
            if title in self.images or name != raw_name or not isinstance(status_value, str):
                raise ValueError(msg)
            if owners is None or targets is None or sources is None:
                raise ValueError(msg)
            if any(len(source) not in {2, 3} for source in sources) or any(
                owner not in owners for owner in targets
            ):
                raise ValueError(msg)
            self.images[title] = row
            if articles:
                # Transcluded links alone do not identify an article's client icon.
                if sources:
                    for target in targets or owners:
                        self.article_images.setdefault(target, []).append(title)
                continue
            if title not in known:
                state = status_value
                # Older checks recorded a failed pixel comparison as 'present'.
                # The two hashes and the saved client PNG still carry the evidence.
                if (
                    state == "present"
                    and row.get("sha1")
                    and row.get("remote_sha1")
                    and row.get("sha1") != row.get("remote_sha1")
                ):
                    state = "different"
                    error_text = row.get("error")
                    evidence = {
                        "topic": "artwork",
                        "status": "review",
                        "reason_code": state,
                        "reason": "File hashes differ. "
                        + (error_text if isinstance(error_text, str) else "Pixels not compared."),
                    }
                    self.problems.append(
                        Decision(
                            title,
                            "review",
                            path,
                            0,
                            "artwork",
                            b"",
                            reason_code=state,
                            summary=warning_summary(evidence),
                            search=warning_search(evidence),
                            outcome=warning_detail(evidence),
                        )
                    )
                    continue
                fallback = row.get("error")
                outcome = {
                    "missing": "Missing at the time of this check. Compare online to upload.",
                    "identical": "Exact file match. No upload needed.",
                    "pixel_match": "Same pixels, different PNG encoding. No upload needed.",
                    "pixel_mismatch": "Pixels or dimensions differ. Compare the previews.",
                    "different": "File hashes differ. Pixels were not compared.",
                    "present": "File exists. Pixels were not compared.",
                }.get(state)
                if outcome is None:
                    outcome = (
                        fallback
                        if isinstance(fallback, str)
                        else state.replace("_", " ").capitalize()
                    )
                self.references.append(
                    Decision(
                        title,
                        state,
                        path,
                        0,
                        "artwork",
                        b"",
                        outcome=outcome,
                    )
                )

    def artwork_for(self, entry: Decision) -> list[dict[str, object]]:
        if entry.topic == "artwork" and entry.title in self.images:
            return [self.images[entry.title]]
        if entry.status == "current" and entry.path.name == "coverage.jsonl":
            return [self.images[t] for t in self.article_images.get(entry.title, ())]
        return []

    def detail(self, entry: Decision) -> str:
        text = entry.detail(summarize=True)
        if entry in self.matched:
            text = "Article text matches the game data.\n" + text.removeprefix("current\n")
            images = self.artwork_for(entry)
            if not images:
                text += "\n\nNo verified artwork comparison for this article."
            states = {
                "pixel_mismatch": "Pixels differ. Check the client preview before replacing the wiki image.",
                "different": "File hashes differ. Compare the client preview with the original wiki PNG.",
                "identical": "Exact file match.",
                "pixel_match": "The pixels match.",
                "present": "File exists. Pixels were not checked.",
            }
            for image in images:
                status = _text(image, "status")
                fallback = _text(image, "error") or "Artwork not verified."
                state = states.get(status, fallback)
                text += f"\n\nFile:{_text(image, 'name')}\n{state}"
                saved = _text(image, "saved_at")
                if saved:
                    text += f"\nSaved artwork check · {saved}"
        if row := self.images.get(entry.title):
            owners = string_list(row.get("owners")) or []
            targets = string_list(row.get("targets", row.get("owners"))) or owners
            sources = string_lists(row.get("sources")) or []
            lines = [f"Article · {owner}" for owner in targets]
            lines.extend(
                f"{source[1].replace('_', ' ').capitalize()} · {source[0]}"
                for source in sources
                if len(source) >= _MIN_SOURCE_PARTS
            )
            text += "\n" + "\n".join(lines)
        return text.strip()

    def picture_folder(self, row: dict[str, object]) -> Path:
        folder = self.image_folder or self.directory / "artwork"
        origin = row.get("saved_run")
        if (
            "snapshot" in self.report
            and isinstance(origin, str)
            and not (folder / "images").exists()
        ):
            saved = self.directory.parent / run_name(origin)
            if saved.is_symlink() or (saved / "artwork").is_symlink():
                msg = "Refusing artwork from a linked report."
                raise ValueError(msg)
            return saved / "artwork"
        return folder

    def pictures(self, entry: Decision) -> list[tuple[Path, dict[str, object]]]:
        if self.image_folder and (rows := self.artwork_for(entry)):
            base_folder = self.image_folder
            pictures: list[tuple[Path, dict[str, object]]] = []
            for row in rows:
                try:
                    folder = self.picture_folder(row)
                except ValueError:
                    folder = base_folder
                name = _text(row, "name")
                if not row.get("sha256") or (
                    row.get("status") == "identical" and not (folder / "images" / name).is_file()
                ):
                    continue
                pictures.append((folder, row))
                if row.get("wiki_sha256"):
                    pictures.append(
                        (
                            folder / "wiki",
                            {
                                "name": name,
                                "sha256": row["wiki_sha256"],
                                "sha1": row["remote_sha1"],
                                "original": True,
                            },
                        )
                    )
            return pictures
        folder = self.directory / "artwork"
        return [
            (folder, {"name": file.name, "sha256": file.sha256, "sha1": file.sha1})
            for file in entry.uploads
            if not entry.outcome and not entry.shared_icon and folder.is_dir()
        ]

    @property
    def completed(self) -> bool:
        return self.report.get("completed") is True and not self.errors

    def publication_results(self, selected: Collection[Decision]) -> list[Decision]:
        """Resolve only the requested titles. A proposal is not evidence of an edit.

        Returns:
            The computed value."""
        priority = {"error": 2, "pending": 1}
        issues: dict[tuple[str, str], Decision] = {}
        for issue in self.problems:
            key = issue.topic, issue.title
            previous = issues.get(key)
            if previous is None or priority.get(issue.status, 0) > priority.get(previous.status, 0):
                issues[key] = issue
        results: list[Decision] = []
        for original in selected:
            key = original.topic, original.title
            problem = issues.get(key)
            if problem and problem.status == "pending":
                status = PublicationStatus.PENDING
                detail = problem.issue_detail("Waiting for wiki indexing. Run wiki verify again.")
            elif (
                problem
                and problem.status == "error"
                and (key in self.verified or key in self.current)
            ):
                status = PublicationStatus.SAVED_WITH_ERRORS
                detail = problem.issue_detail(
                    "The edit was saved. Check the page and the wiki report."
                )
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
            elif (
                original.topic == "artwork"
                and original.uploads
                and not problem
                and any(f.name in self.verified_files for f in original.uploads)
            ):
                # A recovered upload has a file checksum, never a page revision.
                status, detail = PublicationStatus.ARTWORK_VERIFIED, "Reviewed PNG"
            elif self.report.get("publisher_login_failed") or self.report.get(
                "reader_login_failed"
            ):
                status, detail = (
                    PublicationStatus.BLOCKED,
                    "Sign-in failed. Check Settings → Wiki account. No edits attempted.",
                )
            elif problem:
                detail = problem.issue_detail("Could not read the error details.")
                if problem.reason_code == "unverified":
                    status = PublicationStatus.UNVERIFIED
                elif problem.status in {"conflict", "review", "blocked"}:
                    status = PublicationStatus.BLOCKED
                else:
                    status = PublicationStatus.FAILED
            else:
                status, detail = (
                    PublicationStatus.UNVERIFIED,
                    "No final result was recorded for this article.",
                )
            if original.uploads:
                files: list[str] = []
                for file in original.uploads:
                    verified = self.verified_files.get(file.name) == file.sha256
                    files.append(f"{'Verified' if verified else 'Not verified'} · {file.name}")
                    if not verified and status in VERIFIED_STATUSES:
                        status = PublicationStatus.UNVERIFIED
                if status == PublicationStatus.CURRENT:
                    status = PublicationStatus.ARTWORK_VERIFIED
                detail += "\n\n" + "\n".join(files)
            if status == PublicationStatus.UNVERIFIED:
                detail += "\nThe edit may have reached the wiki. Check the article before retrying."
            results.append(replace(original, status=status, outcome=detail))
        return sorted(results, key=lambda row: row.status in VERIFIED_STATUSES)

    def restore(self, path: Path) -> tuple[set[Decision], str]:
        """Restore only byte-identical rows of this comparison, never live authorization.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        if path.is_symlink() or not path.is_file():
            msg = "Saved review is missing or is a link. Save your marks again."
            raise ValueError(msg)
        digest = sha256()
        hashes: list[bytes] = []
        with path.open("rb") as stream:
            for line in stream:
                digest.update(line)
                hashes.append(sha256(line).digest())
        wanted = set(hashes)
        marked = {d for d in self.changes if d.selectable and d.digest in wanted}
        if not marked or len(marked) != len(hashes) or {d.digest for d in marked} != wanted:
            msg = "Saved review does not match this comparison. Open the full comparison instead."
            raise ValueError(msg)
        return marked, digest.hexdigest()

    def with_shared_icons(
        self, chosen: Collection[Decision], icons: dict[str, str]
    ) -> list[Decision]:
        """Resolve the same pinned proposals that will be written after confirmation.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        if set(icons) != shared_icons(chosen).keys():
            msg = "Choose one name per shared inventory icon."
            raise ValueError(msg)
        resolved: list[Decision] = []
        with (self.directory / "plan.jsonl").open("rb") as source:
            for original in chosen:
                decision = original
                if any(
                    f.sha256 in icons and is_shared_icon(decision.topic, f.name)
                    for f in decision.uploads
                ):
                    plan = PlanRow.read(load_row(decision.line(source)), self.site).choose(icons)
                    decision = replace(
                        decision,
                        status=plan.status,
                        uploads=plan.uploads,
                        shared_icon=plan.shared_icon,
                    )
                resolved.append(decision)
        uploads = unique_uploads(f for d in resolved for f in d.uploads)
        del uploads
        return resolved

    @property
    def site(self) -> Site:
        game = self.report.get("game", 2)
        return SITES[game] if type(game) is int else SITES[2]

    def selected(self, chosen: Collection[Decision]) -> list[Decision]:
        """Validate marks and keep the plan's order for both saving and approval.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        if not self.completed or self.report.get("mode") != "preview":
            msg = "Choose a completed preview before saving changes."
            raise ValueError(msg)
        wanted = set(chosen)
        rows = [d for d in self.changes if d in wanted and d.selectable]
        if not rows or len(rows) != len(wanted):
            msg = "Choose changes from this comparison."
            raise ValueError(msg)
        return rows

    def save_selection(self, chosen: Collection[Decision]) -> SavedSelection:
        """Save restorable marks. Authorization is a separate, explicit operation.

        Returns:
            The computed value.

        Raises:
            OSError: Raised for invalid or unsupported input."""
        wanted = self.selected(chosen)
        file = self.directory / "reviewed.jsonl"
        n = 1
        while file.exists() or file.is_symlink():
            n += 1
            file = self.directory / f"reviewed-{n}.jsonl"
        plan = self.directory / "plan.jsonl"
        with atomic_output(file, overwrite=False) as temporary:
            with plan.open("rb") as source, temporary.open("wb") as target:
                for decision in wanted:
                    line = decision.line(source)
                    written = target.write(line)
                    if written != len(line):
                        msg = "Incomplete saved selection write."
                        raise OSError(msg)
            selection = Selection.read(
                temporary, {d.topic for d in wanted}, create=True, site=self.site
            )
        return SavedSelection.from_marks(file, selection.digest, wanted)

    def _records(self, name: str) -> Iterator[tuple[Decision, dict[str, object]]]:
        path = self.directory / name
        try:
            with path.open("rb") as stream:
                offset = 0
                for line in stream:
                    row = load_row(line)
                    title, topic = row["title"], row.get("topic", "")
                    digest = sha256(line).digest()
                    if not isinstance(title, str):
                        msg = "Expected a page title."
                        invalid_value(msg)
                    if name != "plan.jsonl":
                        status = row["status"]
                        if not isinstance(status, str):
                            msg = "Expected a decision."
                            invalid_value(msg)
                        reason_code = row.get("reason_code")
                        entry = Decision(
                            title,
                            status,
                            path,
                            offset,
                            str(topic),
                            digest,
                            bool(row.get("diff")),
                            reason_code=reason_code if isinstance(reason_code, str) else "",
                            summary=warning_summary(row),
                            search=warning_search(row),
                        )
                    elif (
                        not self.report
                        and isinstance(row.get("before"), str)
                        and isinstance(row.get("after"), str)
                    ):
                        # A stopped comparison can show a diff, never a writable topic.
                        entry = Decision(title, "Incomplete", path, offset, "", digest)
                    else:
                        plan = PlanRow.read(row, self.site)
                        entry = Decision(
                            title,
                            plan.status,
                            path,
                            offset,
                            plan.topic,
                            digest,
                            uploads=plan.uploads,
                            artwork_notes=plan.artwork_notes,
                            shared_icon=plan.shared_icon,
                            reuse_icon=plan.reuse_icon,
                        )
                    yield entry, row
                    offset += len(line)
        except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
            self.errors.append(f"Could not finish {name}. {exc}")

    def _coverage(self) -> None:
        """Show recorded outcomes only. A pending check overrides a saved revision."""
        held = {(p.topic, p.title) for p in self.problems if p.status in {"pending", "error"}}
        counts: Counter[tuple[str, str]] = Counter()
        for raw_entry, row in self._records("coverage.jsonl"):
            entry = raw_entry
            key = entry.topic, entry.title
            counts[entry.topic, entry.status] += 1
            if entry.status in {"pending", "error"}:
                if key not in held:
                    held.add(key)
                    self.problems.append(entry)
                continue
            if entry.status == "saved":
                self.verified.add(key)
            elif entry.status == "verified" and entry.topic == "artwork":
                upload_digest = row.get("sha256")
                if not isinstance(upload_digest, str):
                    self.errors.append(f"Missing upload digest for {entry.title}.")
                    continue
                self.verified_files[entry.title] = upload_digest
            elif (
                entry.status == "current"
                and "reviewed" in self.report
                and entry.topic not in {"site", "artwork"}
            ):
                self.current.add(key)
                if self.report["mode"] == "verify":
                    entry = replace(entry, status="verified")
            elif entry.status != "deferred":
                continue
            self.references.append(entry)
        self.references = [e for e in self.references if (e.topic, e.title) not in held]
        report_counts = _row(self.report.get("counts", {}))
        for topic, totals in report_counts.items():
            for status, n in _row(totals).items():
                if type(n) is int and n > counts[topic, status]:
                    self.errors.append(f"Missing {status} records for {topic} in coverage.jsonl.")

    @classmethod
    def read(cls, directory: Path, *, mode: str | None = "preview") -> "Review":
        """An interrupted run may still have usable rows before a truncated line.

        Returns:
            The computed value.

        """
        review = cls(directory)
        try:
            report = load_row((directory / "report.json").read_bytes())
            if report.get("run_id") != directory.name:
                msg = "The report belongs to a different run."
                invalid_value(msg)
            if mode is None:
                raw_mode = report.get("mode")
                mode = raw_mode if isinstance(raw_mode, str) else None
            if mode not in {"preview", "publish", "verify"} or report.get("mode") != mode:
                msg = f"Expected a release {mode} report."
                invalid_value(msg)
            if not valid_counts(report.get("counts")):
                msg = "Invalid comparison counts."
                invalid_value(msg)
            for option in ("topics", "fields", "modules"):
                values = string_list(report.get(option, []))
                if values is None or not all(v.strip() for v in values):
                    msg = f"Invalid comparison {option}."
                    invalid_value(msg)
            series = report.get("series_id")
            if series is not None and (not isinstance(series, str) or not series.strip()):
                msg = "Invalid map series ID."
                invalid_value(msg)
            report_counts = _row(report.get("counts"))
            review.totals = "\n".join(
                f"{topic.title()}   "
                + " · ".join(
                    f"{n:,} {status}" for status, n in _row(counts_value).items() if type(n) is int
                )
                for topic, counts_value in report_counts.items()
            )
            review.report = report
        except (OSError, ValueError, RecursionError) as exc:
            review.errors.append(f"Could not read report.json. {exc}")
        review.problems = [entry for entry, _ in review._records("todos.jsonl")]
        if mode != "verify":
            review.changes = [entry for entry, _ in review._records("plan.jsonl")]
        if mode in {"publish", "verify"} and review.report:
            review._coverage()
        counts = _row(review.report.get("counts", {}))
        historical_value = _row(counts.get("items", {})).get("historical", 0)
        historical = historical_value if type(historical_value) is int else 0
        current: dict[str, int] = {}
        for topic in ARTICLE_TOPICS:
            value = _row(counts.get(topic, {})).get("current", 0)
            current[topic] = value if type(value) is int else 0
        coverage = directory / "coverage.jsonl"
        if (
            mode == "preview"
            and review.report
            and (coverage.is_file() or historical or any(current.values()))
        ):
            if not coverage.is_file():
                review.errors.append(
                    "Missing coverage.jsonl for the recorded current or historical articles."
                )
            else:
                for entry, _ in review._records("coverage.jsonl"):
                    if entry.topic == "items" and entry.status == "historical":
                        review.references.append(entry)
                    elif entry.topic in ARTICLE_TOPICS and entry.status == "current":
                        review.matched.append(entry)
            if len(review.references) != historical:
                review.errors.append("Historical item checks do not match the report.")
            found = Counter(entry.topic for entry in review.matched)
            for topic in sorted(ARTICLE_TOPICS):
                if found[topic] != current[topic]:
                    review.errors.append(
                        f"Current {topic} coverage does not match the report: {found[topic]} found, {current[topic]} expected."
                    )
        artwork_value = review.report.get("artwork")
        if mode == "preview" and is_object_dict(artwork_value):
            art = object_row(artwork_value)
            if art.get("plan_sha256") or review.report.get("topics") == ["artwork"]:
                try:
                    review.load_artwork(directory / "artwork")
                except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
                    review.errors.append(f"Could not read the artwork preview. {exc}")
        if mode == "preview" and review.completed:
            # A file truncated at a line boundary is still valid JSONL.
            rows = Counter(
                (entry.topic, entry.status.lower())
                for group in (review.changes, review.problems)
                for entry in group
            )
            for topic, counts_value in _row(review.report.get("counts")).items():
                for status, n in _row(counts_value).items():
                    if type(n) is int and status in _REVIEW_ROWS and n > rows[topic, status]:
                        review.errors.append(f"Missing {status} records for {topic}.")
        review.problems.sort(
            key=lambda row: row.status not in {"error", "conflict", "blocked", "pending"}
        )
        return review
