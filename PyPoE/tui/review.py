"""Read the decisions of one local preview. Only load a diff when selected."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.content import Content
from textual.screen import Screen
from textual.widgets import Input, Static

from PyPoE.cli.contract import ReleasePreview
from PyPoE.tui.app import Matches, plain_text
from PyPoE.tui.chrome import HeaderLine, navigation_label
from PyPoE.tui.feedback import KeyBar, StatusLine, icon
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
        yield KeyBar(f"↑↓ Scroll   ←→ Page   {report}Esc Back", id="keys")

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
    help_text = "Open a category to see articles. Type to filter titles. Enter shows field changes and the raw diff. Space marks one change; Ctrl+A toggles all matching changes across every page. Ctrl+S saves locally. Tab moves to the marked-page actions. Choose Publish to check the list before confirming. F2 lists report files."
    AUTO_FOCUS = "#results"
    DEFAULT_CSS = """
    ReviewScreen #batch { height: auto; max-height: 2; }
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
        ("space", "mark", "Mark article"),
        ("ctrl+a", "mark_filtered", "Mark filtered articles"),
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
        history: bool = False,
        marked: set[Decision] | None = None,
    ):
        super().__init__()
        self.review = review
        self.exit_code = exit_code
        self.error = error
        self.publication = review.report.get("mode") == "publish"
        self.mode = "all" if self.publication else "changes" if marked else "summary"
        self.history = history
        self.entries: list[Decision | Path] = []
        self.start = 0
        self.preview = preview
        self.chosen = marked or set()
        topic = (
            review.changes[0].topic
            if history and review.changes
            else TOPICS[preview.topic]
            if preview
            else None
        )
        self.selectable = bool(
            (preview or history)
            and not exit_code
            and review.completed
            and (not preview or review.directory == preview.directory)
            and review.report.get("mode") == "preview"
            and isinstance(review.report.get("build"), str)
            and (not preview or review.report.get("build") == preview.patch)
            and review.report.get("topics") == [topic]
            and all(entry.topic == topic and entry.selectable for entry in review.changes)
            and review.changes
        )

    def compose(self) -> ComposeResult:
        report = self.review.report
        mode = "Offline copy" if "snapshot" in report else "Live wiki" if report else "Comparison"
        header = HeaderLine(
            "Review history" if self.history else "Wiki results",
            "history" if self.history else "wiki",
        )
        header.context.update(f"{mode} · {report.get('build', '')}")
        yield header
        if self.publication:
            saved = sum(counts.get("saved", 0) for counts in report["counts"].values())
            info = f"{saved:,} verified saves · " + (
                "Check problems before retrying"
                if self.exit_code or not self.review.completed or self.review.problems
                else "Check the live pages"
                if saved
                else "No edits needed"
            )
        elif not self.review.completed:
            info = "Incomplete · Check the problems below"
        elif self.exit_code:
            info = "Complete with errors · Check problems"
        else:
            info = "Comparison complete · No wiki edits"
        if report.get("discovery") == "quick":
            info += "\nQuick: renamed or duplicate pages may be missed."
        elif isinstance(index := report.get("item_index"), dict) and index:
            info += "\n" + plain_text(
                f"{report.get('discovery')} · {index.get('candidates')} candidates · {index.get('cached')} cached · {index.get('downloads')} fetched"
            )
        if "snapshot" in report:
            info += "\nIncomplete copies can make pages look missing."
        self.status = StatusLine(
            info,
            id="status",
            classes="error" if self.exit_code or not self.review.completed else "success",
        )
        yield self.status
        self.info = Static(plain_text(self.review.totals), id="info", markup=False)
        yield self.info
        issue = self.review.errors or (
            [self.error] if self.exit_code and not self.review.problems else []
        )
        if self.publication and self.review.problems and not issue:
            try:
                issue = [self.review.problems[0].detail().split("\n", 1)[0]]
            except (OSError, ValueError, KeyError, TypeError):
                issue = [self.review.problems[0].title]
        if issue:
            yield Static(plain_text(issue[0]), id="warning", markup=False)
        self.results = Matches(id="results", markup=False)
        yield self.results
        self.batch_actions = Matches(id="batch", markup=False)
        self.batch_actions.display = False
        yield self.batch_actions
        self.search = Input(
            placeholder="Filter by title or status", id="query", select_on_focus=False
        )
        self.search.display = False
        yield self.search
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.filter()

    def on_resize(self, event: events.Resize) -> None:
        self.set_class(event.size.height < 20, "compact")

    def on_key(self, event: events.Key) -> None:
        if self.batch_actions.display:
            if (
                event.key == "down"
                and self.results.has_focus
                and self.results.highlighted == self.results.option_count - 1
            ):
                self.batch_actions.highlighted = 0
                self.batch_actions.focus()
                event.stop()
                return
            if (
                event.key == "up"
                and self.batch_actions.has_focus
                and self.batch_actions.highlighted == 0
            ):
                self.results.focus()
                event.stop()
                return
        if (
            self.results.has_focus
            and event.is_printable
            and event.character
            and event.character not in "/ "
        ):
            self.action_search()
            self.search.insert_text_at_cursor(event.character)
            event.stop()

    def action_search(self) -> None:
        if self.mode == "summary":
            self.switch("all")
        self.search.display = True
        self.search.focus()

    def action_browse(self) -> None:
        self.results.focus()

    def on_input_submitted(self) -> None:
        self.action_browse()
        self.results.action_select()

    def on_input_changed(self) -> None:
        self.filter()

    def action_back(self) -> None:
        if self.app.write_task:
            return
        if self.search.display:
            self.search.value = ""
            self.search.display = False
            self.results.focus()
        elif self.mode == "all" and self.publication:
            self.dismiss()
        elif self.mode != "summary":
            self.switch("summary")
        else:
            self.dismiss()

    def action_files(self) -> None:
        self.switch("files" if self.mode != "files" else "summary")

    def action_mark(self) -> None:
        index = self.results.highlighted
        if (
            self.mode == "summary"
            or not self.selectable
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

    @property
    def can_publish(self) -> bool:
        return bool(
            self.selectable and self.preview and self.preview.live and not self.app.session.offline
        )

    def action_save_selection(self) -> None:
        self.start_selection(publish=False)

    def start_selection(self, *, publish: bool) -> None:
        if not self.selectable or self.app.write_task:
            return
        if not self.chosen:
            self.app.notify("Mark a change with Space first.")
            return
        self.app.write_task = asyncio.create_task(self.save_selection(publish=publish))

    async def save_selection(self, *, publish: bool) -> None:
        from PyPoE.tui.publish import PublishBatch, SavedReview

        try:
            chosen = frozenset(self.chosen)
            with self.status.activity(f"Saving {len(chosen):,} changes locally"):
                saved = await asyncio.to_thread(self.review.save_selection, chosen)
            self.status.show(f"Local selection saved · {saved.path.name}", "success")
            if self.app.screen is self:
                changes = [d for d in self.review.changes if d in chosen]
                if publish and self.can_publish and self.preview:
                    self.app.push_screen(PublishBatch(self.preview, saved, changes))
                elif not self.can_publish:
                    self.app.push_screen(SavedReview(saved, changes, self.review.report["build"]))
        except (OSError, RuntimeError, ValueError) as exc:
            self.status.show("Selection not saved", "error")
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
        if self.mode == "summary":
            self.batch_actions.display = False
            self.entries = []
            self.start = 0
            missing = sum(p.status == "missing" for p in review.problems)
            current = sum(c.get("current", 0) for c in review.report.get("counts", {}).values())
            self.groups = [
                (
                    "changes",
                    "Suggested changes",
                    len(review.changes) + sum(p.has_diff for p in review.problems),
                ),
                ("missing", "Missing pages", missing),
                ("issues", "Needs attention", len(review.problems) - missing),
                ("all", "All decisions", len(review.changes) + len(review.problems)),
            ]
            kinds = {"changes": "changed", "missing": "warning", "issues": "error", "all": "all"}
            self.results.set_options(
                [
                    navigation_label(kinds[key], f"{count:>5,}  {label}")
                    for key, label, count in self.groups
                ]
            )
            self.results.highlighted = next((i for i, (_, _, n) in enumerate(self.groups) if n), 0)
            self.results.border_title = "Review by category"
            self.results.border_subtitle = ""
            topics = ", ".join(str(topic) for topic in review.report.get("counts", {}))
            self.info.update(
                plain_text(f"{topics} · {current:,} up to date · {len(self.chosen):,} marked")
            )
            self.keys.update("↑↓ Move  Enter Open  Esc Back")
            return
        if self.mode == "files":
            self.entries = [
                p for p in sorted(review.directory.glob("*")) if not p.is_symlink() and p.is_file()
            ]
            modules = review.directory / "modules"
            if not modules.is_symlink():
                self.entries.extend(
                    p for p in sorted(modules.glob("*.lua")) if not p.is_symlink() and p.is_file()
                )
        elif self.mode in {"issues", "missing"}:
            self.entries = [
                p for p in review.problems if (p.status == "missing") == (self.mode == "missing")
            ]
        else:
            self.entries = [p for p in review.problems if self.mode != "changes" or p.has_diff]
            self.entries.extend(review.changes)
        if term := self.search.value.casefold().strip():
            self.entries = [e for e in self.entries if term in self.label(e).casefold()]
        self.start = 0
        self.action_page(0)

    def action_page(self, delta: int) -> None:
        start = self.start + self.SIZE * delta
        if self.mode == "summary" or start < 0 or (start and start >= len(self.entries)):
            return
        self.start = start
        visible = self.entries[start : start + self.SIZE]
        options = []
        for row in visible:
            if isinstance(row, Path):
                options.append(
                    navigation_label(
                        "module" if row.suffix == ".lua" else "file", plain_text(row.name)
                    )
                )
                continue
            mark = ""
            if self.selectable:
                mark = ("[x] " if row in self.chosen else "[ ] ") if row.selectable else "[-] "
            glyph, color = {
                "update": ("changed", "#86bdff"),
                "create": ("new", "#7bd88f"),
                "missing": ("warning", "#f2c866"),
                "conflict": ("warning", "#f2c866"),
                "review": ("warning", "#f2c866"),
                "current": ("success", "#7bd88f"),
                "saved": ("success", "#7bd88f"),
                "skipped": ("pending", "#acb8ca"),
            }.get(row.status.casefold(), ("error", "#ff8585"))
            options.append(
                Content.assemble(
                    mark,
                    (f"{icon(glyph)} {plain_text(row.status.capitalize()):<10} ", color),
                    plain_text(row.title),
                )
            )
        self.results.set_options(options)
        self.results.highlighted = 0 if visible else None
        self.info.update(
            plain_text(
                str(self.review.directory)
                if self.mode == "files"
                else self.review.totals
                if self.publication
                else f"{len(self.review.changes):,} changes · {len(self.review.problems):,} issues · {len(self.chosen):,} marked"
            )
        )
        title = {
            "issues": "Needs attention",
            "missing": "Missing pages",
            "all": "Problems first",
            "changes": "Differences",
            "files": "Reports",
        }[self.mode]
        if self.mode == "all" and self.publication:
            title = "Problems and planned changes" if self.review.problems else "Batch changes"
        heading = f"{title} · {len(self.entries):,}"
        if self.selectable and self.mode != "files":
            heading += f" · {len(self.chosen):,} marked"
        if len(visible) < len(self.entries):
            heading += f" · {start + 1}-{start + len(visible)}"
        self.results.border_title = heading
        if not visible:
            self.results.border_subtitle = (
                "No matches · Esc Clear" if self.search.value else "No entries"
            )
        else:
            self.results.border_subtitle = ""
        page = " ←→ Page " if len(visible) < len(self.entries) else ""
        selectable = self.selectable and self.mode in {"changes", "all"}
        self.batch_actions.display = bool(self.chosen and selectable)
        if self.batch_actions.display:
            actions = ["Save marks locally"]
            if self.can_publish:
                actions.insert(0, f"Publish {len(self.chosen):,} marked…")
            self.batch_actions.set_options(actions)
            self.batch_actions.highlighted = 0
        mark = "Space Mark  " if selectable else ""
        batch = "Tab Actions  " if self.batch_actions.display else ""
        self.keys.update(f"{mark}Enter Open  {batch}{page} Esc Back")

    async def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if event.option_list is self.batch_actions:
            if self.batch_actions.display and event.option is self.batch_actions.highlighted_option:
                self.start_selection(publish=self.can_publish and event.option_index == 0)
            return
        if event.option is not self.results.highlighted_option:
            return
        if self.mode == "summary":
            self.switch(self.groups[event.option_index][0])
            return
        entry = self.entries[self.start + event.option_index]
        if isinstance(entry, Path):
            self.app.push_screen(Pages(str(entry), entry))
            return
        try:
            detail = await asyncio.to_thread(entry.detail, summarize=True)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            detail = f"Could not read the record. {exc}"
        self.app.push_screen(Pages(self.label(entry), detail))
