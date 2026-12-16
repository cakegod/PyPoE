"""Per-run coverage and durable, build-scoped recovery for a patch rollout."""

import json
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

from PyPoE import __version__
from PyPoE.support.atomic import atomic_output
from PyPoE.wiki.poe2.publishing.release import new_run_name, run_name
from PyPoE.wiki.poe2.publishing.release.contracts import Projection
from PyPoE.wiki.poe2.publishing.release.selection import Upload
from PyPoE.wiki.poe2.publishing.release.state import Baseline
from PyPoE.wiki.poe2.publishing.update_api import API_URL, Snapshot, WikiAPI
from PyPoE.wiki.wikitext import content_digest

_SCRIPT_ERROR_ADVICE = "Check the rendered page and Cargo indexing before continuing."


@dataclass(frozen=True, slots=True)
class Change:
    topic: str
    base: Snapshot
    text: str
    source: Projection | None = None
    uploads: tuple[Upload, ...] = ()
    artwork_notes: tuple[str, ...] = ()
    shared_icon: str = ""
    reuse_icon: Upload | None = None
    tooltip_diff: str = ""

    @property
    def edits_text(self) -> bool:
        return self.base.missing or self.base.text != self.text

    @property
    def title(self) -> str:
        return self.base.title

    @property
    def summary(self) -> str:
        if self.topic == "site":
            return "install game data readers"
        if self.topic == "data":
            return (
                "activate client tables" if self.title.endswith("/catalog") else "stage client data"
            )
        return ("create " if self.base.missing else "update ") + self.topic + " from client data"


def _append(stream: TextIO, row: dict) -> None:
    stream.write(json.dumps(row, ensure_ascii=False) + "\n")


class ReleaseLog(ExitStack):
    """Plans never contain credentials. Store old revisions before sending edits."""

    def __init__(self, root: Path, build: str, publish: bool, *, run_id: str | None = None) -> None:
        super().__init__()
        self.build = build
        self.publish = publish
        name = new_run_name() if run_id is None else run_name(run_id)
        self.directory = root / build / name
        try:
            self.directory.mkdir(parents=True)
        except FileExistsError:
            raise ValueError(
                f"Run already exists: {self.directory}. Choose a new --run-id."
            ) from None
        self.baseline = self.enter_context(closing(Baseline(root, build, publish)))
        self.counts: dict[str, Counter[str]] = defaultdict(Counter)
        self.metadata: dict[str, object] = {
            "wiki": API_URL,
            "build": build,
            "run_id": name,
            "pypoe_version": __version__,
            "mode": "publish" if publish else "preview",
            "counts": self.counts,
        }
        self.coverage, self.todos, self.plan = (
            self.enter_context((self.directory / name).open("x", encoding="utf-8"))
            for name in ("coverage.jsonl", "todos.jsonl", "plan.jsonl")
        )
        self.last: dict[str, dict] = {}
        self.script_error_holds: dict[int, dict] = {}
        self.history = self.directory.parent / "edits.jsonl"
        if self.history.exists():
            with self.history.open(encoding="utf-8") as history:
                for line in history:
                    entry = json.loads(line)
                    self.last[entry["title"]] = entry
                    if entry.get("saved") is None:
                        continue
                    if entry.get("script_error"):
                        self.script_error_holds[entry["page_id"]] = entry
                    else:
                        self.script_error_holds.pop(entry["page_id"], None)
        self.journal = (
            self.enter_context(self.history.open("a", encoding="utf-8")) if publish else None
        )

    def note(self, topic: str, status: str, title: str, reason: str = "", **detail) -> None:
        self.counts[topic][status] += 1
        row = {"topic": topic, "title": title, "status": status, **detail}
        if reason:
            row["reason"] = reason
        _append(self.coverage, row)
        if status in {
            "error",
            "conflict",
            "review",
            "missing",
            "todo",
            "blocked",
            "unmatched",
            "artwork_needed",
        }:
            _append(self.todos, row)

    def propose(self, change: Change) -> bool:
        base = change.base
        previous = self.last.get(change.title)
        if change.tooltip_diff:
            self.note(
                change.topic,
                "review",
                change.title,
                "Item text differs from the client. Check the values and preserve editor notes. "
                "These fields are excluded from the proposed changes.",
                revision=base.revision,
                diff=change.tooltip_diff,
            )
        if not change.edits_text and (held := self.script_error_holds.get(base.page_id)):
            self.note(
                change.topic,
                "error",
                base.title,
                f"Saved revision {held['saved']} was listed under Pages with script errors. "
                + _SCRIPT_ERROR_ADVICE,
                revision=base.revision,
            )
            return False
        if change.source and not change.edits_text and not change.uploads:
            if change.artwork_notes:
                self.note(
                    change.topic,
                    "artwork_needed",
                    change.title,
                    "\n".join(change.artwork_notes),
                    revision=base.revision,
                )
                return False
            if change.tooltip_diff:
                return False
            self.baseline.confirm(change.source, base)
            self.note(change.topic, "current", change.title, revision=base.revision)
            return False
        if change.source and change.source.identity in self.baseline.records:
            if reason := self.baseline.conflict(change.source, base, change.text):
                self.note(change.topic, "conflict", base.title, reason, revision=base.revision)
                return False
            if previous and previous.get("saved"):
                previous = None
        if (
            previous
            and previous["after"] != content_digest(base.text)
            and (previous.get("saved") or base.revision != previous["revision"])
        ):
            self.note(
                change.topic,
                "conflict",
                base.title,
                "Page changed after an earlier bot attempt",
                revision=base.revision,
            )
            return False
        _append(
            self.plan,
            {
                "topic": change.topic,
                "title": base.title,
                **(
                    {"source_title": change.source.title}
                    if change.source and change.source.title != base.title
                    else {}
                ),
                "page_id": base.page_id,
                "revision": base.revision,
                "before": base.text,
                "after": change.text,
                **(
                    {"uploads": [asdict(file) for file in change.uploads]} if change.uploads else {}
                ),
                **({"reuse_icon": asdict(change.reuse_icon)} if change.reuse_icon else {}),
                **({"shared_icon": change.shared_icon} if change.shared_icon else {}),
                **({"artwork_notes": change.artwork_notes} if change.artwork_notes else {}),
            },
        )
        status = "create" if base.missing else "update" if change.edits_text else "artwork"
        self.note(change.topic, status, base.title, revision=base.revision)
        return True

    def checkpoint(
        self, change: Change, saved: Snapshot | None = None, *, script_error: bool = False
    ) -> None:
        if self.journal is None:
            raise RuntimeError("Cannot publish from a preview")
        base = change.base
        entry = {
            "run": self.directory.name,
            "topic": change.topic,
            "title": base.title,
            "page_id": saved.page_id if saved else base.page_id,
            "revision": base.revision,
            "after": content_digest(change.text),
            "saved": saved.revision if saved else None,
            **({"script_error": True} if script_error else {}),
        }
        self.plan.flush()
        _append(self.journal, entry)
        self.journal.flush()
        self.last[base.title] = entry
        if saved:
            if script_error:
                self.script_error_holds[entry["page_id"]] = entry
            else:
                self.script_error_holds.pop(entry["page_id"], None)
            if change.source and not script_error:
                self.baseline.confirm(change.source, saved)
            self.note(
                change.topic,
                "saved",
                base.title,
                revision=base.revision,
                new_revision=saved.revision,
            )
            if script_error:
                self.note(
                    change.topic,
                    "error",
                    base.title,
                    f"Saved revision {saved.revision}. The wiki lists this page under Pages with script errors. "
                    + _SCRIPT_ERROR_ADVICE,
                    revision=saved.revision,
                )

    def recheck_script_errors(self, api: WikiAPI) -> None:
        """Clear a saved script-error hold only when the live category is clear."""
        journal = self.journal
        if journal is None or not self.script_error_holds:
            return
        held = sorted(self.script_error_holds.items(), key=lambda item: item[1]["title"])
        errors: set[str] = set()
        pages = api.snapshots([entry["title"] for _, entry in held], script_errors=errors)
        changed = False
        for page_id, entry in held:
            title = entry["title"]
            page = pages.get(title)
            if page is None or page.title in errors or page.page_id != entry["page_id"]:
                continue
            cleared = {key: value for key, value in entry.items() if key != "script_error"}
            self.last[title] = cleared
            self.script_error_holds.pop(page_id, None)
            _append(journal, cleared)
            changed = True
        if changed:
            journal.flush()

    def finish(self, completed: bool) -> int:
        for stream in (self.coverage, self.todos, self.plan):
            stream.flush()
        self.metadata["completed"] = completed
        self.metadata["finished"] = datetime.now(UTC).isoformat()
        with atomic_output(self.directory / "report.json") as path:
            path.write_text(
                json.dumps(self.metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        totals: Counter[str] = Counter()
        for topic, counts in self.counts.items():
            totals.update(counts)
            print(f"{topic} · " + " · ".join(f"{n:,} {key}" for key, n in counts.items()))
        print(f"PoE 2 {self.build} · {totals['saved']:,} saved · {self.directory}")
        failed = (
            not completed or totals["error"] > 0 or totals["conflict"] > 0 or totals["blocked"] > 0
        )
        if not self.publish and not failed:
            if "snapshot" in self.metadata:
                print("Snapshot preview only. Publishing requires fresh wiki revisions.")
            else:
                print(
                    "Preview only. 'pypoe release publish' compares again before writing eligible changes."
                )
        return int(failed)
