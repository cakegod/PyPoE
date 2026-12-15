"""Compare an English wiki topic or save drafts directly from local data."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from PyPoE.cli import contract
from PyPoE.tui.app import _literal, plain_text
from PyPoE.tui.choices import Choices, LocalPath
from PyPoE.tui.chrome import (
    HeaderLine,
    NavigationLabel,
    destination_kind,
    navigation_label,
    topic_kind,
)
from PyPoE.tui.controls import Confirm, Matches
from PyPoE.tui.feedback import KeyBar, StatusLine
from PyPoE.tui.review import Pages, ReviewScreen, count_text
from PyPoE.tui.runner import stop_progress
from PyPoE.tui.session import Source
from PyPoE.tui.wiki_library import CopyChoice, History, WikiCopies, available_copy, copy_label
from PyPoE.wiki.poe2.publishing.release import TOPICS as RELEASE_TOPICS
from PyPoE.wiki.poe2.publishing.release.review import Decision, Review, SavedSelection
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


WORKFLOWS = [
    ("draft", "Save local drafts", "wiki export wikitext generate"),
    ("compare", "Compare pages", "wiki preview diff update outdated"),
    ("history", "Review history", "wiki saved reviews batches changes selection comparison"),
    ("copies", "Offline copies", "wiki download snapshot import audit"),
]


def module_label(name: str) -> str:
    return {
        "gemtags": "Gem tags",
        "minimap": "Minimap icons",
        "monster": "Monsters",
        "ot": "Object stats",
        "packs": "Monster packs",
    }.get(name, name.replace("-", " ").capitalize())


def task_screen(source: Source, key: str, *, preferences: bool = False) -> Screen:
    """Build the destination for a direct Home shortcut."""
    if key == "draft:module":
        return WikiUpdates("modules")
    kind, topic = key.split(":", 1)
    return WikiTask(
        source,
        "module" if kind == "module" else topic,
        export=kind != "compare",
        preferences=preferences,
        module=topic if kind == "module" else None,
    )


def topic_tasks(game: int, query: str = "", section: str = "") -> list[tuple[str, str, str]]:
    """The same direct searches work on Home and in Wiki."""
    rows = []
    for key, label in TOPICS.items():
        if section:
            if section == "compare" or contract.bulk_formats(key, game):
                rows.append((f"{section}:{key}", label[0].upper() + label[1:], key))
            continue
        if game == 2:
            rows.append(
                (f"compare:{key}", f"Compare {label}", f"{key} wiki preview diff update outdated")
            )
        if formats := contract.bulk_formats(key, game):
            rows.append(
                (
                    f"draft:{key}",
                    f"Save {label}",
                    f"{key} wiki draft export generate {' '.join(formats)}",
                )
            )
    # Avoid loading module exporters while typing unrelated resource names.
    if {"module", "lua", "draft", "save", "export"}.intersection(query.lower().split()):
        rows.extend(
            (
                f"module:{name}",
                f"Save Lua module · {module_label(name)}",
                f"{name} wiki export draft",
            )
            for name in contract.module_names(game)
        )
    return rows


class WikiUpdates(Choices):
    heading = "Wiki"
    prompt = "Find a workflow or topic"
    help_text = (
        "Save local drafts makes files from game data alone. Choose a topic, check the "
        "format and folder, then save.\n\n"
        "Compare pages checks game data against English PoE2Wiki pages and opens a review. "
        "Publishing always needs separate approval.\n\n"
        "Review history reopens comparisons. Offline copies store wiki pages for later comparisons.\n\n"
        "Type a shortcut like “draft passive” or “compare gems” here or on Home."
    )

    def __init__(self, section: str = "", *, initial: str | None = None) -> None:
        super().__init__()
        self.section = section
        self.initial = initial
        self.kind = {"preferences": "settings", "modules": "module"}.get(section, section or "wiki")
        self.heading = {
            "preferences": "Wiki preferences",
            "draft": "Save local drafts",
            "compare": "Compare pages",
            "modules": "Save Lua module",
        }.get(section, self.heading)

    def choice_label(self, key: str, label: str) -> NavigationLabel:
        hint = ""
        if self.size.width >= 46:
            hint = {
                "draft": "Wikitext or Lua",
                "compare": "Offline copy" if self.app.session.offline else "Live or offline",
                "history": "Resume a review",
                "copies": "Import saved pages"
                if self.app.session.offline
                else "Download or import",
            }.get(key, "")
        return navigation_label(
            destination_kind(key), label.ljust(19) if hint else label, hint, link=True
        )

    def on_resize(self) -> None:
        if not self.section and not self.search.value:
            self.refresh_choices()

    def refresh_choices(self) -> None:
        session = self.app.session
        source = session.source
        game = source.game
        self.header.context.update(f"PoE {game} · {source.build or 'No build'}")
        section = self.section or ("draft" if game == 1 else "")
        if section == "modules":
            rows = [
                (f"module:{name}", module_label(name), f"{name} save export lua module")
                for name in contract.module_names(game)
            ]
        elif (
            not self.section
            and self.search.value
            and (
                game == 1
                or not any(self.matches(label, aliases) for _, label, aliases in WORKFLOWS)
            )
        ):
            rows = topic_tasks(game, self.search.value)
        elif section:
            rows = topic_tasks(game, section="compare" if section == "preferences" else section)
        else:
            rows = WORKFLOWS

        context = ""
        if section == "compare":
            context = (
                "Offline copy"
                if session.wiki_copy
                else "Offline"
                if session.offline
                else "Live wiki"
            )
            if context == "Live wiki":
                context += " · " + (session.reader.user if session.reader else "Anonymous")
        elif section == "preferences":
            context = "Changes apply to this session."
        elif section == "draft":
            context = "No wiki access needed"
        self.info.display = bool(context)
        self.info.update(plain_text(context))
        self.render_choices(rows, "Choose a topic" if section and section != "modules" else "")

    def on_screen_resume(self) -> None:
        if self.section in {"compare", "preferences"} and self.app.session.source.game != 2:
            self.dismiss()
        elif hasattr(self, "actions"):
            self.refresh_choices()

    def open_task(self, key: str) -> None:
        group = key.partition(":")[0]
        if self.app.session.source.game == 1:
            self.actions.restore("draft:module" if group == "module" else key)
        else:
            self.actions.restore("draft" if group == "module" else group)
        self.choose(key)

    def choose(self, key: str) -> None:
        if key == "history":
            self.app.push_screen(History())
        elif key == "copies":
            self.app.push_screen(WikiCopies(), self.selected_copy)
        elif ":" not in key:
            self.app.push_screen(WikiUpdates(key))
        else:
            self.app.push_screen(
                task_screen(
                    self.app.session.source,
                    key,
                    preferences=self.section == "preferences",
                ),
                self.preferences_applied,
            )

    def preferences_applied(self, message: str | None) -> None:
        if message:
            self.status.show(message, "success")

    def selected_copy(self, choice: CopyChoice) -> None:
        if isinstance(choice, Path):
            self.status.show("Offline copy selected for comparisons.", "success")
        elif choice == "live":
            self.status.show("Live wiki selected. Comparisons require approval.", "info")


@dataclass(frozen=True)
class Recheck:
    """The exact rows shown for approval. Never fall back to a whole-topic read."""

    review: Review
    rows: tuple[Decision, ...]
    saved: SavedSelection | None

    def prepare(self) -> tuple[Path, str]:
        if self.saved is None:
            saved = self.review.save_selection(self.rows)
            return saved.path, saved.digest
        try:
            marked, digest = self.review.restore(self.saved.path)
            if marked == set(self.rows) and digest == self.saved.digest:
                return self.saved.path, digest
        except (OSError, ValueError):
            pass
        raise ValueError("Saved review changed. Go back and save your marks again.")


class WikiTask(Screen[str | None]):
    app: Shell
    AUTO_FOCUS = "#actions"
    BINDINGS = [
        ("escape", "back", "Back"),
        ("space", "toggle_new_pages", "Toggle"),
    ]
    DEFAULT_CSS = """
    WikiTask #status { height: auto; max-height: 3; }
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
        if export:
            self.help_text = (
                "Save drafts creates a new local folder and never overwrites existing files. "
                "No wiki connection or login is needed.\n\n"
                "Choose New folder to change the destination. A relative path starts in the "
                "folder where you opened PyPoE. Details shows the full paths. "
                "Where two formats are available, press Enter on Format to switch.\n\n"
                "Check files marked for review before using them on the wiki."
            )
        self.topic_label = module_label(module) if module else TOPICS[topic]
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
        self.snapshot = None if self.export else session.wiki_copy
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
        self.actions = Matches(id="actions", markup=False)
        yield self.actions
        self.info = Static(id="info", markup=False)
        yield self.info
        self.custom_folder: Path | None = None
        self.output = self.new_folder() if self.export else session.reports
        self.status = StatusLine(markup=False, id="status")
        yield self.status
        self.keys = KeyBar(id="keys")
        yield self.keys

    def new_folder(self) -> Path:
        base = (
            self.custom_folder
            or Path(f"{self.module or self.topic_label} {self.source.build or 'drafts'}").absolute()
        )
        folder = base
        index = 1
        while folder.exists() or folder.is_symlink():
            index += 1
            folder = base.with_name(f"{base.name} ({index})")
        return folder

    def on_mount(self) -> None:
        self.refresh_mode()
        if (
            self.direct
            and self.actions.highlighted_option
            and self.actions.highlighted_option.id == "run"
        ):
            self.action_start()

    def on_resize(self) -> None:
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
        if len(title) + len(context) + 4 + (8 if self.has_class("wide") else 0) > self.size.width:
            title = self.module or self.topic_label.capitalize()
        self.header.query_one(".view", Static).update(
            navigation_label(topic_kind(self.topic), title + " ")
        )

    def refresh_mode(self, focus: str = "run") -> None:
        self.update_header()
        rows: list[Option] = []
        self.enter_hints: dict[str, str] = {}
        verb = "Save drafts" if self.export else "Compare"

        def field(
            key: str, kind: str, name: str, value: str, action: str, *, link: bool = False
        ) -> Option:
            self.enter_hints[key] = action
            return Option(
                navigation_label(
                    kind, name.ljust(12 if self.export else 19), plain_text(value), link=link
                ),
                id=key,
            )

        if self.export:
            info = f"{self.language} · Offline"
            if len(self.formats) == 1:
                info += " · " + FORMATS[self.formats[0]]
            else:
                current, other = self.formats
                rows.append(
                    field("format", "switch", "Format", FORMATS[current], "Use " + FORMATS[other])
                )
            self.info.update(info)
            message = ""
        else:
            self.info.update(
                "Applies to this session" if self.preferences else "English · No wiki edits"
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
                message = ""
                if self.discovery[0] == "quick":
                    message = "Titles only. May miss renamed or duplicate articles."
            elif not self.live and self.snapshot and self.has_copy():
                message = f"{copy_label(self.snapshot)} · Partial copies may show missing pages."
        if self.export or self.preferences:
            cwd = Path.cwd()
            path = (
                "./" + str(self.output.relative_to(cwd))
                if self.output.is_relative_to(cwd)
                else str(self.output)
            )
            rows.append(
                field(
                    "folder",
                    "edit",
                    "New folder" if self.export else "Report location",
                    path if len(path) <= 36 else "…/" + path[-32:].lstrip("/"),
                    "Edit path",
                )
            )
        rows.append(field("details", "info", "Details", "Full paths", "Show details", link=True))
        action = "run"
        if self.preferences:
            verb = "Apply for session"
        elif not self.has_data():
            action = "data"
            verb = "Game data"
            message = f"Choose {self.required_build or 'a build'} in Game data."
        elif not self.export and not self.live and not self.has_copy():
            action = "copies"
            verb = "Offline copies"
            message = (
                "Saved copy unavailable. Choose Offline copies."
                if self.snapshot
                else "Select saved pages in Offline copies."
            )
        link = action != "run"
        self.enter_hints[action] = verb
        icon = action if link else "save" if self.preferences or self.export else "run"
        rows.append(Option(navigation_label(icon, verb, link=link), id=action))
        self.status.display = bool(message)
        self.status.show(message, "warning" if link else "info")
        self.actions.set_options(rows)
        self.actions.restore(action if focus == "run" else focus)
        self.actions.focus()
        self.update_keys()

    def has_copy(self) -> bool:
        return available_copy(self.snapshot, root=self.app.session.wiki_cache.parent)

    def has_data(self) -> bool:
        if self.source.game == 2 and not self.source.build:
            return False
        if self.required_build and self.required_build != self.source.build:
            return False
        try:
            self.source.directory()
        except (ValueError, RuntimeError, OSError):
            return False
        return True

    def data_selected(self, _: None) -> None:
        self.app.managed(None)
        source = self.app.session.source
        if source.game != self.source.game:
            self.dismiss()
            return
        self.source = source
        if self.export and not self.custom_folder:
            self.output = self.new_folder()
        self.refresh_mode()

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

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if self.busy or not self.is_active or event.option is not self.actions.highlighted_option:
            return
        key = event.option.id
        if key == "run":
            self.action_start()
        elif key == "data":
            from PyPoE.tui.manage import Manage

            self.app.push_screen(Manage(), self.data_selected)
        elif key == "copies":
            self.app.push_screen(WikiCopies(for_comparison=True), self.set_copy)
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
                    new_folder=self.export,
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

    def set_copy(self, choice: CopyChoice) -> None:
        if choice == "live" and not self.app.session.offline:
            self.snapshot = None
            self.live = True
        elif isinstance(choice, Path):
            self.snapshot = choice
            self.live = False
        elif choice is not None:
            return
        self.refresh_mode()

    def set_folder(self, path: Path | None) -> None:
        if path:
            self.output = path
            self.custom_folder = path
            self.refresh_mode()

    def action_back(self) -> None:
        if not self.busy:
            self.dismiss()
        elif self.app.write_task:
            self.keys.update("Stopping…")
            stop_progress(self.app.write_task)

    def request(
        self, reviewed: tuple[Path, str] | None = None
    ) -> contract.BulkExport | contract.ReleasePreview:
        source = self.source
        if not source.root or (source.game == 2 and not source.build):
            self.actions.restore("data")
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
                self.actions.restore("folder")
                raise ValueError("That folder already exists. Choose a new name.")
            return export
        if self.output.exists() and not self.output.is_dir():
            self.actions.restore("folder")
            raise ValueError("Choose a folder for reports, not a file.")
        if self.live and self.app.session.offline:
            raise ValueError("Live reads are unavailable offline. Choose an offline copy.")
        if not self.live and not self.has_copy():
            self.refresh_mode("copies")
            raise ValueError("Saved copy unavailable. Choose Offline copies.")
        if self.reviewed and (not reviewed or not reviewed[0].is_file()):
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
            cache_file=self.app.session.wiki_cache
            if self.live and self.topic in {"item", "gem"}
            else None,
            seed_dump=self.seed_dump if self.live and self.discovery[0] != "quick" else None,
            discovery=self.discovery[0] if self.live and self.topic in {"item", "gem"} else None,
            create=self.create,
            reviewed=reviewed[0] if reviewed else None,
            reviewed_sha256=reviewed[1] if reviewed else None,
        )

    def action_start(self) -> None:
        if self.busy or self.app.write_task:
            return
        if self.preferences:
            if self.output.exists() and not self.output.is_dir():
                self.status.display = True
                self.status.show("Choose a folder for reports, not a file.", "error")
                return
            self.app.session.reports = self.output
            self.app.session.wiki_options[self.topic] = (
                self.discovery[0],
                self.seed_dump,
                self.create,
            )
            self.dismiss(f"Preferences applied for {self.topic_label} this session.")
            return
        if not self.export and not self.live and not self.has_copy():
            self.refresh_mode("copies")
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
        self.status.display = True
        self.keys.update("Esc Stop  No wiki edits")
        self.app.write_task = asyncio.create_task(self.execute())

    async def execute(self) -> None:
        verb = "Saving" if self.export else "Comparing"
        message, failed = "Interrupted. Check the destination.", True
        stopped = False
        request = None
        try:
            reviewed = None
            if self.reviewed:
                with self.status.activity("Checking selected articles"):
                    reviewed = await asyncio.to_thread(self.reviewed.prepare)
            request = self.request(reviewed)
            with self.status.activity(f"{verb} {self.topic_label}", str(request.directory)):
                result = await self.app.run_wiki_task(request.argv)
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
                marked = None
                if self.reviewed and not failed:
                    approved = {(row.topic, row.title) for row in self.reviewed.rows}
                    if any((row.topic, row.title) not in approved for row in review.changes):
                        raise ValueError(
                            "Recheck returned unexpected articles. Open the comparison again."
                        )
                    marked = set(review.changes)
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
            stopped = True
        except (OSError, RuntimeError, ValueError) as exc:
            message, failed = str(exc) or "The command timed out.", True
        finally:
            self.actions.disabled = False
            self.busy = False
            self.app.write_task = None
            selected = self.actions.highlighted_option
            focus = selected.id if selected and selected.id else "run"
            if isinstance(request, contract.BulkExport) and self.output.is_dir():
                self.output = self.new_folder()
                focus = "folder"
            self.refresh_mode(focus)
            self.status.display = True
            self.status.show(
                plain_text(message), "warning" if stopped else "error" if failed else "success"
            )
