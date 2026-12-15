"""Read the decisions of one local preview. Only load a diff when selected."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, TypeVar

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.content import Content
from textual.screen import Screen
from textual.style import Style
from textual.widgets import Input, Static
from textual.widgets.option_list import Option

from PyPoE.cli.contract import ReleasePreview
from PyPoE.tui.app import plain_text
from PyPoE.tui.choices import ActionMenu
from PyPoE.tui.chrome import (
    CommandLabel,
    HeaderLine,
    NavigationLabel,
    navigation_label,
    semantic_color,
)
from PyPoE.tui.controls import Confirm, Document, MarkableMatches, Matches
from PyPoE.tui.feedback import GLOBAL_KEYS, KeyBar, RowActions, StatusLine
from PyPoE.tui.icons import icon_slot
from PyPoE.wiki.poe2.publishing.release import TOPICS
from PyPoE.wiki.poe2.publishing.release.review import Decision, Review, SavedSelection

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


T = TypeVar("T")


class SelectionReader:
    """Open a slow local selection without blocking the next choice."""

    def __init__(self, actions: Matches, status: StatusLine):
        self.actions = actions
        self.status = status
        self.stop: Callable[[], None] | None = None
        actions.watch(actions, "highlighted", self.cancel, init=False)
        actions.watch(actions, "has_focus", self.focus_changed, init=False)
        actions.watch(actions.screen, "stack_updates", self.cancel, init=False)

    def focus_changed(self, focused: bool) -> None:
        if not focused:
            self.cancel()

    def cancel(self) -> None:
        if self.stop:
            self.stop()

    def open(
        self,
        label: str,
        read: Callable[[], T],
        show: Callable[[T], object],
        failed: Callable[[str], object],
    ) -> None:
        if self.stop:
            return
        current = self.actions.highlighted_option
        status = self.status
        previous = str(status.content), status.display
        kind = next((name for name in status.kinds if status.has_class(name)), "info")
        status.display = True
        status.show(label, "working")

        def restore() -> None:
            self.stop = None
            if status.has_class("working"):
                status.show(previous[0], kind)
                status.display = previous[1]

        def cancel() -> None:
            worker.cancel()
            restore()

        async def deliver() -> None:
            try:
                result = await asyncio.to_thread(read)
            except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
                callback = partial(failed, str(exc))
            else:
                callback = partial(show, result)
            finally:
                if self.stop is cancel:
                    restore()
            if (
                self.actions.has_focus
                and self.actions.screen.is_active
                and self.actions.highlighted_option is current
            ):
                callback()

        worker = self.actions.run_worker(deliver())
        self.stop = cancel


class Pages(Screen[None]):
    """Page long diffs and reports without sending them through the console buffer."""

    AUTO_FOCUS = "#messages"
    BINDINGS = [
        ("escape", "dismiss", "Back"),
        ("enter", "report", "Open report"),
        ("left", "page(-1)", "Previous"),
        ("right", "page(1)", "Next"),
    ]
    SIZE = 12000

    def __init__(
        self, title: str, data: str | Path, *, report: Path | None = None, outcome: str = ""
    ):
        super().__init__()
        self.heading = title
        self.data = data
        self.report = report
        self.outcome = outcome
        self.offsets = [0]
        self.index = 0

    def compose(self) -> ComposeResult:
        self.heading_bar = Static(plain_text(self.heading), id="source", markup=False)
        self.heading_bar.styles.margin = 0
        self.heading_bar.styles.max_height = 2
        if self.outcome:
            self.heading_bar.styles.color = semantic_color(self.outcome)
        yield self.heading_bar
        if self.report:
            yield RowActions("Enter View report", markup=False)
        self.content_text = Static(markup=False)
        self.panel = Document(self.content_text, id="messages")
        yield self.panel
        yield KeyBar("↑↓ Scroll   ←→ Page   Esc Back", id="keys")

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


def count_text(n: int, noun: str) -> str:
    return f"{n:,} {noun}" + ("" if n == 1 else "s")


def publication_summary(results: list[Decision]) -> tuple[str, str]:
    saved = sum(row.status == "Published" for row in results)
    current = sum(row.status == "Current" for row in results)
    outstanding = len(results) - saved - current
    message = []
    if saved:
        message.append("Published " + count_text(saved, "article"))
    if current:
        message.append(f"{current:,} already up to date")
    if outstanding:
        message.append(f"Check {count_text(outstanding, 'article')}")
    level = "success" if not outstanding else "warning" if saved + current else "error"
    return " · ".join(message), level


class ReviewScreen(Screen[None]):
    app: Shell
    help_text = "Type to filter titles. Enter opens a diff. Click a checkbox or press Space to toggle a change. Check artwork reads the live wiki for all marks (including hidden ones), or the highlighted change if none are marked. Game bundles controls missing client downloads. Marking articles does not upload files. Move down past the articles or use Tab to reach actions. Mark all toggles all matching changes across pages. More options includes warnings, reports and local saves. Publishing always requires confirmation."
    AUTO_FOCUS = "#results"
    DEFAULT_CSS = """
    ReviewScreen #batch { height: auto; max-height: 7; }
    ReviewScreen #info { max-height: 2; }
    ReviewScreen #warning { max-height: 2; padding: 0 1; }
    """
    BINDINGS = [
        ("escape", "back", "Back"),
        ("slash", "search", "Find title"),
        ("down", "browse", "Browse"),
        ("space", "mark", "Mark article"),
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
        saved: SavedSelection | None = None,
        marked: set[Decision] | None = None,
        outcomes: list[Decision] | None = None,
    ):
        super().__init__()
        self.review = review
        self.exit_code = exit_code
        self.error = error
        self.outcomes = outcomes
        self.publication = outcomes is not None
        self.uncertain: set[tuple[str, str]] = set()
        self.mode = "all" if self.publication or exit_code or not review.changes else "changes"
        self.initial_mode = self.mode
        self.remaining = list(review.changes)
        self.return_to_articles = False
        self.history = history
        self.saved = saved
        self.discarding = False
        self.original_marks = frozenset(marked or ())
        self.entries: list[Decision] = []
        self.positions: dict[str, Decision] = {}
        self.query_text = ""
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
        level = "info"
        if self.outcomes is not None:
            info, level = publication_summary(self.outcomes)
        elif not self.review.completed or self.exit_code:
            info, level = "Comparison incomplete · Check the errors", "error"
        elif not self.remaining and not self.review.problems:
            current = sum(c.get("current", 0) for c in report.get("counts", {}).values())
            info = (
                "1 article is up to date."
                if current == 1
                else f"All {current:,} articles are up to date."
                if current
                else "No changes needed."
            )
            level = "success"
        else:
            info = ""
        if report.get("discovery") == "quick":
            info += "\nQuick: renamed or duplicate pages may be missed."
        elif isinstance(index := report.get("item_index"), dict) and index:
            info += "\n" + plain_text(
                f"{report.get('discovery')} · {index.get('candidates')} candidates · {index.get('cached')} cached · {index.get('downloads')} fetched"
            )
        if "snapshot" in report:
            info += "\nCopies may omit pages."
        self.status = StatusLine(
            info.lstrip(),
            id="status",
            classes=level,
        )
        self.status.display = bool(info)
        yield self.status
        self.info = Static(plain_text(self.review.totals), id="info", markup=False)
        yield self.info
        issue = self.review.errors or (
            [self.error] if self.exit_code and not self.review.problems else []
        )
        if self.outcomes and self.error and self.review.errors:
            issue = [self.error]
        if self.outcomes and self.outcomes[0].status not in {"Current", "Published"} and not issue:
            issue = [self.outcomes[0].outcome.split("\n", 1)[0]]
        if issue:
            yield Static(plain_text(issue[0]), id="warning", markup=False)
        self.results = MarkableMatches(
            id="results", classes="inline-actions article-list", markup=False
        )
        yield self.results
        self.batch_actions = Matches(id="batch", classes="inline-actions commands", markup=False)
        self.batch_actions.display = False
        self.batch_actions.border_title = "Actions · Tab"
        yield self.batch_actions
        self.search = Input(
            placeholder="Filter by title or status", id="query", select_on_focus=False
        )
        self.search.display = False
        self.results.search_field = self.search
        yield self.search
        self.row_actions = RowActions(id="row-actions")
        yield self.row_actions
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.reader = SelectionReader(self.results, self.status)
        self.filter()
        if not self.entries:
            self.batch_actions.focus()

    def on_screen_resume(self) -> None:
        if self.return_to_articles:
            self.return_to_articles = False
            (self.results if self.entries else self.batch_actions).focus()

    def apply_publication(self, batch: list[Decision], results: list[Decision]) -> None:
        self.uncertain.update(
            (row.topic, row.title) for row in results if row.status == "Unverified"
        )
        # A partial run can contain both edited and failed pages in plan.jsonl.
        resolved = {
            (row.topic, row.title) for row in results if row.status in {"Current", "Published"}
        }
        verified = {row for row in batch if (row.topic, row.title) in resolved}
        self.chosen -= verified
        self.original_marks -= verified
        if verified:
            self.saved = None
        self.remaining = [row for row in self.remaining if row not in verified]
        self.return_to_articles = True
        self.filter()
        summary, level = publication_summary(results)
        self.status.display = True
        self.status.show(f"{summary} · {len(self.remaining):,} left", level)

    def on_key(self, event: events.Key) -> None:
        if self.batch_actions.display:
            if event.key == "tab" and self.search.has_focus:
                self.batch_actions.focus()
                event.stop()
                event.prevent_default()
                return
            if (
                event.key == "down"
                and self.results.has_focus
                and (
                    not self.results.option_count
                    or self.results.highlighted == self.results.option_count - 1
                )
            ):
                self.batch_actions.highlighted = 0
                self.batch_actions.focus()
                event.stop()
                return
            if (
                self.entries
                and event.key == "up"
                and self.batch_actions.has_focus
                and self.batch_actions.highlighted == 0
            ):
                self.results.focus()
                event.stop()
                return

    def action_search(self) -> None:
        self.search.display = True
        self.search.focus()

    def action_browse(self) -> None:
        if self.search.value != self.query_text:
            self.filter()
        if self.entries:
            self.results.focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if event.value == self.search.value:
            self.action_browse()
            if self.entries:
                self.results.action_select()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.value == self.search.value and event.value != self.query_text:
            self.filter()

    def action_back(self) -> None:
        if self.app.write_task:
            return
        if self.search.display:
            self.search.value = ""
            self.search.display = False
            self.filter()
            self.action_browse()
        elif self.mode != self.initial_mode:
            self.switch(self.initial_mode)
        elif not self.guard_quit(back=True):
            self.dismiss()

    def guard_quit(self, *, back: bool = False) -> bool:
        if self.discarding:
            return True
        if self.chosen == self.original_marks:
            return False

        def finish(discard: bool | None) -> None:
            self.discarding = False
            if discard:
                if back:
                    self.dismiss()
                else:
                    self.app.exit()

        self.discarding = True
        self.app.push_screen(
            Confirm(
                "Leave review?" if back else "Quit PyPoE?",
                "Discard unsaved changes to your review marks? Saved files are not changed.",
                "Discard and leave" if back else "Discard and quit",
                kind="delete",
            ),
            finish,
        )
        return True

    def action_files(self) -> None:
        directory = self.review.directory
        paths = [p for p in sorted(directory.glob("*")) if not p.is_symlink() and p.is_file()]
        modules = directory / "modules"
        if not modules.is_symlink():
            paths.extend(
                p for p in sorted(modules.glob("*.lua")) if not p.is_symlink() and p.is_file()
            )
        self.return_to_articles = True
        self.app.push_screen(Reports(paths))

    def action_mark(self) -> None:
        index = self.results.highlighted
        if (
            not self.selectable
            or not self.results.has_focus
            or index is None
            or self.app.write_task
            or not self.results.reveal_highlight()
        ):
            return
        entry = self.entries[self.start + index]
        if entry.selectable:
            self.chosen.symmetric_difference_update([entry])
            self.redraw_selection()

    def action_mark_filtered(self) -> None:
        if not self.selectable or self.app.write_task:
            return
        rows = {e for e in self.entries if e.selectable}
        if rows <= self.chosen:
            self.chosen -= rows
        else:
            self.chosen |= rows
        self.redraw_selection()

    def redraw_selection(self) -> None:
        self.action_page(0, index=self.results.highlighted or 0)

    @property
    def can_publish(self) -> bool:
        return bool(
            self.selectable
            and self.preview
            and self.preview.live
            and not self.app.session.offline
            and not any((d.topic, d.title) in self.uncertain for d in self.chosen)
        )

    @property
    def can_resume(self) -> bool:
        return self.selectable and not self.can_publish and not self.app.session.offline

    def reveal_hidden(self) -> bool:
        if hidden := self.chosen.difference(self.entries):
            self.switch("changes", next(row for row in self.remaining if row in hidden))
            return True
        return False

    def resume_review(self) -> None:
        if self.can_resume and self.chosen and not self.app.write_task and not self.reveal_hidden():
            from PyPoE.tui.wiki_updates import Recheck, WikiTask

            source = self.app.session.source
            if source.game != 2:
                self.status.display = True
                self.status.show("Switch to PoE 2 in Game data before comparing.", "error")
                return
            rows = tuple(row for row in self.remaining if row in self.chosen)
            saved = self.saved if self.chosen == self.original_marks else None
            topic = next(k for k, v in TOPICS.items() if v == rows[0].topic)
            self.app.push_screen(
                WikiTask(
                    source,
                    topic,
                    export=False,
                    direct=True,
                    selection=Recheck(self.review, rows, saved),
                    create=any(row.status == "Create" for row in rows),
                    build=self.review.report["build"],
                )
            )

    def action_save_selection(self) -> None:
        self.start_selection(publish=False)

    def start_selection(self, *, publish: bool) -> None:
        if not self.selectable or self.app.write_task or self.reveal_hidden():
            return
        if not self.chosen:
            self.app.notify("Mark a change with Space first.")
            return
        if publish and self.can_publish and self.preview:
            from PyPoE.tui.publish import PublishBatch

            changes = [row for row in self.remaining if row in self.chosen]
            self.app.push_screen(PublishBatch(self.preview, self, changes))
        else:
            self.app.write_task = asyncio.create_task(self.save_selection())

    def save_or_reuse(self, chosen: frozenset[Decision]) -> SavedSelection:
        if self.saved and chosen == self.original_marks:
            try:
                marks, digest = self.review.restore(self.saved.path)
                if marks == chosen and digest == self.saved.digest:
                    return self.saved
            except (OSError, ValueError):
                pass
        return self.review.save_selection(chosen)

    async def save_selection(self) -> None:
        from PyPoE.tui.publish import SavedReview

        self.status.display = True
        try:
            chosen = frozenset(self.chosen)
            with self.status.activity(f"Saving {len(chosen):,} changes locally"):
                saved = await asyncio.to_thread(self.save_or_reuse, chosen)
            self.original_marks = chosen
            self.saved = saved
            self.status.show(f"Saved · {saved.path.name}", "success")
            if self.app.screen is self:
                self.results.focus()
                if not self.can_publish:
                    self.return_to_articles = True
                    self.app.push_screen(SavedReview(saved, self))
        except (OSError, RuntimeError, ValueError) as exc:
            self.status.show("Selection not saved", "error")
            self.app.push_screen(Pages("Could not save selection", str(exc)))
        finally:
            self.app.write_task = None

    def remember_position(self) -> None:
        index = self.results.highlighted
        if not self.query_text and index is not None:
            self.positions[self.mode] = self.entries[self.start + index]

    def switch(self, mode: str, target: Decision | None = None) -> None:
        self.remember_position()
        self.mode = mode
        if target is not None:
            self.positions[mode] = target
        self.search.value = ""
        self.search.display = False
        self.filter(remember=False)
        self.results.focus()

    def display_status(self, entry: Decision) -> str:
        return entry.status.capitalize()

    def label(self, entry: Decision) -> str:
        return f"{self.display_status(entry):<10} {entry.title}"

    def filter(self, *, remember: bool = True) -> None:
        if remember:
            self.remember_position()
        self.query_text = self.search.value
        if self.outcomes is not None:
            self.entries = list(self.outcomes)
        elif self.mode == "warnings":
            self.entries = list(self.review.problems)
        elif self.mode in {"issues", "missing"}:
            self.entries = [
                p
                for p in self.review.problems
                if (p.status == "missing") == (self.mode == "missing")
            ]
        elif self.mode == "changes":
            self.entries = list(self.remaining)
        else:
            self.entries = [*self.review.problems, *self.remaining]
        position = 0
        if term := self.query_text.casefold().strip():
            self.entries = [e for e in self.entries if term in self.label(e).casefold()]
        elif (previous := self.positions.get(self.mode)) and previous in self.entries:
            position = self.entries.index(previous)
        self.start = position - position % self.SIZE
        self.action_page(0, index=position % self.SIZE)

    def action_page(self, delta: int, *, index: int = 0) -> None:
        if delta and not self.results.has_focus:
            return
        start = self.start + self.SIZE * delta
        if start < 0 or (start and start >= len(self.entries)):
            return
        self.start = start
        visible = self.entries[start : start + self.SIZE]
        options = []
        for row in visible:
            status = self.display_status(row)
            mark = ""
            if self.selectable:
                mark = (
                    (icon_slot("on" if row in self.chosen else "off") + " ")
                    if row.selectable
                    else "   "
                )
            glyph = {
                "update": "changed",
                "create": "new",
                "published": "success",
                "unverified": "warning",
                "blocked": "warning",
                "missing": "warning",
                "conflict": "warning",
                "review": "warning",
                "current": "success",
                "saved": "success",
                "skipped": "pending",
            }.get(status.casefold(), "error")
            color = semantic_color(glyph)
            options.append(
                NavigationLabel(
                    Content.assemble(
                        (
                            mark,
                            Style.from_meta({"toggle_mark": True}) if mark.strip() else "not bold",
                        ),
                        (icon_slot(glyph), f"not bold {color}"),
                        (f" {plain_text(status):<10}", color),
                    ),
                    Content(plain_text(row.title)),
                )
            )
        self.results.set_options(options)
        self.results.highlighted = index if visible else None
        self.results.call_after_refresh(self.results.scroll_to_highlight)
        hidden = len(self.chosen.difference(self.entries)) if self.chosen else 0
        summary = []
        if self.search.value:
            summary.append(count_text(len(self.entries), "result"))
        elif not self.publication and self.remaining:
            summary.append(count_text(len(self.remaining), "change"))
        if self.chosen:
            summary.append(f"{len(self.chosen):,} marked")
        if hidden:
            summary.insert(0, f"{hidden:,} hidden")
        self.info.update(" · ".join(summary))
        self.info.display = bool(summary)
        self.info.set_class(bool(hidden), "warning")
        title = {
            "issues": "Warnings",
            "missing": "Articles not found",
            "all": "Articles",
            "warnings": "Warnings",
            "changes": "Changes",
        }[self.mode]
        if self.publication:
            title = "Publication results"
        if len(visible) < len(self.entries):
            title += f" · {start + 1}-{start + len(visible)} of {len(self.entries)}"
        self.results.border_title = title if visible else "No matches · Esc clears filter"
        self.results.display = bool(visible or self.search.value)
        self.results.can_focus = bool(visible)
        self.refresh_actions(hidden)

    def refresh_actions(self, hidden: int) -> None:
        actions = []

        def add(key: str, label: str) -> None:
            actions.append(Option(CommandLabel(key, label), id=key))

        if self.publication or (not self.remaining and not self.review.problems):
            add("back", "Back to review" if self.publication else "Done")
            add("files", "View reports")
        else:
            if hidden:
                add("show", "Show all changes")
            elif self.chosen:
                label = count_text(len(self.chosen), "article")
                if self.can_publish:
                    add("publish", f"Publish {label}…")
                elif self.can_resume:
                    add("resume", f"Compare {label} online…")
                else:
                    add("save", "Save review")
            if self.mode == "changes" and self.review.problems:
                add("warnings", f"Warnings ({len(self.review.problems):,})")
            if self.selectable:
                selectable = {row for row in self.entries if row.selectable}
                if selectable:
                    verb = "Unmark" if selectable <= self.chosen else "Mark"
                    add("toggle", f"{verb} all" + (" matches" if self.search.value else ""))
                if not self.app.session.offline:
                    if self.chosen:
                        scope = f"{len(self.chosen):,} marked"
                        if hidden:
                            scope += f" ({hidden:,} hidden)"
                    else:
                        scope = (
                            "highlighted change"
                            if self.highlighted_change()
                            else "no change selected"
                        )
                    actions.append(
                        Option(
                            CommandLabel("artwork", f"Check artwork online · {scope}"),
                            id="artwork",
                            disabled=not (self.chosen or self.highlighted_change()),
                        )
                    )
                    actions.append(
                        Option(
                            navigation_label(
                                "switch", "Game bundles   ", self.app.session.artwork_bundle_label
                            ),
                            id="bundles",
                        )
                    )
            add("more", "More options…")
        self.batch_actions.display = True
        current = self.batch_actions.highlighted_option if self.batch_actions.has_focus else None
        self.batch_actions.set_options(actions)
        target = current.id if current else None
        if not any(o.id == target and not o.disabled for o in actions):
            target = next(o.id for o in actions if not o.disabled)
        self.batch_actions.restore(target)
        self.update_keys()

    def highlighted_change(self):
        index = self.results.highlighted
        if index is not None and self.start + index < len(self.entries):
            row = self.entries[self.start + index]
            if row.selectable:
                return row
        return None

    def on_descendant_focus(self) -> None:
        self.update_keys()

    def on_option_list_option_highlighted(self, event: Matches.OptionHighlighted) -> None:
        if (
            event.option_list is self.results
            and self.selectable
            and not self.chosen
            and self.mode == "all"
            and not self.publication
            and not self.app.session.offline
            and self.remaining
            and self.batch_actions.get_option("artwork").disabled == bool(self.highlighted_change())
        ):
            self.refresh_actions(0)
        self.update_keys()

    def update_keys(self) -> None:
        back = "Esc Clear" if self.search.display else "Esc Back"
        index = self.results.highlighted
        entry = self.entries[self.start + index] if index is not None and self.entries else None
        actions = (
            "Enter View diff" if entry and entry.selectable else "Enter Details" if entry else ""
        )
        if self.search.has_focus:
            self.row_actions.update(actions)
            self.keys.update(
                f"↓ Results  Tab Actions  Esc Clear  {GLOBAL_KEYS}"
                if self.entries
                else f"Tab Actions  Esc Clear  {GLOBAL_KEYS}"
            )
        elif self.batch_actions.has_focus:
            self.row_actions.update("Enter Choose")
            self.keys.update(f"↑↓ Move  {back}  {GLOBAL_KEYS}")
        else:
            if self.selectable and entry and entry.selectable:
                actions += "  Space " + ("Unmark" if entry in self.chosen else "Mark")
            page = "  ←→ Page" if len(self.entries) > self.SIZE else ""
            self.row_actions.update(actions)
            self.keys.update(f"↑↓ Move  Tab Actions{page}  {back}  {GLOBAL_KEYS}")

    def action_artwork(self) -> None:
        from PyPoE.tui.artwork import Artwork

        if self.selectable and not self.app.write_task:
            # Filters change the visible rows, not the scope of a marked artwork check.
            decisions = [row for row in self.remaining if row in self.chosen]
            if not self.chosen and (row := self.highlighted_change()):
                decisions.append(row)
            if decisions:
                self.app.push_screen(
                    Artwork(decisions=decisions, build=self.review.report["build"])
                )

    def more_options(self) -> None:
        missing = sum(p.status == "missing" for p in self.review.problems)
        rows = []
        if (
            self.chosen
            and self.chosen.issubset(self.entries)
            and (self.can_publish or self.can_resume)
        ):
            rows.append(("save", "Save review", "selection"))
        for key, label, count in [
            ("changes", "Changes", len(self.remaining)),
            ("issues", "Warnings", len(self.review.problems) - missing),
            ("missing", "Articles not found", missing),
            ("all", "All articles", len(self.remaining) + len(self.review.problems)),
        ]:
            if count and key != self.mode:
                rows.append((key, f"{label} ({count:,})", "warnings" if key == "issues" else ""))
        rows.append(("files", "Reports", "files"))
        if self.can_publish:
            rows.append(("settings", "Go to Settings", "account"))
        self.app.push_screen(ActionMenu("Review options", rows), self.choose_option)

    def choose_option(self, key: str | None) -> None:
        if key == "settings":
            from PyPoE.tui.manage import Manage

            self.app.push_screen(Manage(settings=True))
        elif key == "files":
            self.action_files()
        elif key == "save":
            self.action_save_selection()
        elif key:
            self.switch(key)

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if not self.is_active or self.app.write_task:
            return
        if event.option_list is self.batch_actions:
            if event.option is self.batch_actions.highlighted_option:
                if event.option_id == "back":
                    self.action_back()
                elif event.option_id == "files":
                    self.action_files()
                elif event.option_id == "show":
                    self.reveal_hidden()
                elif event.option_id == "warnings":
                    self.switch("warnings")
                elif event.option_id == "toggle":
                    self.action_mark_filtered()
                elif event.option_id == "artwork":
                    self.action_artwork()
                elif event.option_id == "bundles":
                    try:
                        self.app.session.toggle_artwork_bundles()
                    except (OSError, ValueError, RuntimeError) as exc:
                        self.status.display = True
                        self.status.show(
                            plain_text(f"Cannot save game bundle preference: {exc}"), "error"
                        )
                    else:
                        self.refresh_actions(len(self.chosen.difference(self.entries)))
                elif event.option_id == "more":
                    self.more_options()
                elif event.option_id == "resume":
                    self.resume_review()
                elif event.option_id in {"save", "publish"}:
                    self.start_selection(publish=event.option_id == "publish")
            return
        if event.option is not self.results.highlighted_option:
            return
        entry = self.entries[self.start + event.option_index]
        self.reader.open(
            "Opening article diff…",
            lambda: entry.detail(summarize=True),
            lambda detail: self.app.push_screen(Pages(self.label(entry), detail)),
            lambda error: self.app.push_screen(Pages("Could not read the record", error)),
        )


class Reports(ActionMenu):
    def __init__(self, paths: list[Path]):
        self.paths = paths
        super().__init__(
            "Reports", [(str(i), path.name, "") for i, path in enumerate(paths)], kind="file"
        )

    def choose(self, key: str) -> None:
        path = self.paths[int(key)]
        if not path.is_symlink():
            self.app.push_screen(Pages(str(path), path))
