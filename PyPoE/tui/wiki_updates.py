"""Compare an English wiki topic or save drafts directly from local data."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from textual import events
from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from PyPoE.cli import contract
from PyPoE.tui.app import Matches, _literal, plain_text
from PyPoE.tui.choices import Choices, LocalPath
from PyPoE.tui.chrome import HeaderLine, NavigationLabel, navigation_label, topic_kind
from PyPoE.tui.controls import Confirm
from PyPoE.tui.feedback import KeyBar, StatusLine
from PyPoE.tui.review import Pages, ReviewScreen, count_text
from PyPoE.tui.runner import run_cli, stop_progress
from PyPoE.tui.session import Source
from PyPoE.tui.wiki_library import History, WikiCopies, copy_label
from PyPoE.wiki.poe2.publishing.release import TOPICS as RELEASE_TOPICS
from PyPoE.wiki.poe2.publishing.release.review import Decision, Review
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


class WikiUpdates(Choices):
    heading = "Wiki tools"
    prompt = "Find a workflow or topic"
    help_text = (
        "Compare checks local game data against English PoE2Wiki pages. It saves reports and opens a review, not a wiki edit.\n\n"
        "Save drafts generates files from game data alone, in the chosen language where supported.\n\n"
        "Review history reopens comparisons. Offline copies are downloaded pages, not game builds. "
        "Advanced tools work with Lua modules and game tables.\n\nType a topic or task to filter. Manage builds under Home → Game data."
    )

    def __init__(self, section: str = "") -> None:
        super().__init__()
        self.section = section
        self.kind = self.choice_kind(section or "wiki")
        self.heading = {
            "compare": "Comparison settings",
            "draft": "Save local drafts",
            "advanced": "Modules and tables",
            "modules": "Save Lua module",
        }.get(section, self.heading)

    def choice_kind(self, key: str) -> str:
        action, _, topic = key.partition(":")
        if action in ("compare", "draft") and topic:
            return topic_kind(topic)
        return {"advanced": "settings", "modules": "module"}.get(action, action)

    def choice_label(self, key: str, label: str) -> NavigationLabel:
        name, sep, hint = plain_text(label).partition(" · ")
        return navigation_label(self.choice_kind(key), name, sep + hint, link=True)

    def refresh_choices(self) -> None:
        source = self.app.session.source
        game = source.game
        self.header.context.update(f"PoE {game} · {source.build or 'No build'}")
        rows = []
        modules = contract.module_names(game)
        articles = [(k, v) for k, v in TOPICS.items() if k not in {"module", "data"}]
        if not self.section:
            if game == 2:
                rows.extend(
                    ("compare:" + key, label.capitalize(), f"{key} preview diff update compare")
                    for key, label in articles
                )
            rows.append(("draft", "Save local drafts · No wiki access", "export wikitext generate"))
            if game == 2:
                rows.extend(
                    [
                        (
                            "history",
                            "Review history · Resume saved work",
                            "review changes selection batch comparison",
                        ),
                        (
                            "copies",
                            "Offline copies · Download or import",
                            "snapshot pages audit",
                        ),
                    ]
                )
            rows.append(
                (
                    "advanced",
                    "Advanced · Lua modules" + (" and tables" if game == 2 else ""),
                    "data",
                )
            )
            # Topic searches can jump directly to a task without expanding the whole menu.
            terms = self.search.value.casefold().split()
            if terms:
                candidates = []
                for topic, label in TOPICS.items():
                    if game == 2 and topic in {"module", "data"}:
                        candidates.append(
                            (
                                "compare:" + topic,
                                f"Compare {label} with wiki",
                                f"{topic} preview diff update outdated",
                            )
                        )
                    if topic != "module" and contract.bulk_formats(topic, game):
                        candidates.append(
                            ("draft:" + topic, f"Save {label} drafts", f"{topic} export wikitext")
                        )
                candidates.extend(
                    ("module:" + name, f"Save Lua module: {name}", "export draft")
                    for name in modules
                )
                if not any(
                    self.matches(label, aliases) for key, label, aliases in rows if ":" not in key
                ):
                    rows.extend(candidates)
        elif self.section == "advanced":
            if game == 2:
                rows.extend(
                    [
                        ("compare:module", "Compare Lua modules with wiki", "preview"),
                        ("compare:data", "Compare game tables with wiki", "preview"),
                        ("draft:data", "Save game tables", "export catalog lua"),
                    ]
                )
            rows.append(("modules", "Save a Lua module…", "export " + " ".join(modules)))
        elif self.section == "modules":
            rows = [("module:" + name, name, "save export lua module") for name in modules]
        else:
            rows = [
                (self.section + ":" + topic, label.capitalize(), topic)
                for topic, label in (TOPICS.items() if self.section == "compare" else articles)
                if self.section == "compare" or contract.bulk_formats(topic, game)
            ]
        session = self.app.session
        source_label = (
            "Offline copy" if session.wiki_copy else "Offline" if session.offline else "Live wiki"
        )
        account = session.reader.user if session.reader else "Anonymous"
        if source_label == "Live wiki":
            source_label += " · " + account
        self.info.update(
            {
                "compare": "Choose a topic to configure for this session. No wiki requests.",
                "draft": "Generate files from game data without reading the wiki.",
                "": plain_text(f"{source_label} · Choose a topic to compare. No wiki edits.")
                if game == 2
                else "Save local drafts from game data.",
            }.get(self.section, "Choose a task.")
        )
        self.render_choices(
            rows,
            "Choose a topic"
            if self.section in {"draft", "compare"}
            else "Compare articles and tools"
            if not self.section and game == 2
            else "Wiki tools",
        )

    def on_screen_resume(self) -> None:
        if self.section == "compare" and self.app.session.source.game != 2:
            self.dismiss()
        elif hasattr(self, "actions"):
            current = self.actions.highlighted_option
            self.refresh_choices()
            if current:
                self.actions.highlighted = next(
                    (i for i, row in enumerate(self.actions.options) if row.id == current.id), 0
                )

    def choose(self, key: str) -> None:
        if key == "history":
            self.app.push_screen(History())
        elif key == "copies":
            self.app.push_screen(WikiCopies(), self.selected_copy)
        elif ":" not in key:
            self.app.push_screen(WikiUpdates(key))
        else:
            kind, topic = key.split(":", 1)
            self.app.push_screen(
                WikiTask(
                    self.app.session.source,
                    "module" if kind == "module" else topic,
                    export=kind != "compare",
                    direct=kind == "compare" and self.section != "compare",
                    preferences=self.section == "compare",
                    module=topic if kind == "module" else None,
                )
            )

    def selected_copy(self, path: Path | None) -> None:
        if path:
            self.status.show("Offline copy selected for comparisons.", "success")


@dataclass(frozen=True)
class Recheck:
    """The exact rows shown for approval. Never fall back to a whole-topic read."""

    review: Review
    rows: tuple[Decision, ...]
    path: Path | None

    def prepare(self) -> Path:
        if self.path is None:
            return self.review.save_selection(self.rows).path
        if self.review.restore(self.path) != set(self.rows):
            raise ValueError("Saved review changed. Open the comparison again.")
        return self.path


class WikiTask(Screen[None]):
    app: Shell
    AUTO_FOCUS = "#actions"
    BINDINGS = [
        ("escape", "back", "Back"),
        ("space", "toggle_new_pages", "Toggle"),
    ]
    DEFAULT_CSS = """
    WikiTask #status { height: auto; max-height: 3; }
    WikiTask.compact HeaderLine { margin: 0; }
    WikiTask #info { max-height: 3; }
    """
    help_text = (
        "Choose a topic under Wiki to compare it. Select saved pages under Wiki → Offline copies. "
        "Live requests require approval and use the account in Settings → Wiki account. "
        "Public edits always require a separate confirmation.\n\n"
        "Smart matching checks renamed and duplicate articles. Quick checks game titles only. "
        "Exhaustive checks every item article. Live comparisons check current revisions. "
        "Include new pages to propose creations. Drafts write new local files only."
    )

    def __init__(
        self,
        source: Source,
        topic: str,
        *,
        export: bool,
        direct: bool = False,
        preferences: bool = False,
        module: str | None = None,
        selection: Recheck | None = None,
        create: bool = False,
        build: str | None = None,
    ):
        super().__init__()
        self.source = source
        self.topic = topic
        self.export = export
        self.direct = direct
        self.preferences = preferences and not export
        self.module = module
        self.topic_label = f"Lua module: {module}" if module else TOPICS[topic]
        self.formats = contract.bulk_formats(topic, source.game) if export else ()
        self.discovery = ("smart", "quick", "exhaustive")
        self.seed_dump: Path | None = None
        self.create = create
        self.articles = not export and RELEASE_TOPICS.get(topic) in ARTICLE_TOPICS
        self.reviewed = selection
        self.required_build = build
        self.busy = False

    def compose(self) -> ComposeResult:
        session = self.app.session
        self.snapshot = session.wiki_copy
        if not self.export and not self.reviewed and self.topic in session.wiki_options:
            discovery, self.seed_dump, self.create = session.wiki_options[self.topic]
            index = self.discovery.index(discovery)
            self.discovery = self.discovery[index:] + self.discovery[:index]
        self.live = (
            not self.export and not session.offline and (not self.snapshot or bool(self.reviewed))
        )
        self.title_text = (
            "Save " if self.export else "Configure " if self.preferences else "Compare "
        ) + self.topic_label
        self.header = HeaderLine(self.title_text, topic_kind(self.topic))
        yield self.header
        self.info = Static(id="info", markup=False)
        yield self.info
        self.actions = Matches(id="actions", markup=False)
        yield self.actions
        self.custom_folder = False
        self.output = self.new_folder() if self.export else session.reports
        self.status = StatusLine(markup=False, id="status")
        yield self.status
        self.keys = KeyBar(id="keys")
        yield self.keys

    def new_folder(self) -> Path:
        stem = f"{self.module or self.topic_label} {self.source.build or 'drafts'}"
        folder = Path(stem).absolute()
        index = 1
        while folder.exists() or folder.is_symlink():
            index += 1
            folder = folder.with_name(f"{stem} ({index})")
        return folder

    def on_mount(self) -> None:
        self.refresh_mode()
        if (
            self.direct
            and self.actions.highlighted_option
            and self.actions.highlighted_option.id == "run"
        ):
            self.call_after_refresh(self.action_start)

    def on_resize(self, event: events.Resize) -> None:
        compact = event.size.height < 19
        self.set_class(compact, "compact")
        if hasattr(self, "form_rows") and compact != self.compact_rows:
            row = self.actions.highlighted_option
            self.render_rows(row.id if row and row.id else "run")
        self.keys.styles.height = 2 if event.size.width < 82 else 1
        self.update_header()

    @property
    def language(self) -> str:
        if self.export and self.source.game == 1:
            return "Profile language"
        if self.export and self.topic != "data":
            return self.source.language
        return "English"

    def action_source_details(self) -> None:
        if self.busy:
            return
        lines = [self.source.label, f"Task language: {self.language}"]
        if not self.export:
            lines.extend(
                [
                    "Live PoE2Wiki"
                    if self.live
                    else str(self.snapshot or "Choose an offline copy"),
                    count_text(len(self.reviewed.rows), "selected article")
                    if self.reviewed
                    else "Whole topic",
                ]
            )
        lines.extend(["New folder" if self.export else "Reports folder", str(self.output)])
        self.app.push_screen(Pages("Task details", "\n".join(lines)))

    def update_header(self) -> None:
        context = f"PoE {self.source.game} · {self.source.build or 'No build'}"
        self.header.context.update(context)
        # Preserve the title gutter and source; the options heading already
        # names the operation when a long title won't fit next to the build.
        title = self.title_text
        if len(title) + len(context) + 14 > self.size.width:
            title = self.module or self.topic_label.capitalize()
        self.header.query_one(".view", Static).update(
            navigation_label(topic_kind(self.topic), title + " ")
        )

    def refresh_mode(self, focus: str = "run") -> None:
        source = self.source
        self.update_header()
        self.status.remove_class("error")
        rows: list[Option | None] = []
        self.enter_hints: dict[str, str] = {}
        verb = "Save drafts" if self.export else "Compare"

        def field(
            key: str, kind: str, name: str, value: str, action: str, *, link: bool = False
        ) -> Option:
            self.enter_hints[key] = action
            return Option(
                navigation_label(kind, name.ljust(20), plain_text(value), link=link), id=key
            )

        if self.export:
            self.info.update(f"Local files only · {self.language} · {FORMATS[self.formats[0]]}")
            if len(self.formats) > 1:
                rows.append(
                    field("format", "switch", "Format", FORMATS[self.formats[0]], "Cycle format")
                )
            message = "Creates a new folder. No wiki access."
        else:
            self.info.update(
                "Session preferences · No wiki access"
                if self.preferences
                else "English · Local report · No wiki edits"
            )
            if self.preferences and self.topic in {"gem", "item"}:
                rows.append(
                    field(
                        "discovery",
                        "switch",
                        "Article matching",
                        self.discovery[0].capitalize(),
                        "Change matching",
                    )
                )
                if self.discovery[0] != "quick":
                    rows.append(
                        field(
                            "seed",
                            "edit",
                            "Wiki XML dump",
                            self.seed_dump.name if self.seed_dump else "Optional",
                            "Clear dump" if self.seed_dump else "Choose dump",
                        )
                    )
            if self.preferences and (self.articles or self.topic == "data"):
                rows.append(
                    field(
                        "create",
                        "on" if self.create else "off",
                        "Include new pages",
                        "On" if self.create else "Off",
                        "Toggle",
                    )
                )
            message = "Live PoE2Wiki · Requires approval" if self.live else "Offline copy"
            if self.preferences:
                message = "Applies to future comparisons in this session."
                if self.discovery[0] == "quick":
                    message = "Titles only. May miss renamed or duplicate articles."
            elif self.snapshot and not self.live:
                message = f"{copy_label(self.snapshot)} · Partial copies may show missing pages."
        if self.export or self.preferences:
            path = str(self.output)
            rows.append(
                field(
                    "folder",
                    "edit",
                    "New folder" if self.export else "Report location",
                    path if len(path) < 30 else "…/" + self.output.name[-28:],
                    "Edit path",
                )
            )
        rows.append(field("details", "info", "Details", "Full paths", "Show details", link=True))
        blocked = False
        if self.preferences:
            verb = "Apply for session"
            rows.append(Option(navigation_label("save", verb), id="run"))
        elif (
            not source.root
            or (source.game == 2 and not source.build)
            or (self.required_build and self.required_build != source.build)
        ):
            blocked = True
            message = (
                f"Choose game version {self.required_build or 'and folder'} under Home → Game data."
            )
        elif not self.export and not self.live and not self.snapshot:
            blocked = True
            message = "Select or import pages under Wiki → Offline copies."
        else:
            rows.append(
                Option(
                    navigation_label(
                        "run", f"{verb} {self.topic_label}" + ("…" if self.live else "")
                    ),
                    id="run",
                )
            )
        if blocked:
            rows.append(Option(navigation_label("back", "Back"), id="back"))
            self.enter_hints["back"] = "Back"
            focus = "back"
        self.enter_hints["run"] = verb
        self.status.show(message, "warning" if blocked else "info")
        self.form_rows = rows
        self.render_rows(focus)
        self.actions.border_title = (
            "Draft options"
            if self.export
            else "Wiki preferences"
            if self.preferences
            else "Compare"
        )
        self.actions.focus()
        self.update_keys()

    def render_rows(self, focus: str) -> None:
        self.compact_rows = self.size.height < 19
        # OptionList stores a divider on the preceding option. Rebuild wrappers
        # rather than carrying a wide layout's dividers across a resize.
        self.actions.set_options(
            [
                Option(row.prompt, id=row.id) if row else None
                for row in self.form_rows
                if row or not self.compact_rows
            ]
        )
        self.focus_setting(focus)

    def update_keys(self) -> None:
        option = self.actions.highlighted_option
        if self.busy or option is None or option.id not in self.enter_hints:
            return
        activate = (
            "Space Toggle" if option.id == "create" else f"Enter {self.enter_hints[option.id]}"
        )
        self.keys.update(f"↑↓ Move  {activate}  F1 Help  Esc Back")

    def on_option_list_option_highlighted(self) -> None:
        self.update_keys()

    def action_toggle_new_pages(self) -> None:
        row = self.actions.highlighted_option
        if not self.busy and row and row.id == "create":
            self.actions.action_select()

    def focus_setting(self, key: str) -> None:
        self.actions.highlighted = next(
            (i for i, row in enumerate(self.actions.options) if row.id == key), 0
        )
        self.actions.call_after_refresh(self.actions.scroll_to_highlight)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if self.busy or not self.is_active or event.option is not self.actions.highlighted_option:
            return
        key = event.option.id
        if key == "run":
            self.action_start()
        elif key == "back":
            self.action_back()
        elif key == "details":
            self.action_source_details()
        elif key == "folder":
            self.app.push_screen(
                LocalPath(
                    "New folder" if self.export else "Reports folder",
                    "Choose an unused folder."
                    if self.export
                    else "Each comparison gets its own folder.",
                    str(self.output),
                ),
                self.set_folder,
            )
        elif key == "format":
            self.formats = self.formats[1:] + self.formats[:1]
            self.refresh_mode("format")
        elif key == "discovery":
            self.discovery = self.discovery[1:] + self.discovery[:1]
            self.refresh_mode("discovery")
        elif key == "seed":
            if self.seed_dump:
                self.seed_dump = None
                self.refresh_mode("seed")
            else:
                self.app.push_screen(
                    LocalPath(
                        "Wiki XML dump",
                        "Trusted PoE2Wiki XML, .xml.gz or .xml.bz2. Live revisions are checked.",
                    ),
                    self.set_dump,
                )
        elif key == "create":
            self.create = not self.create
            self.refresh_mode("create")

    def set_dump(self, path: Path | None) -> None:
        if path:
            self.seed_dump = path
            self.refresh_mode("seed")

    def set_copy(self, path: Path | None) -> None:
        if path:
            self.snapshot = path
            self.live = False
            self.refresh_mode()

    def set_folder(self, path: Path | None) -> None:
        if path:
            self.output = path
            self.custom_folder = True
            self.refresh_mode()

    def action_back(self) -> None:
        if not self.busy:
            self.dismiss()
        elif self.app.write_task:
            self.keys.update("Stopping…")
            stop_progress(self.app.write_task)

    def request(
        self, reviewed: Path | None = None
    ) -> contract.BulkExport | contract.ReleasePreview:
        source = self.source
        if not source.root or (source.game == 2 and not source.build):
            self.focus_setting("data")
            raise ValueError("Choose a game folder and version in Game data.")
        if self.required_build and self.required_build != source.build:
            raise ValueError(f"This review needs game version {self.required_build}.")
        if self.export:
            export = contract.bulk_export(
                self.topic,
                game=source.game,
                patch=source.build,
                language=self.language,
                data_dir=source.directory(),
                output_dir=self.output,
                format=self.formats[0],
                module=self.module,
                config=self.app.session.path if source.game == 1 else None,
            )
            if export.directory.exists() or export.directory.is_symlink():
                self.focus_setting("folder")
                raise ValueError("That folder already exists. Choose a new name.")
            return export
        if self.output.exists() and not self.output.is_dir():
            self.focus_setting("folder")
            raise ValueError("Choose a folder for reports, not a file.")
        if self.live and self.app.session.offline:
            raise ValueError("Live reads are unavailable offline. Choose an offline copy.")
        if not self.live and (not self.snapshot or not self.snapshot.is_file()):
            self.focus_setting("copy")
            raise ValueError(
                "Choose Offline copy to import saved pages."
                if self.app.session.offline
                else "Choose Offline copy to download or import saved pages."
            )
        if self.reviewed and (not reviewed or not reviewed.is_file()):
            raise ValueError("Saved review not found. Reopen Wiki → Review history.")
        return contract.release_preview(
            self.topic,
            game=source.game,
            patch=source.build or "",
            data_dir=source.directory(),
            state_dir=self.output,
            snapshot=None if self.live else self.snapshot,
            live=self.live,
            login_reader=self.live and self.app.session.reader is not None,
            seed_dump=self.seed_dump if self.live and self.discovery[0] != "quick" else None,
            discovery=self.discovery[0] if self.live and self.topic in {"item", "gem"} else None,
            create=self.create,
            reviewed=reviewed,
        )

    def action_start(self) -> None:
        if self.busy or self.app.write_task:
            return
        if self.preferences:
            if self.output.exists() and not self.output.is_dir():
                self.status.show("Choose a folder for reports, not a file.", "error")
                return
            self.app.session.reports = self.output
            self.app.session.wiki_options[self.topic] = (
                self.discovery[0],
                self.seed_dump,
                self.create,
            )
            self.app.notify(f"Preferences applied for {self.topic_label} this session.")
            self.dismiss()
            return
        if self.live:
            reader = self.app.session.reader
            scope = (
                count_text(len(self.reviewed.rows), "selected article")
                if self.reviewed
                else "Whole topic"
            )
            message = (
                f"{scope}: {self.topic_label} · PoE 2 {self.source.build}\n"
                f"Account: {reader.user if reader else 'Anonymous'}\n\n"
                "Read pages from www.poe2wiki.net and save a local report. No wiki edits."
            )

            if self.topic in {"gem", "item"} and self.discovery[0] != "quick":
                message += " Checks the item index for renamed or duplicate articles."
            if self.reviewed:
                message += "\n\n" + "\n".join(row.title for row in self.reviewed.rows)

            def answer(approved: bool | None) -> None:
                if not self.is_active:
                    return
                if not approved:
                    if self.direct:
                        self.dismiss()
                    return
                if (
                    self.app.session.offline
                    or self.app.session.reader is not reader
                    or self.app.session.source != self.source
                ):
                    self.status.show(
                        "Account or game data changed. Start the comparison again.", "error"
                    )
                    return
                self.start_request()

            self.app.push_screen(
                Confirm("Compare online?", plain_text(message), f"Compare {self.topic_label}"),
                answer,
            )
            return
        self.start_request()

    def start_request(self) -> None:
        if self.busy or self.app.write_task or not self.is_active:
            return
        self.busy = self.actions.disabled = True
        self.status.remove_class("error")
        self.keys.update("Esc Stop  No wiki edits")
        self.app.write_task = asyncio.create_task(self.execute())

    async def execute(self) -> None:
        verb = "Saving" if self.export else "Comparing"
        message, failed = "Interrupted. Check the destination.", True
        stopped = False
        try:
            reviewed = None
            if self.reviewed:
                with self.status.activity("Checking selected articles"):
                    reviewed = await asyncio.to_thread(self.reviewed.prepare)
            request = self.request(reviewed)
            with self.status.activity(f"{verb} {self.topic_label}", str(request.directory)):
                if self.app.runner is run_cli and "--login-reader" in request.argv:
                    result = await run_cli(
                        request.argv, durable=True, reader=self.app.session.reader
                    )
                else:
                    result = await self.app.runner(request.argv, durable=True)
            error = _literal(result.stderr)
            if isinstance(request, contract.BulkExport):
                failed = bool(result.returncode) or not request.directory.is_dir()
                message = (
                    "Save incomplete" if failed else "Drafts saved"
                ) + f"\n{request.directory}"
                report = request.report
                if report and (not report.is_file() or report.is_symlink()):
                    report = None
                self.app.push_screen(
                    Pages(f"Drafts: {self.topic_label}", f"{message}\n\n{error}", report=report)
                )
            else:
                if not request.directory.is_dir():
                    raise ValueError(error or "No report was saved. Check the reports folder.")
                review = await asyncio.to_thread(Review.read, request.directory)
                if review.report.get("reader_login_failed"):
                    raise ValueError(
                        "Sign-in failed. Check Settings → Wiki account. No pages edited."
                    )
                failed = bool(result.returncode) or not review.completed
                message = ("Check reports in " if failed else "Reports saved in ") + str(
                    request.directory
                )
                marked = set(review.changes) if self.reviewed and not failed else None
                screen = ReviewScreen(
                    review, result.returncode, error, preview=request, marked=marked
                )
                if self.direct:
                    self.app.switch_screen(screen)
                else:
                    self.app.push_screen(screen)
        except asyncio.CancelledError:
            message = "Comparison stopped. No wiki edits."
            if self.export:
                message = f"Export stopped. Check for partial drafts in {self.output}"
                if not self.custom_folder:
                    self.output = self.new_folder()
            stopped = True
        except (OSError, RuntimeError, ValueError) as exc:
            message, failed = str(exc) or "The command timed out.", True
        finally:
            self.actions.disabled = False
            self.busy = False
            self.app.write_task = None
            self.refresh_mode()
            self.status.show(
                plain_text(message), "warning" if stopped else "error" if failed else "success"
            )
