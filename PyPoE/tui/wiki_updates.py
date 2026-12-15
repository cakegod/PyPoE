"""Compare an English wiki topic or save drafts directly from local data."""

from __future__ import annotations

import asyncio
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
from PyPoE.tui.manage import Manage
from PyPoE.tui.reader_login import ReaderSetup
from PyPoE.tui.review import Pages, ReviewScreen
from PyPoE.tui.runner import run_cli, stop_progress
from PyPoE.tui.session import Source
from PyPoE.tui.wiki_library import History, WikiCopies, copy_label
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


class WikiUpdates(Choices):
    heading = "Wiki tools"
    prompt = "Find a workflow or topic"
    help_text = (
        "Compare checks local game data against English PoE2Wiki pages. It saves reports and opens a review, not a wiki edit.\n\n"
        "Save drafts generates files from game data alone, in the chosen language where supported.\n\n"
        "Review history reopens comparisons. Offline copies are downloaded pages, not game builds. "
        "Advanced tools work with Lua modules and game tables.\n\nType a topic or task to filter. F3 manages game data."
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
        self.header.context.update(f"PoE {game} · {source.build or 'Game data: F3'}")
        rows = []
        modules = contract.module_names(game)
        articles = [(k, v) for k, v in TOPICS.items() if k not in {"module", "data"}]
        if not self.section:
            if game == 2:
                rows.extend(
                    ("compare:" + key, label.capitalize(), f"{key} preview diff update compare")
                    for key, label in articles
                )
                if not self.app.session.offline:
                    rows.append(("reader", "Bot login…", "sign in account credentials"))
                rows.append(
                    (
                        "compare",
                        "Comparison settings…",
                        "options discovery scope English live",
                    )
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
            rows.append(("data", "Game data…", "build folder version"))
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
                for topic, label in articles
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
                "compare": "Check English pages and save reports. No wiki edits.",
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

    def action_data(self) -> None:
        self.app.push_screen(Manage(), self.managed)

    BINDINGS = [("f3", "data", "Game data")]

    def managed(self, _: None) -> None:
        self.app.managed(None)
        if self.is_active:
            self.refresh_choices()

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
        if key == "reader":
            self.app.push_screen(ReaderSetup())
        elif key == "data":
            self.action_data()
        elif key == "history":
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
                    direct=not self.section
                    and kind == "compare"
                    and topic not in {"module", "data"},
                    module=topic if kind == "module" else None,
                )
            )

    def selected_copy(self, path: Path | None) -> None:
        if path:
            self.status.show("Offline copy selected for comparisons.", "success")


class WikiTask(Screen[None]):
    app: Shell
    AUTO_FOCUS = "#actions"
    BINDINGS = [
        ("escape", "back", "Back"),
        ("f2", "source_details", "Details"),
        ("f3", "data", "Game data"),
        ("f5", "start", "Run"),
        ("space", "toggle_new_pages", "Toggle"),
    ]
    DEFAULT_CSS = """
    WikiTask #status { height: auto; max-height: 3; }
    WikiTask.compact HeaderLine { margin: 0; }
    WikiTask #info { max-height: 3; }
    """
    help_text = (
        "Use ↑↓ to move. Enter opens a chevron, edits a pencil field or selects a source. Space toggles a switch. Choose Details for full paths, Game data for the game version or Compare to start. Esc stops it. Completed cache batches are kept.\n\n"
        "Live reads current English pages over the internet; it requires no login. Open Bot login for higher read limits or to sign in for publishing. You can save a verified login in your OS keyring. An offline copy contains page text and revisions from an earlier download. Choose Offline copy to download or import one.\n\n"
        "Smart uses Cargo and the live item index. Quick looks up game titles only and may miss renamed or duplicate articles. Exhaustive checks every item article. Publishing always rechecks all identities.\n\n"
        "Scope defaults to the whole topic. Choose a saved review to recheck only its articles. Include new pages to propose creations. "
        "Comparisons save reports in separate folders. Drafts write new local files only. Neither operation publishes."
    )

    def __init__(
        self,
        source: Source,
        topic: str,
        *,
        export: bool,
        direct: bool = False,
        module: str | None = None,
        selection: Path | None = None,
        create: bool = False,
        build: str | None = None,
    ):
        super().__init__()
        self.source = source
        self.topic = topic
        self.export = export
        self.direct = direct and not export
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
        self.title_text = ("Save " if self.export else "Compare ") + self.topic_label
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

    def action_data(self) -> None:
        if not self.busy:
            self.app.push_screen(Manage(), self.managed)

    def managed(self, _: None) -> None:
        self.app.managed(None)
        source = self.app.session.source
        if source.game != self.source.game:
            self.dismiss()
            return
        self.source = source
        if self.export and not self.custom_folder:
            self.output = self.new_folder()
        self.refresh_mode()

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
                    f"Scope: {self.reviewed or 'Whole topic'}",
                ]
            )
        lines.extend(["New folder" if self.export else "Reports folder", str(self.output)])
        self.app.push_screen(Pages("Task details", "\n".join(lines)))

    def update_header(self) -> None:
        context = f"PoE {self.source.game} · {self.source.build or 'F3 Data'}"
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
            self.info.update("English · Local reports · No wiki edits")
            if not self.app.session.offline:
                rows.append(
                    field(
                        "live",
                        "active" if self.live else "pending",
                        "Live PoE2Wiki",
                        "Selected" if self.live else "Use live pages",
                        "Use live pages",
                    )
                )
            offline = not self.live and self.snapshot is not None
            rows.append(
                field(
                    "copy",
                    "active" if offline else "pending",
                    "Offline copy",
                    "Selected" if offline else "Choose copy",
                    "Change copy" if offline else "Choose copy",
                    link=True,
                )
            )
            if self.live and self.topic in {"gem", "item"}:
                rows.append(
                    field(
                        "discovery",
                        "switch",
                        "Discovery",
                        self.discovery[0].capitalize(),
                        "Cycle discovery",
                    )
                )
                if self.discovery[0] != "quick":
                    rows.append(
                        field(
                            "seed",
                            "edit",
                            "Seed from XML",
                            self.seed_dump.name if self.seed_dump else "Optional",
                            "Clear dump" if self.seed_dump else "Choose dump",
                        )
                    )
            if self.live:
                rows.append(
                    field(
                        "reader",
                        "active" if self.app.session.reader else "pending",
                        "Bot login",
                        f"Bot · {self.app.session.reader.title_limit}/batch"
                        if self.app.session.reader
                        else "Anonymous",
                        "Set up login",
                        link=True,
                    )
                )
            if self.articles or self.topic == "data":
                rows.append(None)
            if self.articles:
                rows.append(
                    field(
                        "scope",
                        "scope" if not self.reviewed else "back",
                        "Scope",
                        "Saved review" if self.reviewed else "Whole topic",
                        "Clear review" if self.reviewed else "Open reviews",
                        link=not self.reviewed,
                    )
                )
            if self.articles or self.topic == "data":
                rows.append(
                    field(
                        "create",
                        "on" if self.create else "off",
                        "Include new pages",
                        "On" if self.create else "Off",
                        "Toggle",
                    )
                )
            message = (
                "Live PoE2Wiki · Internet required"
                if self.live
                else "A partial copy may show missing pages."
            )
            if self.live and self.discovery[0] == "quick":
                message = "Titles only. May miss renamed or duplicate articles."
            if offline and self.snapshot:
                message = f"{copy_label(self.snapshot)} · {message}"
            if not self.live and not self.snapshot:
                focus = "copy"
                message = (
                    "Offline mode: import a copy or restart without --offline to download."
                    if self.app.session.offline
                    else "Choose a saved copy or download one."
                )
        path = str(self.output)
        rows.append(
            field(
                "folder",
                "edit",
                "New folder" if self.export else "Reports folder",
                path if len(path) < 30 else "…/" + self.output.name[-28:],
                "Edit path",
            )
        )
        rows.append(None)
        rows.append(field("details", "info", "Details", "Full paths", "Show details", link=True))
        rows.append(Option(navigation_label("run", f"{verb} {self.topic_label}"), id="run"))
        self.enter_hints["run"] = verb
        if (
            not source.root
            or (source.game == 2 and not source.build)
            or (self.required_build and self.required_build != source.build)
        ):
            message = (
                f"Choose game version {self.required_build or 'and folder'} in Game data (F3)."
            )
            rows.insert(0, field("data", "data", "Game data", "Set up", "Open setup", link=True))
            focus = "data"
        else:
            rows.insert(
                -1,
                field(
                    "data", "data", "Game data", source.build or "Change", "Open setup", link=True
                ),
            )
        badge = "LOCAL" if self.export else "READ ONLY" if self.live else "OFFLINE"
        self.status.show(f"{badge} · {message}", "warning" if focus == "data" else "info")
        self.form_rows = rows
        self.render_rows(focus)
        self.actions.border_title = "Draft options" if self.export else "Comparison options"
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
        elif key == "data":
            self.action_data()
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
        elif key == "copy":
            self.app.push_screen(WikiCopies(), self.set_copy)
        elif key == "live" and not self.app.session.offline:
            self.live = True
            self.app.session.wiki_copy = None
            self.refresh_mode("run")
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
        elif key == "reader":
            self.app.push_screen(ReaderSetup(), self.reader_configured)
        elif key == "create":
            self.create = not self.create
            self.refresh_mode("create")
        elif key == "scope":
            if self.reviewed:
                self.reviewed = self.required_build = None
                self.refresh_mode("scope")
            else:
                self.app.push_screen(History(self.topic, self.source.build or ""), self.set_review)

    def reader_configured(self, changed: bool | None) -> None:
        self.refresh_mode("reader")
        if changed and (reader := self.app.session.reader):
            high = reader.title_limit > 50
            self.status.show(
                f"Reader verified · Up to {reader.title_limit} pages per batch."
                + ("" if high else " High-volume access not granted."),
                "success" if high else "warning",
            )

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

    def set_review(self, path: Path | None) -> None:
        if path:
            self.reviewed = path
            self.required_build = self.source.build
            self.refresh_mode()

    def action_back(self) -> None:
        if not self.busy:
            self.dismiss()
        elif self.app.write_task:
            self.keys.update("Stopping…")
            stop_progress(self.app.write_task)

    def request(self) -> contract.BulkExport | contract.ReleasePreview:
        source = self.source
        if not source.root or (source.game == 2 and not source.build):
            self.focus_setting("data")
            raise ValueError("Choose a game folder and version in Game data (F3).")
        if self.required_build and self.required_build != source.build:
            raise ValueError(f"This review needs game version {self.required_build} (F3).")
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
        if self.reviewed and not self.reviewed.is_file():
            self.focus_setting("scope")
            raise ValueError("Saved review not found. Change Scope to choose another.")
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
            reviewed=self.reviewed,
        )

    def action_start(self) -> None:
        if self.busy or self.app.write_task:
            return
        try:
            request = self.request()
        except (ValueError, OSError) as exc:
            self.status.show(plain_text(str(exc)), "error")
            return
        if isinstance(request, contract.ReleasePreview) and request.live:
            reader = self.app.session.reader
            scope = "Selected articles" if self.reviewed else "Whole topic"
            message = (
                f"{scope}: {self.topic_label} · PoE 2 {request.patch}\n"
                f"Account: {reader.user if reader else 'Anonymous'}\n\n"
                "Read pages from www.poe2wiki.net and save a local report. No wiki edits."
            )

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
                self.start_request(request)

            self.app.push_screen(
                Confirm("Compare online?", plain_text(message), f"Compare {self.topic_label}"),
                answer,
            )
            return
        self.start_request(request)

    def start_request(self, request: contract.BulkExport | contract.ReleasePreview) -> None:
        if self.busy or self.app.write_task or not self.is_active:
            return
        if not self.export:
            self.app.session.reports = self.output
            if not self.reviewed:
                self.app.session.wiki_options[self.topic] = (
                    self.discovery[0],
                    self.seed_dump,
                    self.create,
                )
        self.busy = self.actions.disabled = True
        self.status.remove_class("error")
        self.keys.update("Esc Stop  No wiki edits")
        self.app.write_task = asyncio.create_task(self.execute(request))

    async def execute(self, request: contract.BulkExport | contract.ReleasePreview) -> None:
        verb = "Saving" if self.export else "Comparing"
        message, failed = "Interrupted. Check the destination.", True
        stopped = False
        try:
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
                    message = (
                        "Reader login failed. Check your Bot Password or choose anonymous reads."
                    )
                    self.app.push_screen(ReaderSetup(error=message), self.reader_configured)
                    return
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
                message = f"Export stopped. Check for partial drafts in {request.directory}"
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
