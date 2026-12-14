"""Read the decisions of one local preview. Only load a diff when selected."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Input, Static

from PyPoE.cli.contract import ReleasePreview
from PyPoE.tui.app import Matches, plain_text
from PyPoE.tui.chrome import HeaderLine
from PyPoE.wiki.poe2.publishing.release import TOPICS
from PyPoE.wiki.poe2.publishing.release.review import Decision, Review

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


class Pages(Screen[None]):
    """Page long diffs and reports without sending them through the console buffer."""

    AUTO_FOCUS = "#messages"
    BINDINGS = [
        ("escape", "dismiss", "Back"),
        ("f2", "report", "Open report"),
        ("left", "page(-1)", "Previous"),
        ("right", "page(1)", "Next"),
    ]
    SIZE = 12000

    def __init__(self, title: str, data: str | Path, *, report: Path | None = None):
        super().__init__()
        self.heading = title
        self.data = data
        self.report = report
        self.offsets = [0]
        self.index = 0

    def compose(self) -> ComposeResult:
        self.heading_bar = Static(plain_text(self.heading), id="source", markup=False)
        yield self.heading_bar
        self.content_text = Static(markup=False)
        self.panel = VerticalScroll(self.content_text, id="messages")
        yield self.panel
        report = f"F2 {self.report.name}   " if self.report else ""
        yield Static(f"↑↓ Scroll   ←→ Page   {report}Esc Back", id="keys")

    def action_report(self) -> None:
        if self.report and not self.report.is_symlink():
            self.app.push_screen(Pages(str(self.report), self.report))

    def on_mount(self) -> None:
        self.action_page(0)

    def action_page(self, delta: int) -> None:
        index = self.index + delta
        if not 0 <= index < len(self.offsets):
            return
        start = self.offsets[index]
        try:
            if isinstance(self.data, Path):
                with self.data.open(encoding="utf-8") as stream:
                    stream.seek(start)
                    text = stream.read(self.SIZE)
                    end = stream.tell()
                    more = bool(stream.read(1))
            else:
                end = start + self.SIZE
                text = self.data[start:end]
                more = end < len(self.data)
        except (OSError, UnicodeError) as exc:
            self.content_text.update(plain_text(str(exc)))
            return
        self.index = index
        if more and len(self.offsets) == index + 1:
            self.offsets.append(end)
        self.panel.border_title = f"Page {index + 1}" + (" · More →" if more else "")
        content = Text(plain_text(text) or "This file is empty.")
        if isinstance(self.data, str):
            content.highlight_regex(r"(?m)^\+.*$", "#99e6a3")
            content.highlight_regex(r"(?m)^-.*$", "#ffbfb4")
        self.content_text.update(content)
        self.panel.scroll_home(animate=False)


class ReviewScreen(Screen[None]):
    app: Shell
    AUTO_FOCUS = "#results"
    DEFAULT_CSS = """
    ReviewScreen #info { max-height: 4; }
    ReviewScreen #warning { max-height: 2; padding: 0 1; }
    ReviewScreen.compact #info { max-height: 3; }
    ReviewScreen.compact #status { max-height: 2; }
    """
    BINDINGS = [
        ("escape", "back", "Back"),
        ("slash", "search", "Find title"),
        ("down", "browse", "Browse"),
        ("f2", "files", "Reports"),
        ("f5", "changes", "Changes"),
        ("space", "mark", "Mark article"),
        ("f6", "mark_filtered", "Mark filtered articles"),
        ("ctrl+s", "save_selection", "Save selection"),
        ("left", "page(-1)", "Previous"),
        ("right", "page(1)", "Next"),
    ]
    SIZE = 100

    def __init__(
        self,
        review: Review,
        exit_code: int,
        error: str = "",
        *,
        preview: ReleasePreview | None = None,
    ):
        super().__init__()
        self.review = review
        self.exit_code = exit_code
        self.error = error
        self.mode = "all"
        self.entries: list[Decision | Path] = []
        self.start = 0
        self.preview = preview
        self.chosen: set[Decision] = set()
        self.selectable = bool(
            preview
            and not exit_code
            and review.completed
            and review.directory == preview.directory
            and review.report.get("mode") == "preview"
            and review.report.get("build") == preview.patch
            and review.report.get("topics") == [TOPICS[preview.topic]]
            and all(
                entry.topic == TOPICS[preview.topic] and entry.selectable
                for entry in review.changes
            )
            and review.changes
        )

    def compose(self) -> ComposeResult:
        report = self.review.report
        mode = "Snapshot" if "snapshot" in report else "Live wiki" if report else "Preview"
        header = HeaderLine("Wiki updates")
        header.context.update(f"{mode} · {report.get('build', '')}")
        yield header
        if report.get("mode") == "publish":
            saved = sum(counts.get("saved", 0) for counts in report["counts"].values())
            info = f"{saved:,} verified saves · " + (
                "Check problems before retrying"
                if self.exit_code or not self.review.completed
                else "Check the live pages"
            )
        elif not self.review.completed:
            info = "Incomplete · Check the problems below"
        elif self.exit_code:
            info = "Complete with errors · Check problems"
        else:
            info = "Complete · Review before publishing"
        if "snapshot" in report:
            info += "\nA partial snapshot can show missing pages."
        yield Static(
            info,
            id="status",
            classes="error" if self.exit_code or not self.review.completed else "",
        )
        self.info = Static(plain_text(self.review.totals), id="info", markup=False)
        yield self.info
        issue = self.review.errors or (
            [self.error] if self.exit_code and not self.review.problems else []
        )
        if issue:
            yield Static(plain_text(issue[0]), id="warning", markup=False)
        self.results = Matches(id="results", markup=False)
        yield self.results
        self.search = Input(
            placeholder="Filter by title or status", id="query", select_on_focus=False
        )
        self.search.display = False
        yield self.search
        self.keys = Static(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.filter()

    def on_resize(self, event: events.Resize) -> None:
        self.set_class(event.size.height < 20, "compact")

    def action_search(self) -> None:
        self.search.display = True
        self.search.focus()

    def action_browse(self) -> None:
        self.results.focus()

    def on_input_submitted(self) -> None:
        self.action_browse()

    def on_input_changed(self) -> None:
        self.filter()

    def action_back(self) -> None:
        if self.app.write_task:
            return
        if self.search.display:
            self.search.value = ""
            self.search.display = False
            self.results.focus()
        elif self.mode != "all":
            self.switch("all")
        else:
            self.dismiss()

    def action_files(self) -> None:
        self.switch("files" if self.mode != "files" else "all")

    def action_changes(self) -> None:
        self.switch("changes" if self.mode != "changes" else "all")

    def action_mark(self) -> None:
        index = self.results.highlighted
        if (
            not self.selectable
            or not self.results.has_focus
            or index is None
            or self.app.write_task
        ):
            return
        entry = self.entries[self.start + index]
        if isinstance(entry, Decision) and entry.selectable:
            self.chosen.symmetric_difference_update([entry])
            self.redraw_selection()

    def action_mark_filtered(self) -> None:
        if not self.selectable or not self.results.has_focus or self.app.write_task:
            return
        rows = {e for e in self.entries if isinstance(e, Decision) and e.selectable}
        if rows <= self.chosen:
            self.chosen -= rows
        else:
            self.chosen |= rows
        self.redraw_selection()

    def redraw_selection(self) -> None:
        index = self.results.highlighted
        self.action_page(0)
        self.results.highlighted = index

    def action_save_selection(self) -> None:
        if self.selectable and self.preview and self.chosen and not self.app.write_task:
            self.app.write_task = asyncio.create_task(self.save_selection(self.preview))

    async def save_selection(self, preview: ReleasePreview) -> None:
        from PyPoE.tui.publish import PublishBatch

        try:
            chosen = frozenset(self.chosen)
            saved = await asyncio.to_thread(self.review.save_selection, chosen)
            if self.app.screen is self:
                self.app.push_screen(
                    PublishBatch(preview, saved, [d for d in self.review.changes if d in chosen])
                )
        except (OSError, RuntimeError, ValueError) as exc:
            self.app.push_screen(Pages("Could not save selection", str(exc)))
        finally:
            self.app.write_task = None

    def switch(self, mode: str) -> None:
        self.mode = mode
        self.search.value = ""
        self.search.display = False
        self.filter()
        self.results.focus()

    @staticmethod
    def label(entry: Decision | Path) -> str:
        if isinstance(entry, Path):
            return entry.name
        return f"{entry.status.capitalize():<10} {entry.title}"

    def filter(self) -> None:
        review = self.review
        if self.mode == "files":
            self.entries = [
                p for p in sorted(review.directory.glob("*")) if not p.is_symlink() and p.is_file()
            ]
            modules = review.directory / "modules"
            if not modules.is_symlink():
                self.entries.extend(
                    p for p in sorted(modules.glob("*.lua")) if not p.is_symlink() and p.is_file()
                )
        else:
            self.entries = [p for p in review.problems if self.mode != "changes" or p.has_diff]
            self.entries.extend(review.changes)
        if term := self.search.value.casefold().strip():
            self.entries = [e for e in self.entries if term in self.label(e).casefold()]
        self.start = 0
        self.action_page(0)

    def action_page(self, delta: int) -> None:
        start = self.start + self.SIZE * delta
        if start < 0 or (start and start >= len(self.entries)):
            return
        self.start = start
        visible = self.entries[start : start + self.SIZE]
        options = []
        for row in visible:
            label = self.label(row)
            if self.selectable and isinstance(row, Decision) and row.selectable:
                label = ("[x] " if row in self.chosen else "[ ] ") + label
            options.append(plain_text(label))
        self.results.set_options(options)
        self.results.highlighted = 0 if visible else None
        self.info.update(
            plain_text(str(self.review.directory) if self.mode == "files" else self.review.totals)
        )
        title = {"all": "Problems first", "changes": "Differences", "files": "Reports"}[self.mode]
        heading = f"{title} · {len(self.entries):,}"
        if self.selectable and self.mode != "files":
            heading += f" · {len(self.chosen):,} marked"
        if len(visible) < len(self.entries):
            heading += f" · {start + 1}-{start + len(visible)}"
        self.results.border_title = heading
        if not visible:
            self.results.border_subtitle = "No matches" if self.search.value else "No entries"
        else:
            self.results.border_subtitle = ""
        page = " ←→ Page " if len(visible) < len(self.entries) else ""
        toggle = "All" if self.mode == "changes" else "Changes"
        keys = f"Enter Open  / Find {page} F5 {toggle}  F2 Files  Esc Back"
        if self.selectable and self.mode != "files":
            keys += "\nSpace Mark  F6 Mark filtered  Ctrl+S Save batch"
        self.keys.update(keys)

    async def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if event.option is not self.results.highlighted_option:
            return
        entry = self.entries[self.start + event.option_index]
        if isinstance(entry, Path):
            self.app.push_screen(Pages(str(entry), entry))
            return
        try:
            detail = await asyncio.to_thread(entry.detail)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            detail = f"Could not read the record. {exc}"
        self.app.push_screen(Pages(self.label(entry), detail))
