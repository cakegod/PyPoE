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
from textual.widgets.option_list import Option

from PyPoE.cli.contract import ReleasePreview
from PyPoE.tui.app import Matches, plain_text
from PyPoE.tui.choices import ActionMenu
from PyPoE.tui.chrome import HeaderLine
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
        ("enter,f2", "report", "Open report"),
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
        report = f"Enter {self.report.name}   " if self.report else ""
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


def count_text(n: int, noun: str) -> str:
    return f"{n:,} {noun}" + ("" if n == 1 else "s")


class ReviewScreen(Screen[None]):
    app: Shell
    help_text = "Type to filter titles. Enter opens a diff. Space marks a change. Move down past the articles or use Tab to reach actions. More options includes warnings, reports, marking all matches and local saves. Publishing always requires confirmation."
    AUTO_FOCUS = "#results"
    DEFAULT_CSS = """
    ReviewScreen #batch { height: auto; max-height: 3; }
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
        saved_path: Path | None = None,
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
        self.saved_path = saved_path
        self.original_marks = frozenset(marked or ())
        self.entries: list[Decision] = []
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
            saved = sum(row.status == "Published" for row in self.outcomes)
            count = len(self.outcomes)
            level = "success" if saved == count else "warning" if saved else "error"
            info = (
                f"Published {count_text(saved, 'article')}"
                if saved == count
                else f"Published {saved:,} of {count_text(count, 'article')}"
            )
            if any(row.status == "Unverified" for row in self.outcomes):
                info += " · Check unverified edits before retrying"
                level = "warning"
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
            info += "\nIncomplete copies can make pages look missing."
        self.status = StatusLine(
            info,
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
        if self.outcomes and self.outcomes[0].status != "Published" and not issue:
            issue = [self.outcomes[0].outcome.split("\n", 1)[0]]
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
        if not self.entries:
            self.batch_actions.focus()

    def on_screen_resume(self) -> None:
        if self.return_to_articles:
            self.return_to_articles = False
            (self.results if self.entries else self.batch_actions).focus()

    def apply_publication(
        self, report: Review, batch: list[Decision], results: list[Decision]
    ) -> None:
        self.uncertain.update(
            (row.topic, row.title) for row in results if row.status == "Unverified"
        )
        # A partial run can contain both edited and failed pages in plan.jsonl.
        verified = {row for row in batch if (row.topic, row.title) in report.verified}
        self.chosen -= verified
        self.remaining = [row for row in self.remaining if row not in verified]
        self.return_to_articles = True
        self.filter()
        if verified:
            self.status.display = True
            self.status.show(
                f"Published {count_text(len(verified), 'article')} · {len(self.remaining):,} left",
                "success",
            )

    def on_resize(self, event: events.Resize) -> None:
        self.set_class(event.size.height < 20, "compact")

    def on_key(self, event: events.Key) -> None:
        if self.batch_actions.display:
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
        self.search.display = True
        self.search.focus()

    def action_browse(self) -> None:
        (self.results if self.entries else self.batch_actions).focus()

    def on_input_submitted(self) -> None:
        if self.entries:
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
        elif self.mode != self.initial_mode:
            self.switch(self.initial_mode)
        else:
            self.dismiss()

    def action_files(self) -> None:
        directory = self.review.directory
        paths = [p for p in sorted(directory.glob("*")) if not p.is_symlink() and p.is_file()]
        modules = directory / "modules"
        if not modules.is_symlink():
            paths.extend(
                p for p in sorted(modules.glob("*.lua")) if not p.is_symlink() and p.is_file()
            )
        self.app.push_screen(Reports(paths))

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
        index = self.results.highlighted
        self.action_page(0)
        self.results.highlighted = index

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

    def resume_review(self) -> None:
        if self.can_resume and self.chosen and not self.app.write_task:
            self.app.write_task = asyncio.create_task(self.save_selection(resume=True))

    def action_save_selection(self) -> None:
        self.start_selection(publish=False)

    def start_selection(self, *, publish: bool) -> None:
        if not self.selectable or self.app.write_task:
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

    async def save_selection(self, *, resume: bool = False) -> None:
        from PyPoE.tui.publish import SavedReview

        self.status.display = True
        try:
            chosen = frozenset(self.chosen)
            if resume:
                from PyPoE.tui.wiki_updates import WikiTask

                source = self.app.session.source
                if source.game != 2:
                    raise ValueError("Switch to PoE 2 in Game data before comparing.")
                if self.saved_path and chosen == self.original_marks:
                    path = self.saved_path
                    if await asyncio.to_thread(self.review.restore, path) != chosen:
                        raise ValueError("Saved review changed. Open the comparison again.")
                else:
                    path = (await asyncio.to_thread(self.review.save_selection, chosen)).path
                topic = next(k for k, v in TOPICS.items() if v == self.review.changes[0].topic)
                self.app.push_screen(
                    WikiTask(
                        source,
                        topic,
                        export=False,
                        direct=True,
                        selection=path,
                        create=any(row.status == "Create" for row in chosen),
                        build=self.review.report["build"],
                    )
                )
                return
            with self.status.activity(f"Saving {len(chosen):,} changes locally"):
                saved = await asyncio.to_thread(self.review.save_selection, chosen)
            self.status.show(f"Local selection saved · {saved.path.name}", "success")
            if self.app.screen is self:
                changes = [d for d in self.review.changes if d in chosen]
                if not self.can_publish:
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

    def display_status(self, entry: Decision) -> str:
        return entry.status.capitalize()

    def label(self, entry: Decision) -> str:
        return f"{self.display_status(entry):<10} {entry.title}"

    def filter(self) -> None:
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
            status = self.display_status(row)
            mark = ""
            if self.selectable:
                mark = ("[x] " if row in self.chosen else "[ ] ") if row.selectable else "[-] "
            glyph, color = {
                "update": ("changed", "#86bdff"),
                "create": ("new", "#86bdff"),
                "published": ("success", "#7bd88f"),
                "unverified": ("warning", "#f2c866"),
                "blocked": ("warning", "#f2c866"),
                "missing": ("warning", "#f2c866"),
                "conflict": ("warning", "#f2c866"),
                "review": ("warning", "#f2c866"),
                "current": ("success", "#7bd88f"),
                "saved": ("success", "#7bd88f"),
                "skipped": ("pending", "#acb8ca"),
            }.get(status.casefold(), ("error", "#ff8585"))
            options.append(
                Content.assemble(
                    mark,
                    (f"{icon(glyph)} {plain_text(status):<10} ", color),
                    plain_text(row.title),
                )
            )
        self.results.set_options(options)
        self.results.highlighted = 0 if visible else None
        hidden = len(self.chosen.difference(self.entries)) if self.chosen else 0
        summary = []
        if self.search.value:
            summary.append(count_text(len(self.entries), "result"))
        elif not self.publication and self.remaining:
            summary.append(count_text(len(self.remaining), "change"))
        if self.chosen:
            summary.append(f"{len(self.chosen):,} marked")
        if hidden:
            summary.append(f"{hidden:,} hidden")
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
        self.results.border_title = title
        self.results.display = bool(visible or self.search.value)
        self.results.border_subtitle = "No matches · Esc clears filter" if not visible else ""
        actions = []
        if self.publication or (not self.remaining and not self.review.problems):
            actions.append(Option("Back to review" if self.publication else "Done", id="back"))
            actions.append(Option("View reports", id="files"))
        else:
            if self.chosen:
                label = count_text(len(self.chosen), "article")
                if self.can_publish:
                    actions.append(Option(f"↑ Publish {label}…", id="publish"))
                elif self.can_resume:
                    actions.append(Option(f"Check {label} online…", id="resume"))
                else:
                    actions.append(Option("Save review", id="save"))
            if self.mode == "changes" and self.review.problems:
                actions.append(Option(f"! Warnings ({len(self.review.problems):,})", id="warnings"))
            actions.append(Option("More options…", id="more"))
        self.batch_actions.display = True
        self.batch_actions.set_options(actions)
        self.batch_actions.highlighted = 0
        self.update_keys()

    def on_descendant_focus(self) -> None:
        self.update_keys()

    def on_option_list_option_highlighted(self) -> None:
        self.update_keys()

    def update_keys(self) -> None:
        if self.search.has_focus:
            self.keys.update("↓ Results  Enter Open  Esc Clear" if self.entries else "Esc Clear")
        elif self.batch_actions.has_focus:
            self.keys.update("↑↓ Move  Enter Choose  Esc Back")
        else:
            index = self.results.highlighted
            mark = ""
            if self.selectable and index is not None:
                entry = self.entries[self.start + index]
                if entry.selectable:
                    mark = "Space Unmark  " if entry in self.chosen else "Space Mark  "
            page = "←→ Page  " if len(self.entries) > self.SIZE else ""
            self.keys.update(f"{mark}Enter Open  Tab Actions  {page}Esc Back")

    def more_options(self) -> None:
        missing = sum(p.status == "missing" for p in self.review.problems)
        rows = []
        matches = [row for row in self.entries if row.selectable]
        if self.selectable and matches:
            verb = "Unmark" if all(row in self.chosen for row in matches) else "Mark"
            rows.append(("toggle", f"{verb} all {len(matches):,} matching changes", ""))
        if self.chosen and (self.can_publish or self.can_resume):
            rows.append(("save", "Save review", "selection"))
        for key, label, count in [
            ("changes", "Suggested changes", len(self.remaining)),
            ("issues", "Needs attention", len(self.review.problems) - missing),
            ("missing", "Missing pages", missing),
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
        elif key == "toggle":
            self.set_focus(self.results)
            self.action_mark_filtered()
        elif key:
            self.switch(key)

    async def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if not self.is_active or self.app.write_task:
            return
        if event.option_list is self.batch_actions:
            if event.option is self.batch_actions.highlighted_option:
                if event.option_id == "back":
                    self.action_back()
                elif event.option_id == "files":
                    self.action_files()
                elif event.option_id == "warnings":
                    self.switch("warnings")
                elif event.option_id == "more":
                    self.more_options()
                elif event.option_id == "resume":
                    self.resume_review()
                else:
                    self.start_selection(publish=event.option_id == "publish")
            return
        if event.option is not self.results.highlighted_option:
            return
        entry = self.entries[self.start + event.option_index]
        try:
            detail = await asyncio.to_thread(entry.detail, summarize=True)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            detail = f"Could not read the record. {exc}"
        self.app.push_screen(Pages(self.label(entry), detail))


class Reports(ActionMenu):
    def __init__(self, paths: list[Path]):
        self.paths = paths
        super().__init__("Reports", [(str(i), path.name, "") for i, path in enumerate(paths)])

    def choose(self, key: str) -> None:
        path = self.paths[int(key)]
        if not path.is_symlink():
            self.app.push_screen(Pages(str(path), path))
