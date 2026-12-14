"""Compare an English wiki topic or save drafts directly from local data."""

from __future__ import annotations

import asyncio
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING

from textual import events
from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from PyPoE.cli import contract
from PyPoE.tui.app import Matches, _literal, plain_text
from PyPoE.tui.chrome import HeaderLine
from PyPoE.tui.review import Pages, ReviewScreen
from PyPoE.tui.session import Source
from PyPoE.wiki.poe2.publishing.release import TOPICS as RELEASE_TOPICS
from PyPoE.wiki.poe2.publishing.release.review import Review
from PyPoE.wiki.poe2.publishing.release.selection import ARTICLE_TOPICS

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell

TOPICS = {
    "gem": "gems",
    "item": "base items",
    "mod": "modifiers",
    "passive": "passive skills",
    "area": "areas",
    "ascendancy": "ascendancies",
    "module": "Lua modules",
    "data": "game tables",
}
FORMATS = {"wikitext": "Wikitext", "lua": "Lua"}


class WikiUpdates(Screen[None]):
    app: Shell
    AUTO_FOCUS = "#actions"
    BINDINGS = [
        ("slash", "search", "Find"),
        ("down", "browse", "Browse"),
        ("escape", "back", "Back"),
    ]

    def compose(self) -> ComposeResult:
        self.source = self.app.session.source
        header = HeaderLine("Wiki updates")
        header.context.update(f"PoE {self.source.game} · {self.source.build or 'Local files'}")
        yield header
        yield Static(
            "Compare articles, review batches or save drafts."
            if self.source.game == 2
            else "Save local drafts for review.",
            id="info",
        )
        self.actions = Matches(id="actions")
        yield self.actions
        self.search = Input(placeholder="Find a topic or action", id="query")
        self.search.display = False
        yield self.search
        yield Static("↑↓ Browse   / Find   Enter Choose   Esc Back", id="keys")

    def on_mount(self) -> None:
        self.filter("")

    def filter(self, query: str) -> None:
        terms = query.casefold().split()
        game = self.source.game
        actions = []
        for topic, name in TOPICS.items():
            if game == 2:
                actions.append((f"Preview {name}", f"Preview-{topic}"))
            if topic == "module":
                actions.extend(
                    (f"Export Lua module: {module}", f"Export-module:{module}")
                    for module in contract.module_names(game)
                )
            elif contract.bulk_formats(topic, game):
                actions.append((f"Export {name}", f"Export-{topic}"))
        options = [
            Option(label, id=key)
            for label, key in actions
            if all(term in f"{label} {key}".casefold() for term in terms)
        ]
        self.actions.set_options(options)
        self.actions.highlighted = 0 if options else None
        self.actions.border_title = (
            f"PoE {game} · {len(options)} actions" if options else "No matches"
        )

    def action_search(self) -> None:
        self.search.display = True
        self.search.focus()

    def action_browse(self) -> None:
        self.actions.focus()

    def action_back(self) -> None:
        if not self.search.display:
            self.dismiss()
            return
        self.search.value = ""
        self.search.display = False
        self.actions.focus()

    def on_input_changed(self, event: Input.Changed) -> None:
        self.filter(event.value.strip())

    def on_input_submitted(self) -> None:
        self.actions.focus()
        self.actions.action_select()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option.id:
            action, topic = event.option.id.split("-", 1)
            topic, _, module = topic.partition(":")
            self.app.push_screen(
                WikiTask(self.source, topic, export=action == "Export", module=module or None)
            )


class WikiTask(Screen[None]):
    app: Shell
    AUTO_FOCUS = "#snapshot"
    BINDINGS = [
        ("escape", "back", "Back"),
        ("f2", "source_details", "Source"),
        ("f5", "start", "Start"),
        ("f6", "mode", "Switch source"),
        ("f7", "create", "Include new pages"),
        ("f8", "selection", "Use reviewed changes"),
    ]
    DEFAULT_CSS = """
    WikiTask HeaderLine { margin: 0 0 1 0; }
    WikiTask.narrow HeaderLine { margin: 0; }
    WikiTask.narrow .brand { display: none; }
    WikiTask.narrow .view { margin-left: 0; }
    WikiTask #source-path { max-height: 2; padding: 0 1; }
    WikiTask #status { height: auto; max-height: 3; }
    WikiTask #keys { dock: bottom; }
    """

    def __init__(self, source: Source, topic: str, *, export: bool, module: str | None = None):
        super().__init__()
        self.source = source
        self.topic = topic
        self.export = export
        self.module = module
        self.topic_label = f"Lua module: {module}" if module else TOPICS[topic]
        self.formats = contract.bulk_formats(topic, source.game) if export else ()
        self.live = False
        self.create = False
        self.articles = not export and RELEASE_TOPICS.get(topic) in ARTICLE_TOPICS
        self.selected_only = False
        self.busy = False

    def compose(self) -> ComposeResult:
        header = HeaderLine(("Export " if self.export else "Preview ") + self.topic_label)
        header.context.update(f"PoE {self.source.game} · {self.source.build or 'Local files'}")
        yield header
        yield Static(plain_text(str(self.source.root)), id="source-path", markup=False)
        self.mode = Static(id="info")
        yield self.mode
        self.snapshot = Input(placeholder="Path to pages.jsonl.gz", id="snapshot")
        self.snapshot.border_title = "Saved wiki snapshot"
        yield self.snapshot
        self.reviewed = Input(placeholder="Path to reviewed.jsonl", id="reviewed")
        self.reviewed.border_title = "Reviewed changes"
        self.reviewed.display = False
        yield self.reviewed
        folder = Path("releases").absolute()
        if self.export:
            name = self.module or self.topic_label
            stem = f"{name} {self.source.build or 'drafts'}"
            folder = Path(stem).absolute()
            index = 1
            while folder.exists() or folder.is_symlink():
                index += 1
                folder = folder.with_name(f"{stem} ({index})")
        self.output = Input(str(folder), id="state-dir", select_on_focus=True)
        self.output.border_title = "New folder" if self.export else "Reports folder"
        yield self.output
        self.status = Static(markup=False, id="status")
        yield self.status
        self.keys = Static(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.refresh_mode()

    def on_resize(self, event: events.Resize) -> None:
        self.set_class(event.size.width < 58, "narrow")

    def action_source_details(self) -> None:
        if self.busy:
            return
        source = self.source
        lines = [
            f"PoE {source.game} · {source.build or 'Local files'}",
            str(source.root),
            self.language,
        ]
        if not self.export:
            lines.extend(
                ["", "Live wiki" if self.live else self.snapshot.value or "Choose a snapshot"]
            )
            if self.selected_only:
                lines.extend(["", "Reviewed changes", self.reviewed.value])
        lines.extend(["", "New folder" if self.export else "Reports folder", self.output.value])
        self.app.push_screen(Pages("Selected data", "\n".join(lines)))

    def refresh_mode(self) -> None:
        self.snapshot.display = not self.live and not self.export
        self.reviewed.display = self.selected_only
        self.status.remove_class("error")
        if self.export:
            self.mode.update(f"Offline · {self.language} · {FORMATS[self.formats[0]]}")
            switch = f"F6 {FORMATS[self.formats[1]]}  " if len(self.formats) > 1 else ""
            self.keys.update(f"F5 Export  {switch}F2 Source  Esc Back")
            self.status.update("Choose a new folder. Existing files are safe.")
            self.output.focus()
            return
        self.mode.update(
            "Live · Read PoE2Wiki in English"
            if self.live
            else "Snapshot · Compare English pages offline"
        )
        switch = "" if self.app.session.offline else "F6 File  " if self.live else "F6 Live  "
        if self.topic == "data" or self.articles:
            switch += "F7 Existing only  " if self.create else "F7 Include new  "
        if self.articles:
            switch += "F8 Full topic  " if self.selected_only else "F8 Selection  "
        self.keys.update(f"F5 Compare  {switch}F2 Source  Esc Back")
        self.status.update(
            "This comparison only saves local reports."
            if self.live
            else "A partial snapshot can show missing pages."
        )
        (self.output if self.live else self.snapshot).focus()

    @property
    def language(self) -> str:
        if self.export and self.source.game == 1:
            return "Profile language"
        if self.export and self.source.game == 2 and self.topic != "data":
            return self.source.language
        return "English"

    def action_create(self) -> None:
        if not self.busy and not self.export and (self.topic == "data" or self.articles):
            self.create = not self.create
            self.refresh_mode()

    def action_selection(self) -> None:
        if self.busy or not self.articles:
            return
        self.selected_only = not self.selected_only
        self.refresh_mode()
        if self.selected_only:
            self.reviewed.focus()

    def action_mode(self) -> None:
        if self.busy:
            return
        if self.export:
            if len(self.formats) < 2:
                return
            self.formats = self.formats[1:] + self.formats[:1]
        elif not self.app.session.offline:
            self.live = not self.live
        self.refresh_mode()

    def action_back(self) -> None:
        if not self.busy:
            self.dismiss()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input is self.snapshot and event.value:
            (self.reviewed if self.selected_only else self.output).focus()
        elif event.input is self.reviewed and event.value:
            self.output.focus()
        else:
            self.action_start()

    def request(self) -> contract.BulkExport | contract.ReleasePreview:
        source = self.source
        if source.game == 2 and not source.build:
            raise ValueError("Choose an exact build in Game Data (F3).")
        if self.export:
            export = contract.bulk_export(
                self.topic,
                game=source.game,
                patch=source.build,
                language=self.language,
                data_dir=source.directory(),
                output_dir=self.output.value,
                format=self.formats[0],
                module=self.module,
                config=self.app.session.path if source.game == 1 else None,
            )
            if export.directory.exists() or export.directory.is_symlink():
                raise ValueError("That folder already exists. Choose a new name.")
            return export
        return contract.release_preview(
            self.topic,
            game=source.game,
            patch=source.build or "",
            data_dir=source.directory(),
            state_dir=self.output.value,
            snapshot=None if self.live else self.snapshot.value,
            live=self.live,
            create=self.create,
            reviewed=self.reviewed.value if self.selected_only else None,
        )

    def action_start(self) -> None:
        if self.busy or self.app.write_task:
            return
        try:
            request = self.request()
        except (ValueError, OSError) as exc:
            self.problem(str(exc))
            return
        self.busy = True
        self.output.disabled = self.snapshot.disabled = self.reviewed.disabled = True
        self.status.remove_class("error")
        self.keys.update("Saving local files. No wiki edits.")
        self.app.write_task = asyncio.create_task(self.execute(request))

    def problem(self, message: str) -> None:
        self.status.add_class("error")
        self.status.update(plain_text(message))

    async def execute(self, request: contract.BulkExport | contract.ReleasePreview) -> None:
        start = monotonic()
        verb = "Exporting" if self.export else "Comparing"

        def progress() -> None:
            self.status.update(
                f"{verb} {self.topic_label} · {int(monotonic() - start)}s\n{request.directory}"
            )

        progress()
        timer = self.set_interval(1, progress)
        message, failed = "Interrupted. Check the destination.", True
        try:
            result = await self.app.runner(request.argv, durable=True)
            error = _literal(result.stderr)
            if isinstance(request, contract.BulkExport):
                failed = bool(result.returncode) or not request.directory.is_dir()
                message = (
                    "Export incomplete" if failed else "Export complete"
                ) + f"\n{request.directory}"
                report = request.report
                if report and (not report.is_file() or report.is_symlink()):
                    report = None
                self.app.push_screen(
                    Pages(f"Export {self.topic_label}", f"{message}\n\n{error}", report=report)
                )
            else:
                if not request.directory.is_dir():
                    raise ValueError(error or "No report was saved. Check the reports folder.")
                review = await asyncio.to_thread(Review.read, request.directory)
                failed = bool(result.returncode) or not review.completed
                message = ("Check reports in " if failed else "Reports saved in ") + str(
                    request.directory
                )
                self.app.push_screen(
                    ReviewScreen(review, result.returncode, error, preview=request)
                )
        except (OSError, RuntimeError, ValueError) as exc:
            message, failed = str(exc) or "The command timed out.", True
        finally:
            timer.stop()
            self.output.disabled = self.snapshot.disabled = self.reviewed.disabled = False
            self.busy = False
            self.app.write_task = None
            self.refresh_mode()
            self.status.update(plain_text(message))
            self.status.set_class(failed, "error")
