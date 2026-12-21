"""Local wiki copies and review history. Opening either never contacts the wiki."""

import asyncio
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Literal, TypeGuard, final, override

import msgspec

from pypoe.export.catalog import comparisons
from pypoe.tui.apptypes import CallbackFlag, app_of
from pypoe.tui.calls import require_scheduled
from pypoe.tui.choices import Choices, LocalPath
from pypoe.tui.chrome import NavigationLabel, topic_kind
from pypoe.tui.controls import Confirm
from pypoe.tui.preview import literal
from pypoe.tui.readout import Readout, plain_text
from pypoe.tui.review import ReviewScreen, SelectionReader
from pypoe.tui.runner import stop_progress
from pypoe.wiki.release import new_run_name
from pypoe.wiki.release.report import valid_counts
from pypoe.wiki.release.review import Decision, Review, SavedSelection
from pypoe.wiki.sites import POE2, Site


def _is_object_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _object_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _string_list(value: object) -> TypeGuard[list[str]]:
    return _object_list(value) and all(isinstance(item, str) for item in value)


def metadata(folder: Path) -> dict[str, object]:
    report = folder / "report.json"
    try:
        if report.is_file() and not report.is_symlink():
            record = msgspec.json.decode(report.read_bytes(), type=object)
            if _is_object_dict(record):
                return record
    except OSError, ValueError, RecursionError:
        pass
    return {}


def local_time(field: object) -> datetime | None:
    try:
        return datetime.fromisoformat(field).astimezone() if isinstance(field, str) else None
    except ValueError, TypeError, OverflowError, OSError:
        return None


def timestamp(folder: Path, field: object) -> str:
    when = local_time(field)
    return when.strftime("%Y-%m-%d %H:%M") if bool(when) else folder.name


CopyChoice = Path | Literal["live"] | None


def _linked(path: Path) -> bool:
    """Reject a selected folder and its direct parent, not higher ancestors.

        Normal home paths can contain symlinks higher in the tree. The direct root
        and parent are the local trust boundary used for copies and history.

    Returns:
        The computed value.
    """
    return path.is_symlink() or path.parent.is_symlink()


def _root_problem(
    path: Path,
    *,
    allow_missing: bool,
    link_message: str,
    folder_message: str,
) -> str | None:
    if _linked(path):
        return link_message
    if (path.exists() and not path.is_dir()) if allow_missing else not path.is_dir():
        return folder_message
    return None


def available_copy(path: Path | None, *, root: Path | None = None) -> bool:
    """A selected copy must still be a regular file in its own folder.

    Returns:
        The computed value.
    """
    try:
        return bool(
            path
            and not _linked(path)
            and not (bool(root) and path.is_relative_to(root) and _linked(root))
            and path.is_file()
        )
    except OSError:
        return False


def copy_label(path: Path) -> str:
    report = metadata(path.parent)
    date = timestamp(path.parent, report.get("last_read"))
    return date if bool(report) else path.name


class _LibraryChoices[Entry](Choices):
    """Reset library state, collect rows, then refresh the visible choices."""

    files: dict[str, Entry]
    rows: list[tuple[str, str, str]]

    def __init__(self) -> None:
        super().__init__()
        self.files = {}
        self.rows = []

    def scan(self) -> None:
        self.files.clear()
        self.rows = []
        self.collect_rows()
        self.refresh_choices()

    def collect_rows(self) -> None:
        raise NotImplementedError

    def add_row(self, key: str, label: str, aliases: str) -> None:
        self.rows.append((key, label, aliases))


@final
class WikiCopies(_LibraryChoices[Path]):
    DEFAULT_CSS = "WikiCopies.compact #info { display: none; }"
    kind = "copies"
    heading = "Offline copies"
    prompt = "Filter downloads and imports"
    guide = (
        "A copy contains English wiki page text and revision numbers. "
        "Use it for repeated comparisons without a connection. It cannot be published from.\n\n"
        "Download reads public pages using the account shown at confirmation. Import checks a PyPoE wiki audit file "
        "(.jsonl or .jsonl.gz) offline. Esc stops either operation. Neither operation edits the wiki. "
        "Imported files may omit pages that exist online.\n\n"
        "Copies are kept in wiki-copies/ in the launch folder. To download on another computer, "
        "run pypoe wiki audit --game {game} --live --output-dir audit and transfer the audit folder."
    )

    def __init__(self, *, for_comparison: bool = False, current: CopyChoice = None) -> None:
        super().__init__()
        self.for_comparison = for_comparison
        self.current = current
        if for_comparison:
            self.heading = "Comparison source"
        self.files: dict[str, Path] = {}
        self.import_path: Path | None = None
        self.copy_error = ""
        self.root_problem: str | None = None
        self.site: Site = POE2
        self.root = Path()

    def _refresh_help_text(self) -> None:
        guide = self.guide.format(game=self.site.game)
        problem = self.root_problem or self.copy_error
        self.help_text = f"{problem}\n\n{guide}" if bool(problem) else guide

    def show_error(self, summary: str, details: str) -> None:
        self.copy_error = plain_text(details)
        self._refresh_help_text()
        self.status.show(summary, "error")

    @override
    def on_mount(self) -> None:
        self.site = app_of(self).session.source.site
        self._refresh_help_text()
        self.root = app_of(self).session.copies_root
        if not self.for_comparison:
            self.current = app_of(self).session.wiki_copy
        self.scan()

    @staticmethod
    def _root_problem(path: Path) -> str | None:
        return _root_problem(
            path,
            allow_missing=True,
            link_message="The copies folder cannot be a link. Choose a local folder.",
            folder_message="The copies path is not a folder.",
        )

    @override
    def collect_rows(self) -> None:
        self.root_problem = self._root_problem(self.root)
        self._refresh_help_text()
        if bool(self.root_problem):
            return
        for path in sorted(self.root.glob("*/pages.jsonl.gz"), reverse=True):
            if not available_copy(path, root=self.root):
                continue
            report = metadata(path.parent)
            count = report.get("pages")
            if type(count) is not int or count < 1 or report.get("wiki", POE2.api) != self.site.api:
                continue
            when = timestamp(path.parent, report.get("last_read"))
            kind = "Downloaded" if report.get("source") == "live" else "Imported · coverage unknown"
            key = str(len(self.files))
            self.files[key] = path
            self.add_row(
                key,
                f"{when} · {count:,} {'page' if count == 1 else 'pages'} · {kind}",
                "offline copy",
            )

    @override
    def refresh_choices(self) -> None:
        offline = app_of(self).session.offline
        scope = "this comparison" if self.for_comparison else "future comparisons in this session"
        self.info.update(
            f"Choose the source for {scope}."
            + (" Offline mode allows imports only." if offline else "")
        )
        rows = list(self.rows)
        if not offline:
            if bool(self.for_comparison or app_of(self).session.wiki_copy):
                rows.append(("live", self.site.live, "use live wiki source online"))
            rows.append(
                ("download", f"Download English {self.site.label}…", "live refresh snapshot")
            )
        rows.append(("import", "Import a wiki audit file…", "pages.jsonl.gz snapshot file offline"))
        current = next((key for key, path in self.files.items() if path == self.current), None)
        if self.current == "live" and not offline:
            current = "live"
        self.initial = current
        if bool(current):
            rows = [
                (key, label + (" · Current" if key == current else ""), aliases)
                for key, label, aliases in rows
            ]
        if bool(self.root_problem):
            self.status.show(self.root_problem, "error")
        self.render_choices(
            rows, "" if bool(bool(self.files) or self.root_problem) else "No copies saved yet"
        )

    @override
    def action_back(self) -> None:
        task = app_of(self).write_task
        if bool(self.actions.disabled and task):
            self.keys.update("Stopping…")
            stop_progress(task)
        else:
            super().action_back()

    @override
    def choose(self, key: str) -> None:
        if key == "import":
            require_scheduled(
                app_of(self).push_screen(
                    LocalPath(
                        "Wiki audit file",
                        "Use pages.jsonl.gz from a PyPoE wiki audit. No network access.",
                        str(self.import_path) if bool(self.import_path) else "",
                    ),
                    self.import_file,
                ),
                "screen change",
            )
        elif key == "live" and not app_of(self).session.offline:
            if not self.for_comparison:
                app_of(self).session.wiki_copy = None
            require_scheduled(self.dismiss("live"), "screen dismissal")
        elif key == "download":
            self._choose_download()
        elif key in self.files:
            path = self.files[key]
            if not available_copy(path, root=self.root):
                self.scan()
                self.show_error("Copy unavailable", f"{path} is missing or is a link.")
                return
            if not self.for_comparison:
                app_of(self).session.wiki_copy = path
            require_scheduled(self.dismiss(path), "screen dismissal")

    def _choose_download(self) -> None:
        reader = app_of(self).session.reader

        def approved(yes: CallbackFlag | None) -> None:
            if bool(yes) and self.is_active:
                if (
                    reader is not app_of(self).session.reader
                    or self.site != app_of(self).session.source.site
                ):
                    self.problem("Wiki account changed. Confirm the download again.")
                    return
                self.start(None)

        account = reader.user if bool(reader) else "Anonymous"
        require_scheduled(
            app_of(self).push_screen(
                Confirm(
                    f"Download English {self.site.label}?",
                    plain_text(
                        f"Account · {account}\n\nSave a local copy of public pages. This may take a while. No wiki edits."
                    ),
                    "Download now",
                ),
                approved,
            ),
            "screen change",
        )

    def import_file(self, path: Path | None) -> None:
        if path is not None:
            self.start(path)

    def start(self, path: Path | None) -> None:
        if bool(app_of(self).write_task) or (path is None and app_of(self).session.offline):
            return
        if path is not None:
            self.import_path = path
            if not available_copy(path):
                self.show_error("Import failed", f"Choose an existing wiki audit file: {path}")
                return
        self.copy_error = ""
        self.actions.disabled = self.search.disabled = True
        self.actions.display = False
        self.status = self.status.remove_class("error")
        self.row_actions.update("")
        self.keys.update("Esc Stop")
        app_of(self).write_task = asyncio.create_task(self.capture(path))

    async def capture(self, path: Path | None) -> None:
        folder = self.root / new_run_name()
        source = (
            ("--offline", "--wiki-snapshot", str(path))
            if bool(path)
            else (
                "--live",
                *(("--login-reader",) if bool(app_of(self).session.reader) else ()),
                "--cache-file",
                str(app_of(self).session.wiki_cache),
            )
        )
        try:
            await self._capture_work(path, folder, source)
        except asyncio.CancelledError:
            self.status.show(
                "Import stopped." if bool(path) else "Download stopped. Cached batches kept.",
                "warning",
            )
        except (ValueError, RuntimeError, OSError) as exc:
            summary = "Import failed" if bool(path) else "Download failed"
            self.show_error(summary, str(exc) or "Could not save this copy.")
        finally:
            app_of(self).write_task = None
            self.actions.display = True
            self.actions.disabled = self.search.disabled = False
            self.actions = self.actions.focus()
            self.update_keys()

    async def _capture_work(self, path: Path | None, folder: Path, source: tuple[str, ...]) -> None:
        if path is not None and not available_copy(path):
            msg = f"{path} is missing or is a link."
            raise ValueError(msg)
        if _linked(self.root):
            msg = f"Choose a copy directory that is not a link: {self.root}"
            raise ValueError(msg)
        with self.status.activity(
            "Checking imported pages" if bool(path) else "Downloading English pages", keys=self.keys
        ):
            result = await app_of(self).run_wiki_task(
                (
                    "wiki",
                    "audit",
                    *source,
                    "--game",
                    str(self.site.game),
                    "--output-dir",
                    str(folder),
                )
            )
        self.scan()
        saved = next(
            (key for key, path in self.files.items() if path == folder / "pages.jsonl.gz"), None
        )
        if bool(result.returncode) or saved is None:
            raise ValueError(
                literal(result.stderr) or "No pages saved. Check the source and try again."
            )
        if self.search.display:
            self.search.value = ""
            self.search.display = False
            self.refresh_choices()
        self.actions.restore(saved)
        if path is not None:
            self.import_path = None
        if self.for_comparison and self.is_active:
            self.choose(saved)
        else:
            self.status.show("Copy saved. Choose it to use for comparisons.", "success")


@final
class History(_LibraryChoices[tuple[Path, Path | None]]):
    DEFAULT_CSS = "History.compact #info { display: none; }"
    kind = "history"
    heading = "Review history"
    prompt = "Filter by topic, version or date"
    help_text = (
        "Open a comparison to read differences or continue marking changes. Saved reviews restore "
        "your marks. Choose Compare online to confirm a live recheck before publishing.\n\n"
        "Open publication results to verify previous writes online. Opening history itself stays offline."
    )

    def __init__(self) -> None:
        super().__init__()
        self.files: dict[str, tuple[Path, Path | None]] = {}
        self.labels: dict[str, NavigationLabel] = {}
        self.root_problem: str | None = None
        self.site: Site = POE2
        self.root = Path()
        self.reader: SelectionReader | None = None
        self.kinds: dict[str, str] = {}

    @override
    def on_mount(self) -> None:
        self.site = app_of(self).session.source.site
        self.root = self.site.state(app_of(self).session.reports)
        self.reader = SelectionReader(self.actions, self.status)
        self.scan()

    @staticmethod
    def _root_problem(path: Path) -> str | None:
        return _root_problem(
            path,
            allow_missing=False,
            link_message="Choose a reports folder that is not a link.",
            folder_message="Choose the reports folder containing game versions.",
        )

    def _run_context(self, record: dict[str, object], folder: Path) -> tuple[str, list[str]] | None:
        mode = record.get("mode")
        topics = record.get("topics", [] if mode == "verify" else None)
        if (
            not self.site.owns_report(record)
            or not isinstance(mode, str)
            or mode not in {"preview", "publish", "verify"}
            or not _string_list(topics)
            or record.get("run_id") != folder.name
        ):
            return None
        return mode, topics

    @override
    def collect_rows(self) -> None:
        self.kinds = {}
        self.labels.clear()
        self.root_problem = self._root_problem(self.root)
        if bool(self.root_problem):
            return
        runs: list[tuple[float, Path, str, str, object]] = []
        available = comparisons(self.site.game)
        for report in self.root.glob("*/*/report.json"):
            folder = report.parent
            if _linked(folder):
                continue
            record = metadata(folder)
            context = self._run_context(record, folder)
            if context is None:
                continue
            mode, topics = context
            build = record.get("build")
            if not isinstance(build, str) or not bool(build):
                continue
            finished = local_time(record.get("finished"))
            when = finished.strftime("%Y-%m-%d %H:%M:%S") if bool(finished) else folder.name
            source = {"publish": "Publication", "verify": "Verification"}.get(
                mode, "offline" if "snapshot" in record else "live"
            )
            label = " · ".join(filter(None, (", ".join(topics), build, when, source)))
            if record.get("completed") is not True or not valid_counts(record.get("counts")):
                label += " · incomplete"
            kind = next(
                (topic_kind(k) for k, v in available.items() if topics == [v] and k != "todo"),
                self.kind,
            )
            runs.append(
                (
                    finished.timestamp() if bool(finished) else float("-inf"),
                    folder,
                    label,
                    kind,
                    mode,
                )
            )
        duplicates = Counter(label for _, _, label, _, _ in runs)
        for _, folder, run_label, kind, mode in sorted(runs, reverse=True):
            label = run_label + (f" · {folder.name}" if duplicates[run_label] > 1 else "")
            self.add(folder, None, label, kind)
            if mode == "preview":
                self._add_saved(folder, label, kind)

    def _add_saved(self, folder: Path, label: str, kind: str) -> None:
        saved: list[tuple[int, Path]] = []
        for path in folder.glob("reviewed*.jsonl"):
            suffix = "1" if path.stem == "reviewed" else path.stem.removeprefix("reviewed-")
            if suffix.isdecimal() and path.is_file() and not path.is_symlink():
                saved.append((int(suffix), path))
        for number, path in sorted(saved, reverse=True):
            self.add(folder, path, f"Saved review {number} · {label}", kind)

    @override
    def choice_label(self, key: str, label: str) -> NavigationLabel:
        # Keep options fresh for event identity but don't restyle thousands
        # of unchanged labels on every keystroke. A rescan clears this cache.
        if key not in self.labels:
            self.labels[key] = super().choice_label(key, label)
        return self.labels[key]

    @override
    def choice_kind(self, key: str) -> str:
        return self.kinds.get(key, super().choice_kind(key))

    def add(self, folder: Path, path: Path | None, label: str, kind: str) -> None:
        key = str((path or folder).relative_to(self.root))
        self.files[key] = folder, path
        self.kinds[key] = kind
        self.add_row(key, label, "comparison" if path is None else "selection")

    @override
    def refresh_choices(self) -> None:
        if bool(self.root_problem):
            self.info.update(self.root_problem)
            self.status.show(self.root_problem, "error")
        else:
            self.info.update("Browse comparisons, saved marks and publication results offline.")
        rows = list(self.rows)
        rows.append(("root", "Choose another reports folder…", "history releases"))
        self.render_choices(rows, "Reviews" if bool(self.rows) else "No matching reviews yet")

    @override
    def resumed(self, *, appearance_changed: bool) -> None:
        if appearance_changed:
            self.labels.clear()
            self.refresh_choices()

    def set_root(self, path: Path | None) -> None:
        if path is not None:
            if bool(problem := self._root_problem(path)):
                self.problem(problem)
                return
            self.root = path
            self.search.value = ""
            self.search.display = False
            self.root_problem = None
            self.status.show(plain_text(f"Browsing {path}"))
            self.scan()
            self.actions.action_first()

    @override
    def choose(self, key: str) -> None:
        if key == "root":
            require_scheduled(
                app_of(self).push_screen(
                    LocalPath(
                        "Reports folder",
                        "Select the folder containing version folders.",
                        str(self.root),
                    ),
                    self.set_root,
                ),
                "screen change",
            )
        else:
            folder, path = self.files[key]
            if self.reader is not None:
                self.reader.open(
                    "Opening saved review…" if path else "Opening report…",
                    lambda: self.open_review(folder, path),
                    lambda opened: self.show_review(*opened),
                    lambda error: app_of(self).push_screen(
                        Readout("Could not reopen review", error)
                    ),
                )

    @staticmethod
    def open_review(
        folder: Path, path: Path | None
    ) -> tuple[Review, set[Decision], SavedSelection | None]:
        review = Review.read(folder, mode="preview" if bool(path) else None)
        if path is None:
            return review, set(), None
        marked, digest = review.restore(path)
        return review, marked, SavedSelection.from_marks(path, digest, marked)

    def show_review(
        self, review: Review, marked: set[Decision], saved: SavedSelection | None
    ) -> None:
        if bool(review.report) and not self.site.owns_report(review.report):
            self.problem("This review belongs to another wiki.")
            return
        screen = ReviewScreen(
            review,
            int(any(d.status in {"error", "conflict", "blocked"} for d in review.problems)),
            history=True,
            saved=saved,
            marked=marked,
        )

        def opened(_: object) -> None:
            self.scan()

        require_scheduled(app_of(self).push_screen(screen, opened), "screen change")
