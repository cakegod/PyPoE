"""Local wiki copies and review history. Opening either never contacts the wiki."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime
from pathlib import Path

from PyPoE.tui.app import _literal
from PyPoE.tui.choices import Choices, LocalPath
from PyPoE.tui.chrome import topic_kind
from PyPoE.tui.controls import Confirm
from PyPoE.tui.review import Pages, ReviewScreen
from PyPoE.tui.runner import stop_progress
from PyPoE.wiki.poe2.publishing.release import TOPICS, new_run_name
from PyPoE.wiki.poe2.publishing.release.review import Review


def metadata(folder: Path) -> dict:
    report = folder / "report.json"
    try:
        if report.is_file() and not report.is_symlink():
            record = json.loads(report.read_bytes())
            if isinstance(record, dict):
                return record
    except (OSError, ValueError):
        pass
    return {}


def timestamp(folder: Path, field: str | None) -> str:
    try:
        return datetime.fromisoformat(field or "").astimezone().strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError, OverflowError, OSError):
        return folder.name


def copy_label(path: Path) -> str:
    report = metadata(path.parent)
    date = timestamp(path.parent, report.get("last_read"))
    return date if report else path.name


class WikiCopies(Choices):
    kind = "copies"
    heading = "Offline copies"
    prompt = "Filter downloads and imports"
    help_text = (
        "A copy contains English PoE2Wiki page text and revision numbers, not game data. "
        "Use it for repeated comparisons without a connection. It cannot be published from.\n\n"
        "Download reads public pages without a login. Import copies a PyPoE wiki audit file "
        "(.jsonl or .jsonl.gz) and checks it offline. Esc stops either operation. Neither operation edits the wiki. "
        "Imported files may omit pages; a missing page in a copy might exist online.\n\n"
        "Copies are kept in wiki-copies/ in the launch folder. To download on another computer, "
        "run pypoe wiki audit --live --output-dir audit and transfer audit/pages.jsonl.gz."
    )

    def __init__(self) -> None:
        super().__init__()
        self.root = Path("wiki-copies").absolute()
        self.files: dict[str, Path] = {}

    def on_mount(self) -> None:
        self.scan()

    def scan(self) -> None:
        self.files.clear()
        self.rows = []
        for path in sorted(self.root.glob("*/pages.jsonl.gz"), reverse=True):
            if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
                continue
            report = metadata(path.parent)
            count = report.get("pages")
            if type(count) is not int or count < 1:
                continue
            when = timestamp(path.parent, report.get("last_read"))
            kind = "Downloaded" if report.get("source") == "live" else "Imported · coverage unknown"
            key = str(len(self.files))
            self.files[key] = path
            self.rows.append(
                (
                    key,
                    f"{when} · {count:,} {'page' if count == 1 else 'pages'} · {kind}",
                    "offline copy",
                )
            )
        self.refresh_choices()

    def refresh_choices(self) -> None:
        offline = self.app.session.offline
        self.info.update(
            "Saved English pages for offline comparisons. "
            + (
                "Restart without --offline to download, or import a copy."
                if offline
                else "No login needed. No wiki edits."
            )
        )
        rows = list(self.rows)
        if not offline:
            if self.app.session.wiki_copy:
                rows.append(("live", "Use live wiki for future comparisons", "source online"))
            rows.append(("download", "Download English PoE2Wiki…", "live refresh snapshot"))
        rows.append(("import", "Import a wiki audit file…", "pages.jsonl.gz snapshot file offline"))
        self.render_choices(rows, "Choose a copy" if self.files else "No copies saved yet")

    def action_back(self) -> None:
        if self.actions.disabled and self.app.write_task:
            self.keys.update("Stopping…")
            stop_progress(self.app.write_task)
        else:
            super().action_back()

    def choose(self, key: str) -> None:
        self.search.value = ""
        self.search.display = False
        if key == "import":
            self.app.push_screen(
                LocalPath(
                    "Wiki audit file",
                    "Use pages.jsonl.gz from a PyPoE wiki audit. This saves a local copy; no network access.",
                ),
                self.import_file,
            )
        elif key == "live" and not self.app.session.offline:
            self.app.session.wiki_copy = None
            self.app.notify("Live wiki selected. Each comparison requires approval.")
            self.dismiss()
        elif key == "download":
            self.app.push_screen(
                Confirm(
                    "Download English PoE2Wiki?",
                    "Read public English PoE2Wiki pages over the internet and save them locally. This may take a while. No wiki edits.",
                    "Download now",
                ),
                lambda yes: self.start(None) if yes else None,
            )
        elif key in self.files:
            self.app.session.wiki_copy = self.files[key]
            self.dismiss(self.files[key])

    def import_file(self, path: Path | None) -> None:
        if path is not None:
            if not path.is_file():
                self.problem("Choose an existing wiki audit file.")
                return
            self.start(path)

    def start(self, path: Path | None) -> None:
        if self.app.write_task or (path is None and self.app.session.offline):
            return
        self.actions.disabled = True
        self.status.remove_class("error")
        self.keys.update("Esc Stop  No wiki edits")
        self.app.write_task = asyncio.create_task(self.capture(path))

    async def capture(self, path: Path | None) -> None:
        folder = self.root / new_run_name()
        source = (
            ("--offline", "--wiki-snapshot", str(path))
            if path
            else ("--live", "--cache-file", str(self.root / "revisions.sqlite"))
        )
        try:
            with self.status.activity(
                "Checking imported pages" if path else "Downloading English pages"
            ):
                result = await self.app.runner(
                    ("wiki", "audit", *source, "--output-dir", str(folder)), durable=True
                )
            self.scan()
            if result.returncode or folder / "pages.jsonl.gz" not in self.files.values():
                raise ValueError(
                    _literal(result.stderr) or "No pages saved. Check the source and try again."
                )
            self.status.show("Copy saved. Choose it to use for comparisons.", "success")
        except asyncio.CancelledError:
            self.status.show(
                "Import stopped." if path else "Download stopped. Cached batches kept.", "warning"
            )
        except (ValueError, RuntimeError, OSError) as exc:
            self.problem(str(exc) or "Could not save this copy.")
        finally:
            self.app.write_task = None
            self.actions.disabled = False
            self.refresh_choices()
            self.actions.focus()
            self.keys.update("Enter Use copy  F1 Help  Esc Back")


class History(Choices):
    kind = "history"
    heading = "Review history"
    prompt = "Filter by topic, version or date"
    help_text = (
        "Open a comparison to read differences or continue marking changes. Saved reviews restore "
        "your marks. Choose Resume review to recheck marked articles live before publishing.\n\n"
        "History looks in releases/ under the launch folder. Choose another reports folder for custom locations."
    )

    def __init__(self, topic: str = "", build: str = "") -> None:
        super().__init__()
        self.topic, self.build = topic, build
        self.files: dict[str, tuple[Path, Path | None]] = {}

    def on_mount(self) -> None:
        self.root = self.app.session.reports
        self.scan()

    def scan(self) -> None:
        self.files.clear()
        self.kinds: dict[str, str] = {}
        self.rows = []
        for report in sorted(self.root.glob("*/*/report.json"), reverse=True):
            folder = report.parent
            if folder.is_symlink() or folder.parent.is_symlink():
                continue
            record = metadata(folder)
            topics = record.get("topics")
            if (
                record.get("mode") != "preview"
                or not isinstance(topics, list)
                or record.get("run_id") != folder.name
            ):
                continue
            build = record.get("build")
            if (
                not isinstance(build, str)
                or not build
                or not all(isinstance(t, str) for t in topics)
            ):
                continue
            if self.topic and (topics != [TOPICS[self.topic]] or build != self.build):
                continue
            when = timestamp(folder, record.get("finished"))
            source = "offline" if "snapshot" in record else "live"
            label = f"{', '.join(topics)} · {build} · {when} · {source}"
            if not record.get("completed"):
                label += " · incomplete"
            kind = next(
                (topic_kind(k) for k, v in TOPICS.items() if topics == [v] and k != "todo"),
                self.kind,
            )
            if not self.topic:
                self.add(folder, None, label, kind)
            for path in sorted(folder.glob("reviewed*.jsonl"), reverse=True):
                if path.is_file() and not path.is_symlink():
                    suffix = path.stem.removeprefix("reviewed").strip("-") or "1"
                    self.add(folder, path, f"Saved review {suffix} · {label}", kind)
        self.refresh_choices()

    def choice_kind(self, key: str) -> str:
        return self.kinds.get(key, super().choice_kind(key))

    def add(self, folder: Path, path: Path | None, label: str, kind: str) -> None:
        key = str(len(self.files))
        self.files[key] = folder, path
        self.kinds[key] = kind
        self.rows.append((key, label, "comparison" if path is None else "selection"))

    def refresh_choices(self) -> None:
        self.info.update(
            "Choose saved changes for this topic and version."
            if self.topic
            else "Reopen a comparison or restore your saved marks. No network access."
        )
        rows = list(self.rows)
        if self.topic:
            rows.append(("file", "Use another saved review file…", "reviewed.jsonl"))
        rows.append(("root", "Choose another reports folder…", "history releases"))
        self.render_choices(rows, "Reviews" if self.rows else "No matching reviews yet")

    def set_root(self, path: Path | None) -> None:
        if path is not None:
            if not path.is_dir():
                self.problem("Choose the reports folder containing game versions.")
                return
            self.root = self.app.session.reports = path
            self.search.value = ""
            self.status.update("")
            self.scan()

    def choose(self, key: str) -> None:
        if key == "root":
            self.app.push_screen(
                LocalPath(
                    "Reports folder",
                    "Select the folder containing version folders.",
                    str(self.root),
                ),
                self.set_root,
            )
        elif key == "file":
            self.app.push_screen(
                LocalPath("Saved review file", "Choose reviewed.jsonl from a previous comparison."),
                self.use_file,
            )
        else:
            folder, path = self.files[key]
            if self.topic:
                self.use_file(path)
            else:
                self.run_worker(self.open_review(folder, path), exclusive=True)

    def use_file(self, path: Path | None) -> None:
        if path is not None:
            if not path.is_file():
                self.problem("Choose an existing saved review file.")
                return
            self.dismiss(path)

    async def open_review(self, folder: Path, path: Path | None) -> None:
        try:
            review = await asyncio.to_thread(Review.read, folder)
            marked = await asyncio.to_thread(review.restore, path) if path else set()
            if self.is_active:
                self.app.push_screen(
                    ReviewScreen(
                        review,
                        int(
                            any(
                                d.status in {"error", "conflict", "blocked"}
                                for d in review.problems
                            )
                        ),
                        history=True,
                        saved_path=path,
                        marked=marked,
                    ),
                    lambda _: self.scan(),
                )
        except (OSError, ValueError, TypeError) as exc:
            self.app.push_screen(Pages("Could not reopen review", str(exc)))
