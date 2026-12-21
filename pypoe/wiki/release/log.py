"""Per-run coverage and durable, build-scoped recovery for a patch rollout."""

import json
import os
import sys
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from dataclasses import dataclass
from datetime import UTC, datetime
from io import DEFAULT_BUFFER_SIZE
from typing import TYPE_CHECKING, TextIO, TypedDict, Unpack
lazy from pathlib import Path

import msgspec

from pypoe import __version__
from pypoe.support.atomic import atomic_output
from pypoe.support.options import validate_options
from pypoe.wiki.poe2.publishing.article_review import article_diff
from pypoe.wiki.release import PROBLEMS, new_run_name, run_name
from pypoe.wiki.release._errors import invalid_value
from pypoe.wiki.release.diagnostics import load_row
from pypoe.wiki.release.journal import JournalEntry
from pypoe.wiki.release.selection import PlanRow
from pypoe.wiki.release.state import Baseline
from pypoe.wiki.sites import POE2, Site
from pypoe.wiki.wikitext import content_digest
lazy from pypoe.export.draft import Draft
lazy from pypoe.wiki.release.shared_icons import Upload

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from pypoe.wiki.api import Snapshot, WikiAPI

_SCRIPT_ERROR_ADVICE = "Check the rendered page and Cargo indexing before continuing."


def _emit(line: str) -> None:
    written = sys.stdout.write(line + "\n")
    del written


@dataclass(frozen=True, slots=True)
class Change:
    topic: str
    base: Snapshot
    text: str
    source: Draft | None = None
    uploads: tuple[Upload, ...] = ()
    artwork_notes: tuple[str, ...] = ()
    shared_icon: str = ""
    reuse_icon: Upload | None = None
    tooltip_diff: str = ""

    @property
    def edits_text(self) -> bool:
        return self.topic != "artwork" and (self.base.missing or self.base.text != self.text)

    @property
    def title(self) -> str:
        return self.base.title

    @property
    def summary(self) -> str:
        if self.topic == "data":
            return (
                "activate client tables" if self.title.endswith("/catalog") else "stage client data"
            )
        return ("create " if self.base.missing else "update ") + self.topic + " from client data"


def _append(stream: TextIO, row: Mapping[str, object]) -> None:
    line = json.dumps(row, ensure_ascii=False) + "\n"
    written = stream.write(line)
    if written != len(line):
        raise OSError("Incomplete journal write")


class _LogRequired(TypedDict):
    publish: bool


class _LogOptions(_LogRequired, total=False):
    run_id: str | None
    site: Site
    approval: str
    verify: bool


class ReleaseLog(ExitStack):
    """Plans never contain credentials. Store old revisions before sending edits."""

    site: Site
    build: str
    publish: bool
    approval: str
    attempts: dict[str, JournalEntry]
    causes: Counter[str]
    directory: Path
    baseline: Baseline
    counts: defaultdict[str, Counter[str]]
    metadata: dict[str, object]
    coverage: TextIO
    todos: TextIO
    plan: TextIO
    last: dict[str, JournalEntry]
    script_error_holds: dict[int, JournalEntry]
    history: Path
    journal: TextIO | None

    def __init__(self, root: Path, build: str, **options: Unpack[_LogOptions]) -> None:
        validate_options("ReleaseLog.__init__", options, _LogOptions)
        publish = options["publish"]
        run_id = options.get("run_id")
        site = options.get("site", POE2)
        approval = options.get("approval", "")
        verify = options.get("verify", False)
        super().__init__()
        self.site = site
        self.build = build
        self.publish = publish
        self.approval = approval
        self.attempts = {}
        self.causes = Counter()
        name = new_run_name() if run_id is None else run_name(run_id)
        self.directory = root / build / name
        try:
            self.directory.mkdir(parents=True)
        except FileExistsError:
            raise ValueError(
                f"Run already exists: {self.directory}. Choose a new --run-id."
            ) from None
        self.last = {}
        self.script_error_holds = {}
        self.history = self.directory.parent / "edits.jsonl"
        for raw in self._history_rows():
            entry = JournalEntry(raw)
            title = raw.get("title")
            if not isinstance(title, str):
                continue
            self.last[title] = entry
            if bool(approval) and raw.get("approval") == approval:
                self.attempts[title] = entry
            if raw.get("saved") is None:
                continue
            page_id = raw.get("page_id")
            if type(page_id) is not int:
                continue
            if bool(raw.get("script_error")):
                self.script_error_holds[page_id] = entry
            else:
                removed_hold = self.script_error_holds.pop(page_id, None)
                del removed_hold
        self.baseline = self.enter_context(
            closing(Baseline(root, build, publish=publish and not verify, site=site))
        )
        self.counts = defaultdict(Counter)
        self.metadata = {
            "wiki": site.api,
            "game": site.game,
            "site": site.api,
            "build": build,
            "run_id": name,
            "pypoe_version": __version__,
            "mode": "verify" if verify else "publish" if publish else "preview",
            "counts": self.counts,
        }
        self.coverage, self.todos, self.plan = (
            self.enter_context((self.directory / name).open("x", encoding="utf-8"))
            for name in ("coverage.jsonl", "todos.jsonl", "plan.jsonl")
        )
        self.journal = (
            self.enter_context(self.history.open("a", encoding="utf-8")) if publish else None
        )

    def _history_rows(self) -> Iterator[dict[str, object]]:
        if not self.history.exists():
            return
        with self.history.open("rb") as history:
            for line in history:
                if line.endswith(b"\n"):
                    yield load_row(line.decode())
                    continue
                try:
                    row = load_row(line.decode())
                except json.JSONDecodeError, UnicodeDecodeError:
                    row = None
                if self.publish:
                    self._repair_tail(history.tell(), len(line) if row is None else 0)
                if row is not None:
                    yield row
                return

    def _repair_tail(self, size: int, incomplete: int) -> None:
        backup = self.directory / "edits.original.jsonl"
        with self.history.open("r+b", buffering=0) as journal:
            if os.fstat(journal.fileno()).st_size != size:
                raise ValueError("Journal changed during recovery. Stop other writers and retry.")
            # A failed run keeps its exclusive backup; repair needs a synced, complete copy.
            with backup.open("xb", buffering=0) as stream:
                while bool(block := journal.read(min(size - journal.tell(), DEFAULT_BUFFER_SIZE))):
                    if stream.write(block) != len(block):
                        raise OSError("Incomplete journal backup")
                if journal.tell() == size:
                    os.fsync(stream.fileno())
            if journal.tell() != size or os.fstat(journal.fileno()).st_size != size:
                raise ValueError("Journal changed during recovery. Stop other writers and retry.")
            if bool(incomplete):
                _ = journal.truncate(size - incomplete)
            elif journal.write(b"\n") != 1:
                raise OSError("Incomplete journal separator")
            os.fsync(journal.fileno())

    def note(self, topic: str, status: str, title: str, reason: str = "", **detail: object) -> None:
        self.counts[topic][status] += 1
        row: dict[str, object] = {"topic": topic, "title": title, "status": status, **detail}
        if bool(reason):
            row["reason"] = reason
        _append(self.coverage, row)
        if status in PROBLEMS:
            if bool(reason):
                cause = reason.splitlines()[0].split(": ", 1)[0]
                self.causes[cause] += 1
            _append(self.todos, row)

    def _note_tooltip(self, change: Change, base: Snapshot) -> None:
        if bool(change.tooltip_diff):
            self.note(
                change.topic,
                "review",
                change.title,
                "Item text differs from the client. Check the values and preserve editor notes. These fields are excluded from the proposed changes.",
                revision=base.revision,
                game_id=change.source.identity[1] if bool(change.source) else "",
                diff=change.tooltip_diff,
            )

    def _reject_script_error(self, change: Change, base: Snapshot) -> bool:
        if change.edits_text:
            return False
        held = self.script_error_holds.get(base.page_id)
        if held is None:
            return False
        self.note(
            change.topic,
            "error",
            base.title,
            f"Saved revision {held.get('saved')} was listed under Pages with script errors. "
            + _SCRIPT_ERROR_ADVICE,
            revision=base.revision,
        )
        return True

    def _confirm_current(self, change: Change, base: Snapshot) -> None:
        if change.source is None:
            return
        if bool(change.artwork_notes):
            self.note(
                change.topic,
                "artwork_needed",
                change.title,
                "\n".join(change.artwork_notes),
                revision=base.revision,
            )
            return
        if bool(change.tooltip_diff):
            return
        self.baseline.confirm(change.source, base)
        self.note(
            change.topic,
            "current",
            change.title,
            revision=base.revision,
            game_id=change.source.identity[1],
            **({"class_id": change.source.item_class} if bool(change.source.item_class) else {}),
        )

    def _has_conflict(self, change: Change, base: Snapshot, previous: JournalEntry | None) -> bool:
        source = change.source
        if bool(source) and source.identity in self.baseline.records:
            if bool(conflicts := self.baseline.conflict(source, base, change.text)):
                confirmed = self.baseline.records[source.identity]
                self.note(
                    change.topic,
                    "conflict",
                    base.title,
                    f"Edited since {confirmed.build}: {', '.join(list(conflicts)[:8])}",
                    revision=base.revision,
                    game_id=source.identity[1],
                    confirmed_revision=confirmed.revision,
                    confirmed_build=confirmed.build,
                    conflicts=conflicts,
                    diff=article_diff(base.text, change.text),
                )
                return True
            if bool(bool(previous) and previous.saved):
                previous = None
        if (
            bool(previous)
            and previous.after != content_digest(base.text)
            and (bool(previous.saved) or base.revision != previous.revision)
        ):
            self.note(
                change.topic,
                "conflict",
                base.title,
                "Page changed after an earlier bot attempt",
                revision=base.revision,
                previous_revision=previous.saved or previous.revision,
                diff=article_diff(base.text, change.text),
            )
            return True
        return False

    def propose(self, change: Change) -> bool:
        base = change.base
        previous = self.last.get(change.title) if change.topic != "artwork" else None
        self._note_tooltip(change, base)
        if self._reject_script_error(change, base):
            return False
        if bool(change.source) and not change.edits_text and not bool(change.uploads):
            self._confirm_current(change, base)
            return False
        if self._has_conflict(change, base, previous):
            return False
        source = change.source
        plan = PlanRow(
            topic=change.topic,
            site=self.site.api,
            title=base.title,
            source_title=source.title if (bool(source) and source.title != base.title) else "",
            identity=source.identity[1] if bool(source) else "",
            page_id=base.page_id,
            revision=base.revision,
            before=base.text,
            after=change.text,
            uploads=change.uploads,
            reuse_icon=change.reuse_icon,
            shared_icon=change.shared_icon,
            artwork_notes=change.artwork_notes,
        )
        line = msgspec.json.encode(plan).decode("utf-8") + "\n"
        written = self.plan.write(line)
        if written != len(line):
            raise OSError("Incomplete plan write")
        self.note(change.topic, plan.status.lower(), base.title, revision=base.revision)
        return True

    def record(self, entry: Mapping[str, object]) -> JournalEntry:
        """Flush the attempt to disk before a network write, including PNGs.

        Returns:
            The recorded journal entry.

        Raises:
            RuntimeError: Raised for invalid or unsupported input."""
        if self.journal is None:
            msg = "Cannot publish from a preview"
            raise RuntimeError(msg)
        row = dict(entry)
        row["approval"] = self.approval
        row["run"] = self.directory.name
        title = row.get("title")
        if not isinstance(title, str):
            msg = "Invalid journal entry"
            invalid_value(msg)
        recorded = JournalEntry(row)
        self.plan.flush()
        _append(self.journal, row)
        self.journal.flush()
        os.fsync(self.journal.fileno())
        self.attempts[title] = self.last[title] = recorded
        return recorded

    def checkpoint(self, change: Change) -> None:
        _ = self.record(
            {
                "topic": change.topic,
                "title": change.title,
                "page_id": change.base.page_id,
                "revision": change.base.revision,
                "model": change.base.model,
                "before": content_digest(change.base.text),
                "after": content_digest(change.text),
                "saved": None,
            }
        )

    def confirm(
        self,
        page: Snapshot,
        *,
        source: Draft | None = None,
        issue: tuple[str, str] | None = None,
        script_error: bool = False,
        recovered: bool = False,
    ) -> None:
        entry = self.attempts[page.title]
        topic = entry.topic
        outcome = issue[0] if bool(issue) else "verified"
        row = dict(entry)
        row["page_id"] = page.page_id
        row["saved"] = page.revision
        row["status"] = outcome
        if script_error:
            row["script_error"] = True
        else:
            removed = row.pop("script_error", None)
            del removed
        stored = self.record(row)
        if script_error:
            self.script_error_holds[page.page_id] = stored
        else:
            held = self.script_error_holds.pop(page.page_id, None)
            del held
        if bool(not bool(issue) and source):
            self.baseline.confirm(source, page)
        self.note(
            topic,
            "current" if recovered else "saved",
            page.title,
            revision=entry.revision,
            new_revision=page.revision,
        )
        if bool(issue):
            self.note(
                topic,
                issue[0],
                page.title,
                f"Saved revision {page.revision}. {issue[1]}",
                revision=page.revision,
            )

    def upload(self, file: Upload, *, verified: bool) -> None:
        _ = self.record(
            {
                "topic": "artwork",
                "title": "File:" + file.name,
                "after": file.sha256,
                "sha1": file.sha1,
                "status": "verified" if verified else "attempted",
                "saved": None,
            }
        )
        if verified:
            self.note("artwork", "verified", file.name, sha256=file.sha256)
            self.coverage.flush()

    def recheck_script_errors(self, api: WikiAPI, titles: set[str] | None = None) -> None:
        """Clear a saved script-error hold only when the live category is clear."""
        journal = self.journal
        if journal is None or not bool(self.script_error_holds):
            return
        held = sorted(
            (
                (pid, e)
                for pid, e in self.script_error_holds.items()
                if titles is None or (isinstance(e.get("title"), str) and e["title"] in titles)
            ),
            key=lambda item: str(item[1].get("title", "")),
        )
        if not bool(held):
            return
        errors: set[str] = set()
        held_titles: list[str] = []
        for _, entry in held:
            entry_title = entry.get("title")
            if isinstance(entry_title, str):
                held_titles.append(entry_title)
        pages = api.snapshots(held_titles, script_errors=errors)
        changed = False
        for page_id, entry in held:
            title = entry.get("title")
            if not isinstance(title, str):
                continue
            page = pages.get(title)
            if page is None or page.title in errors or page.page_id != entry.get("page_id"):
                continue
            cleared = entry.without("script_error")
            self.last[title] = cleared
            removed_hold = self.script_error_holds.pop(page_id, None)
            del removed_hold
            _append(journal, cleared.to_row())
            changed = True
        if changed:
            journal.flush()

    def report(self, *, completed: bool) -> None:
        self.metadata["causes"] = dict(self.causes.most_common())
        self.metadata["completed"] = completed
        self.metadata["finished"] = datetime.now(UTC).isoformat()
        raw_report = json.dumps(self.metadata, indent=2, ensure_ascii=False) + "\n"
        with atomic_output(self.directory / "report.json") as path:
            written = path.write_text(raw_report, encoding="utf-8")
            if written != len(raw_report):
                raise OSError("Incomplete report write")

    def finish(self, *, completed: bool) -> int:
        for stream in (self.coverage, self.todos, self.plan):
            stream.flush()
        self.report(completed=completed)
        totals: Counter[str] = Counter()
        for topic, counts in self.counts.items():
            totals.update(counts)
            _emit(f"{topic} · " + " · ".join(f"{n:,} {key}" for key, n in counts.items()))
        _emit(f"PoE {self.site.game} {self.build} · {totals['saved']:,} saved · {self.directory}")
        failed = (
            not completed
            or totals["error"] > 0
            or totals["conflict"] > 0
            or totals["blocked"] > 0
            or totals["pending"] > 0
        )
        if not self.publish and not failed:
            if "snapshot" in self.metadata:
                _emit("Snapshot preview only. Publishing requires fresh wiki revisions.")
            else:
                _emit(
                    f'Preview only. Review the proposed changes with pypoe wiki review "{self.directory}"'
                )
        return int(failed)
