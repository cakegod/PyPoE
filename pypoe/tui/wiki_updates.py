"""Compare an English wiki topic or save drafts directly from local data."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING, ClassVar, TypedDict, TypeGuard, cast, final, override

from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option

from pypoe.export.catalog import ARTWORK_TOPICS, RESOURCES, SCOPES, SERIES_TOPICS, comparisons
from pypoe.support.options import validate_options
from pypoe.tui.appearance import AppearanceScreen
from pypoe.tui.apptypes import TuiApp, app_node, app_of
from pypoe.tui.calls import require_scheduled
from pypoe.tui.choices import ActionMenu, Choices, LocalPath, ranked_choices
from pypoe.tui.chrome import (
    HeaderLine,
    NavigationLabel,
    destination_kind,
    navigation_label,
    topic_kind,
)
from pypoe.tui.controls import Confirm, Matches, command_option
from pypoe.tui.feedback import GLOBAL_KEYS, KeyBar, RowActions, StatusLine
from pypoe.tui.preview import literal
from pypoe.tui.readout import Readout, plain_text
from pypoe.tui.review import ReviewScreen, count_text, review_noun
from pypoe.tui.runner import stop_progress
from pypoe.tui.wiki_library import History, WikiCopies, available_copy, copy_label
from pypoe.wiki import contract

if TYPE_CHECKING:
    from collections.abc import Callable

    from textual.app import ComposeResult
    from textual.binding import BindingType
    from textual.screen import Screen

    from pypoe.tui.apptypes import CallbackFlag
    from pypoe.tui.session import ReaderLogin, Session, Source
    from pypoe.wiki.release.review import Decision, Review, SavedSelection

TOPICS = {key: entry.label for key, entry in (RESOURCES | SCOPES).items()}
FORMATS = {"wikitext": "Wikitext", "lua": "Lua"}


_POE2 = 2


_MIN_HINT_WIDTH = 46
_MAX_PATH_WIDTH = 36


def _is_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...]]:
    return isinstance(value, (list, tuple))


def workflows(*, offline: bool) -> list[tuple[str, str, str]]:
    return [
        ("compare", "Compare pages", "wiki preview diff update outdated"),
        ("history", "Review history", "wiki saved reviews batches changes selection comparison"),
        ("copies", "Offline copies", "wiki download snapshot import audit"),
        (
            "artwork",
            "Open saved artwork" if offline else "Check artwork",
            "wiki assets images icons png preview check"
            if offline
            else "wiki assets upload images icons png preview open saved",
        ),
    ]


def module_label(name: str) -> str:
    return {
        "gemtags": "Gem tags",
        "minimap": "Minimap icons",
        "monster": "Monsters",
        "ot": "Object stats",
        "packs": "Monster packs",
    }.get(name, name.replace("-", " ").capitalize())


def task_verb(key: str) -> str:
    if key == "draft:module":
        return "Pick module"
    if key.startswith(("compare:", "draft:", "module:")):
        return "Configure"
    return "Open"


def task_screen(source: Source, key: str) -> Screen[object] | Screen[str | None]:
    """Resolve the same task from the topic menu or a search result.

    Returns:
        The computed value.
    """
    if key == "draft:module":
        return WikiUpdates("modules")
    kind, topic = key.split(":", 1)
    return WikiTask(
        source,
        "module" if kind == "module" else topic,
        export=kind != "compare",
        module=topic if kind == "module" else None,
    )


def topic_tasks(game: int, query: str = "", section: str = "") -> list[tuple[str, str, str]]:
    """The same direct searches work on Home and in Wiki.

    Returns:
        The computed value.
    """
    rows: list[tuple[str, str, str]] = []
    comparable = [key for key in comparisons(game) if key not in {"unique", "todo", "artwork"}]
    for key in comparable if section == "compare" else TOPICS:
        label = TOPICS[key]
        title = label[0].upper() + label[1:]
        if section != "draft" and key in comparable:
            rows.append(
                (
                    f"compare:{key}",
                    title if bool(section) else f"Compare {label}",
                    f"{key} wiki compare preview diff update outdated",
                )
            )
        if bool(section != "compare" and (formats := contract.bulk_formats(key, game))):
            rows.append(
                (
                    f"draft:{key}",
                    title if bool(section) else f"Save {label}",
                    f"{key} wiki draft save export generate {' '.join(formats)}",
                )
            )
    if bool(
        section != "compare"
        and {"module", "lua", "draft", "save", "export"}.intersection(query.lower().split())
    ):
        rows.extend(
            (
                f"module:{name}",
                f"Save Lua module · {module_label(name)}",
                f"{name} wiki export draft",
            )
            for name in contract.module_names(game)
        )
    return rows


def wiki_destinations(session: Session, query: str) -> list[tuple[str, str, str]]:
    """The full set of searchable wiki workflows and topics in this session.

    Returns:
        The computed value.
    """
    return [*workflows(offline=session.offline), *topic_tasks(session.source.game, query)]


def _open_wiki_copies(app: TuiApp, menu: WikiUpdates | None) -> None:
    def selected(choice: object) -> None:
        if not isinstance(choice, (Path, str)):
            return
        message = (
            f"{app.session.source.site.live} selected."
            if choice == "live"
            else "Offline copy selected."
        )
        if bool(menu):
            menu.status.show(message, "success")
        else:
            app.update_home(message)

    require_scheduled(app.push_screen(WikiCopies(), selected), "screen change")


def _open_wiki_task(app: TuiApp, key: str, menu: WikiUpdates | None) -> None:
    source = app.session.source
    task = task_screen(source, key)
    if bool(menu):
        require_scheduled(app.push_screen(task), "screen change")
        return
    group = key.partition(":")[0]
    section = "draft" if group != "compare" else "compare"
    initial = "draft:module" if group == "module" else key

    def opened(_: object) -> None:
        require_scheduled(app.push_screen(WikiUpdates(section, initial=initial)), "screen change")

    require_scheduled(app.push_screen(task, opened), "screen change")


def open_wiki(app: TuiApp, key: str, menu: WikiUpdates | None = None) -> None:
    """Open one wiki destination. A direct task returns to its parent on Back."""
    if key == "wiki":
        require_scheduled(app.push_screen(WikiUpdates()), "screen change")
    elif key == "artwork":
        from pypoe.tui.artwork import Artwork

        require_scheduled(app.push_screen(Artwork()), "screen change")
    elif key == "history":
        require_scheduled(app.push_screen(History()), "screen change")
    elif key == "copies":
        _open_wiki_copies(app, menu)
    elif key in {"compare", "export"}:
        require_scheduled(
            app.push_screen(WikiUpdates("draft" if key == "export" else key)), "screen change"
        )
    elif key.startswith(("compare:", "draft:", "module:")):
        _open_wiki_task(app, key, menu)


@final
class WikiUpdates(Choices):
    heading = "Wiki"
    prompt = "Find a workflow or topic"

    help_text = (
        "Open Export on Home to save local drafts from a topic.\n\n"
        "Compare pages checks game data against the selected English wiki and opens a review. "
        "Publishing always needs separate approval.\n\n"
        "Review history reopens comparisons. Offline copies store wiki pages for later comparisons.\n\n"
        "Artwork opens saved PNG previews. Online you can also check wiki files and review missing uploads.\n\n"
        "Type a shortcut like “draft passive” or “compare gems” here or on Home."
    )

    def __init__(self, section: str = "", *, initial: str | None = None) -> None:
        super().__init__()
        self.section = section
        self.initial = initial
        self.kind = {"modules": "module"}.get(section, section or "wiki")
        self.heading = {
            "draft": "Export",
            "compare": "Compare pages",
            "modules": "Save Lua module",
        }.get(section, self.heading)

    @override
    def on_mount(self) -> None:
        if self.section == "compare" and app_of(self).restoring_reader:
            self.watch(app_node(self), "restoring_reader", self.refresh_choices, init=False)

    @override
    def enter_verb(self, key: str) -> str:
        return task_verb(key)

    @override
    def choice_label(self, key: str, label: str) -> NavigationLabel:
        hint = ""
        if self.size.width >= _MIN_HINT_WIDTH:
            hint = {
                "compare": "Offline copy" if app_of(self).session.offline else "Live or offline",
                "history": "Resume a review",
                "artwork": "Local preview" if app_of(self).session.offline else "Preview PNGs",
                "copies": "Import saved pages"
                if app_of(self).session.offline
                else "Download or import",
            }.get(key, "")
        return navigation_label(
            destination_kind(key), label.ljust(19) if bool(hint) else label, hint
        )

    def on_resize(self) -> None:
        if not bool(self.section) and not bool(self.search.value):
            self.refresh_choices()

    @override
    def refresh_choices(self) -> None:
        session = app_of(self).session
        source = session.source
        game = source.game
        self.header.context.update(source.build_label)
        section = self.section
        menu = workflows(offline=session.offline)
        if section == "modules":
            rows = [
                (f"module:{name}", module_label(name), f"{name} save export lua module")
                for name in contract.module_names(game)
            ]
        elif bool(not bool(self.section) and self.search.value.strip()):
            rows = ranked_choices(
                [
                    ("export", "Export", "draft save generate"),
                    *wiki_destinations(session, self.search.value),
                ],
                self.search.value,
            )
        elif bool(section):
            rows = topic_tasks(game, self.search.value, section)
        else:
            rows = menu

        context = ""
        if section == "compare":
            context = (
                "Offline copy"
                if bool(session.wiki_copy)
                else "Offline"
                if session.offline
                else source.site.live
            )
            if not bool(session.wiki_copy) and not session.offline:
                context += " · " + (
                    session.reader.user
                    if bool(session.reader)
                    else "Signing in…"
                    if app_of(self).restoring_reader
                    else "Anonymous"
                )
            context = f"Source: {context}"
        elif section == "draft":
            context = "No wiki access needed"
        self.info.display = bool(context)
        self.info.update(plain_text(context))
        self.render_choices(
            rows, "Choose a topic" if (bool(section) and section != "modules") else ""
        )

    @override
    def resumed(self, *, appearance_changed: bool) -> None:
        self.refresh_choices()

    @override
    def choose(self, key: str) -> None:
        open_wiki(app_of(self), key, self)


@final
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
        if self.saved.matches(self.review, self.rows):
            return self.saved.path, self.saved.digest
        raise ValueError("Saved review changed. Go back and save your marks again.")


def _owner(widget: object) -> WikiTask:
    if not isinstance(widget, WikiTask):
        raise TypeError("Expected a WikiTask host.")
    return widget


class _WikiTaskModeMixin:
    """Cohesive screen behavior extracted from WikiTask."""

    def new_folder(self) -> Path:
        owner = _owner(self)
        version = "snapshot" if owner.bundled else owner.source.build or "drafts"
        base = (
            owner.custom_folder or Path(f"{owner.module or owner.topic_label} {version}").absolute()
        )
        folder = base
        index = 1
        while folder.exists() or folder.is_symlink():
            index += 1
            folder = base.with_name(f"{base.name} ({index})")
        return folder

    def on_resize(self) -> None:
        owner = _owner(self)
        owner.update_header()

    def scope_label(self) -> str:
        owner = _owner(self)
        if bool(owner.reviewed):
            noun = review_noun([owner.reviewed.rows[0].topic])
            return count_text(len(owner.reviewed.rows), f"selected {noun}")
        if owner.topic in SERIES_TOPICS:
            return f"Map series · {owner.series_id or 'Latest'}"
        return module_label(owner.module) if bool(owner.module) else "Whole topic"

    def action_source_details(self) -> None:
        owner = _owner(self)
        if owner.busy:
            return
        source = "Included PoE2DB snapshot" if owner.bundled else owner.source.label
        lines = [source, f"Task language: {owner.language}"]
        if not owner.export:
            lines.append(
                owner.source.site.live
                if owner.live
                else str(owner.snapshot or "Choose an offline copy")
            )
        if not owner.export or owner.topic in SERIES_TOPICS:
            lines.append(owner.scope_label())
        lines.extend(["New folder" if owner.export else "Reports folder", str(owner.output)])
        require_scheduled(
            app_of(owner).push_screen(Readout("Task details", "\n".join(lines), kind="info")),
            "screen change",
        )

    def update_header(self) -> None:
        owner = _owner(self)
        context = "Included snapshot" if owner.bundled else owner.source.build_label
        owner.header.context.update(context)
        # Preserve the title gutter and source; the options heading already
        # names the operation when a long title won't fit next to the build.
        title = owner.title_text
        if len(title) + len(context) + 4 + (8 if owner.has_class("wide") else 0) > owner.size.width:
            title = owner.module or owner.topic_label.capitalize()
        owner.header.query_one(".view", Static).update(
            navigation_label(topic_kind(owner.topic), title + " ")
        )

    def matching_note(self) -> str:
        owner = _owner(self)
        note = "Exhaustive checks every item article, including unrelated items."
        if owner.topic in SCOPES:
            note = SCOPES[owner.topic].note
        elif owner.topic == "data":
            note = "Checks the catalog and matches data modules by content hash."
        elif owner.topic not in {"item", "gem"}:
            note = "Matches wiki pages by title."
        elif not owner.live:
            note = "Checks item articles in the saved copy."
        elif bool(owner.reviewed):
            note = "Rechecks use the full item index to detect renamed or duplicate articles."
        elif owner.matching_mode == "smart":
            note = "Smart skips unrelated item articles using the wiki index."
        return note

    def has_copy(self) -> bool:
        owner = _owner(self)
        return available_copy(owner.snapshot, root=app_of(owner).session.copies_root)

    def has_data(self) -> bool:
        owner = _owner(self)
        if owner.bundled:
            return True
        if not bool(owner.source.build) and (not owner.export or owner.source.game == _POE2):
            return False
        if bool(owner.required_build) and owner.required_build != owner.source.build:
            return False
        try:
            folder = owner.source.directory()
        except ValueError, RuntimeError, OSError:
            return False
        return folder.is_dir()

    def data_selected(self, _unused: None) -> None:
        owner = _owner(self)
        app_of(owner).managed(None)
        source = app_of(owner).session.source
        if source.game != owner.source.game:
            require_scheduled(owner.dismiss(), "screen dismissal")
            return
        if source != owner.source:
            owner.series_id = None
        owner.source = source
        if owner.export and not bool(owner.custom_folder):
            owner.output = owner.new_folder()
        owner.refresh_mode()

    def update_keys(self) -> None:
        owner = _owner(self)
        option = owner.actions.highlighted_option
        hint = (
            owner.enter_hints.get(option.id)
            if (bool(option) and bool(option.id) and not owner.busy)
            else None
        )
        owner.row_actions.update(f"Enter {hint}" if bool(hint) else "")

    def on_option_list_option_highlighted(self) -> None:
        owner = _owner(self)
        owner.update_keys()

    def set_series(self, key: object) -> None:
        owner = _owner(self)
        if bool(isinstance(key, str) and key):
            owner.series_id = None if key == "latest" else key
            owner.refresh_mode("series")
        elif owner.is_active:
            owner.actions = owner.actions.focus()

    def set_module(self, name: object) -> None:
        owner = _owner(self)
        if bool(isinstance(name, str) and name):
            owner.module = None if name == "all" else name
            owner.refresh_mode("module")

    def set_dump(self, path: Path | None) -> None:
        owner = _owner(self)
        if bool(path):
            owner.seed_dump = path
            owner.refresh_mode("seed")

    def set_copy(self, choice: object) -> None:
        owner = _owner(self)
        if bool(owner.reviewed) or not isinstance(choice, (Path, str)):
            return
        if choice == "live" and not app_of(owner).session.offline:
            owner.snapshot = None
            owner.live = True
        elif isinstance(choice, Path):
            owner.snapshot = choice
            owner.live = False
        else:
            return
        owner.refresh_mode()

    def set_folder(self, path: Path | None) -> None:
        owner = _owner(self)
        if bool(path):
            owner.output = path
            owner.custom_folder = path
            owner.refresh_mode()

    def action_back(self) -> None:
        owner = _owner(self)
        if owner.busy:
            task = app_of(owner).write_task
            if bool(task):
                owner.keys.update("Stopping…")
                stop_progress(task)
            elif owner.series_worker is not None:
                owner.keys.update("Cancelling…")
                owner.series_worker.cancel()
            return
        require_scheduled(owner.dismiss(), "screen dismissal")


class _WikiTaskOptions(TypedDict, total=False):
    direct: bool
    module: str | None
    selection: Recheck | None
    create: bool
    build: str | None


@final
class WikiTask(_WikiTaskModeMixin, AppearanceScreen[str | None]):
    AUTO_FOCUS = "#actions"
    snapshot: Path | None
    live: bool
    title_text: str
    info: Static
    actions: Matches
    custom_folder: Path | None
    output: Path
    row_actions: RowActions
    keys: KeyBar
    enter_hints: dict[str, str]
    BINDINGS: ClassVar[list[BindingType]] = [
        ("escape", "back", "Back"),
    ]
    DEFAULT_CSS = """
    WikiTask #status { height: auto; max-height: 3; }
    WikiTask #info { max-height: 3; }
    """
    help_text = (
        "Source chooses live pages or an offline copy for this comparison. Wiki → Offline copies sets the session default. "
        "Live requests require approval and use the account in Settings → Wiki account. "
        "Public edits always require a separate confirmation.\n\n"
        "PoE 2 live gem and base item comparisons offer Article matching. They share the Item "
        "template and may have renamed or duplicate articles. Smart uses the wiki index to skip "
        "unrelated items and falls back to Exhaustive if the index is unavailable. Exhaustive "
        "checks every item article. PoE 1 and rechecks use the full item index. Other articles and "
        "Lua modules use page titles. Game tables use a catalog and content hashes.\n\n"
        "Live comparisons check current revisions. Include new pages proposes creations. "
        "Drafts write new local files only."
    )

    def __init__(self, source: Source, topic: str, *, export: bool, **options: object) -> None:
        validate_options("WikiTask", options, _WikiTaskOptions)
        values = dict(options)
        super().__init__()
        self.source = source
        self.topic = topic
        self.export = export
        self.direct = cast("bool", values.get("direct", False))
        self.module = cast("str | None", values.get("module"))
        self.series_id: str | None = None
        self.alternate = False
        if export:
            self.help_text = (
                "Save drafts creates a new local folder and never overwrites existing files. "
                "No wiki connection or login is needed.\n\n"
                "Choose New folder to change the destination. A relative path starts in the "
                "folder where you opened PyPoE. Details shows the full paths. "
                "Where two formats are available, press Enter on Format to switch.\n\n"
                "Check files marked for review before using them on the wiki."
            )
        self.topic_label = module_label(self.module) if bool(self.module) else TOPICS[topic]
        self.bundled = export and topic == "unique"
        self.formats: tuple[str, ...] = contract.bulk_formats(topic, source.game) if export else ()
        self.use_profile = (
            export
            and topic not in {"data", "unique"}
            and (source.game == 1 or not RESOURCES[topic].language)
        )
        self.discovery = ("smart", "exhaustive")
        self.seed_dump: Path | None = None
        self.create = cast("bool", values.get("create", True))
        self.check_artwork = (
            not export and comparisons(source.game).get(topic) in ARTWORK_TOPICS[source.game]
        )
        self.reviewed = cast("Recheck | None", values.get("selection"))
        self.required_build = cast("str | None", values.get("build"))
        self.busy = False
        self.series_worker = None
        self.actions = Matches(markup=False)
        self.custom_folder = None
        self.enter_hints = {}
        self.info = Static(markup=False)
        self.keys = KeyBar("")
        self.live = False
        self.output = Path()
        self.row_actions = RowActions()
        self.snapshot = None
        self.title_text = ""

    @override
    def compose(self) -> ComposeResult:
        session = app_of(self).session
        self.snapshot = None if bool(self.export or self.reviewed) else session.wiki_copy
        self.live = (
            not self.export
            and not session.offline
            and (not bool(self.snapshot) or bool(self.reviewed))
        )
        self.title_text = ("Save " if self.export else "Compare ") + self.topic_label
        self.header = HeaderLine(self.title_text, topic_kind(self.topic))
        yield self.header
        self.info = Static(id="info", markup=False)
        yield self.info
        self.actions = Matches(id="actions", classes="inline-actions", markup=False)
        yield self.actions
        self.custom_folder = None
        self.output = self.new_folder() if self.export else session.reports
        self.status = StatusLine(markup=False, id="status")
        yield self.status
        self.row_actions = RowActions(id="row-actions")
        yield self.row_actions
        self.keys = KeyBar(id="keys")
        yield self.keys

    @override
    def on_mount(self) -> None:
        self.refresh_mode()
        if (
            self.direct
            and bool(self.actions.highlighted_option)
            and self.actions.highlighted_option.id == "run"
        ):
            self.action_start()

    @override
    def resumed(self, *, appearance_changed: bool) -> None:
        source = app_of(self).session.source
        if self.busy or source.game != self.source.game:
            return
        if appearance_changed or self.source.language != source.language:
            self.source = source
            current = self.actions.highlighted_option
            self.refresh_mode(current.id if bool(bool(current) and current.id) else "run")

    @property
    def language(self) -> str:
        if not self.export or self.topic in {"data", "unique"}:
            return "English"
        return self.source.language

    @property
    def live_items(self) -> bool:
        return self.live and self.topic in {"gem", "item"}

    @property
    def matching_mode(self) -> str | None:
        return (
            self.discovery[0]
            if self.live_items and self.source.game == _POE2 and not bool(self.reviewed)
            else None
        )

    def _mode_export(self, field: Callable[[str, str, str, str, str], None]) -> str:
        info = f"{self.language} · No wiki access"
        if len(self.formats) == 1:
            info += " · " + FORMATS[self.formats[0]]
        else:
            current, other = self.formats
            field("format", "switch", "Format", FORMATS[current], "Use " + FORMATS[other])
        if self.topic == "passive" and self.source.game == 1:
            tree = "Alternate" if self.alternate else "Regular"
            field("tree", "switch", "Tree", tree, "Switch tree")
        return info

    def _mode_live(self, field: Callable[[str, str, str, str, str], None]) -> tuple[str, bool]:
        info = "English · No wiki edits"
        missing_copy = False
        if self.live:
            source = f"{self.source.site.live} · Requires approval"
        elif bool(self.snapshot) and self.has_copy():
            source = f"Offline copy · {copy_label(self.snapshot)}"
            info += "\nPartial copies may show missing pages."
        else:
            source = "Choose an offline copy"
            missing_copy = True
        if bool(self.reviewed):
            info = f"{source} · {info}"
        else:
            field(
                "copies",
                "live" if self.live else "copies",
                "Source",
                source,
                "Choose source" if missing_copy else "Change source",
            )
        if not missing_copy:
            info += "\n" + self.matching_note()
        if bool(self.matching_mode):
            field(
                "discovery",
                "switch",
                "Article matching",
                self.matching_mode.capitalize(),
                "Change matching",
            )
        if self.live_items and self.source.game == _POE2:
            field(
                "seed",
                "edit",
                "Wiki XML dump",
                self.seed_dump.name if bool(self.seed_dump) else "Optional",
                "Clear dump" if bool(self.seed_dump) else "Choose dump",
            )
        if self.topic == "module" and not bool(self.reviewed):
            field(
                "module",
                "module",
                "Lua group",
                module_label(self.module) if bool(self.module) else "All groups",
                "Choose group",
            )
        field(
            "create",
            "on" if self.create else "off",
            "Include new pages",
            "On" if self.create else "Off",
            "Toggle",
        )
        return info, missing_copy

    def refresh_mode(self, focus: str = "run") -> None:
        self.update_header()
        rows: list[Option | None] = []
        self.enter_hints = {}
        width = 12 if self.export else 19
        verb = "Save drafts" if self.export else "Compare"

        def field(key: str, kind: str, name: str, value: str, action: str) -> None:
            self.enter_hints[key] = action
            label = navigation_label(kind, name.ljust(width), plain_text(value))
            rows.append(Option(label, id=key))

        ready = self.has_data()
        missing_copy = False
        if self.export:
            info = self._mode_export(field)
        else:
            info, missing_copy = self._mode_live(field)
        if self.topic in SERIES_TOPICS and not bool(self.reviewed) and ready:
            field("series", "area", "Map series", self.series_id or "Latest", "Choose series")
        self.info.update(plain_text(info))
        cwd = Path.cwd()
        path = (
            "./" + str(self.output.relative_to(cwd))
            if self.output.is_relative_to(cwd)
            else str(self.output)
        )
        field(
            "folder",
            "edit",
            "New folder" if self.export else "Reports folder",
            path if len(path) <= _MAX_PATH_WIDTH else "…/" + path[-32:].lstrip("/"),
            "Edit path",
        )
        field("details", "info", "Details", "Full paths", "Show details")
        message = ""
        action = "run"
        if not ready:
            action = "data"
            verb = "Game data"
            message = (
                f"Build {self.required_build} required."
                if bool(self.required_build)
                else "A local build is required."
            )
        elif missing_copy:
            action = "copies"
            if bool(self.snapshot):
                message = "Saved copy unavailable. Choose a different source."
        link = action != "run"
        if action != "copies":
            self.enter_hints[action] = verb
            icon = action if link else "save" if self.export else "run"
            rows.extend((None, command_option(action, verb, icon)))
        self.status.display = bool(message)
        self.status.show(message, "warning" if link else "info")
        self.actions = self.actions.set_options(rows)
        self.actions.restore(action if focus == "run" else focus)
        self.actions = self.actions.focus()
        self.keys.update(f"↑↓ Move  Esc Back  {GLOBAL_KEYS}")
        self.update_keys()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if self.busy or not self.actions.accepts(event):
            return
        self._handle_option(event.option.id or "")

    def _handle_picker_option(self, key: str) -> None:
        if key == "data":
            from pypoe.tui.manage import Manage

            require_scheduled(
                app_of(self).push_screen(Manage(), self.data_selected), "screen change"
            )
        elif key == "copies":
            current = "live" if self.live else self.snapshot
            require_scheduled(
                app_of(self).push_screen(
                    WikiCopies(for_comparison=True, current=current), self.set_copy
                ),
                "screen change",
            )
        elif key == "folder":
            require_scheduled(
                app_of(self).push_screen(
                    LocalPath(
                        "New folder" if self.export else "Reports folder",
                        "Choose an unused folder."
                        if self.export
                        else "Each comparison gets its own folder.",
                        str(self.output),
                        new_folder=self.export,
                    ),
                    self.set_folder,
                ),
                "screen change",
            )
        elif key == "series":
            if not self.busy and not bool(app_of(self).write_task):
                self.series_worker = self.run_worker(self.choose_series(), exclusive=True)
        elif key == "module":
            groups = [("all", "All groups", "")]
            groups.extend(
                (name, module_label(name), name) for name in contract.module_names(self.source.game)
            )
            require_scheduled(
                app_of(self).push_screen(
                    ActionMenu("Lua group", groups, kind="module", initial=self.module or "all"),
                    self.set_module,
                ),
                "screen change",
            )

    def _handle_toggle_option(self, key: str) -> None:
        if key == "tree":
            self.alternate = not self.alternate
            self.refresh_mode("tree")
        elif key == "format":
            self.formats = self.formats[1:] + self.formats[:1]
            self.refresh_mode("format")
        elif key == "discovery":
            self.discovery = self.discovery[1:] + self.discovery[:1]
            self.refresh_mode("discovery")
        elif key == "seed":
            if bool(self.seed_dump):
                self.seed_dump = None
                self.refresh_mode("seed")
            else:
                require_scheduled(
                    app_of(self).push_screen(
                        LocalPath(
                            "Wiki XML dump",
                            "Trusted PoE2Wiki XML, .xml.gz or .xml.bz2. Live revisions are checked.",
                        ),
                        self.set_dump,
                    ),
                    "screen change",
                )
        elif key == "create":
            self.create = not self.create
            self.refresh_mode("create")

    def _handle_option(self, key: str) -> None:
        if key == "run":
            self.action_start()
        elif key == "details":
            self.action_source_details()
        elif key in {"data", "copies", "folder", "series", "module"}:
            self._handle_picker_option(key)
        elif key in {"tree", "format", "discovery", "seed", "create"}:
            self._handle_toggle_option(key)

    async def _series_rows(self) -> list[tuple[str, str, str]]:
        from pypoe.wiki.poe1.maps import MapsParser

        with self.status.activity("Reading map series"):
            options = await asyncio.to_thread(
                MapsParser.series_options,
                str(self.source.directory()),
                atlas=self.topic == "atlas",
            )
        rows = [("latest", "Latest series", "")]
        rows.extend((key, f"{name} · {key}", "") for key, name in reversed(options))
        return rows

    def _open_series_menu(self, rows: list[tuple[str, str, str]]) -> bool:
        self.status.display = False
        require_scheduled(
            app_of(self).push_screen(
                ActionMenu("Map series", rows, kind="area", initial=self.series_id or "latest"),
                self.set_series,
            ),
            "screen change",
        )
        return True

    async def choose_series(self) -> None:
        """Names can repeat, so keep the game ID visible and send only that ID.

        Raises:
            CancelledError: Raised for invalid or unsupported input.
        """
        if bool(self.busy or app_of(self).write_task):
            return
        self.busy = self.actions.disabled = True
        self.row_actions.update("")
        self.keys.update("Esc Cancel")
        self.status.display = True
        opened = False
        try:
            rows = await self._series_rows()
            if self.is_active:
                opened = self._open_series_menu(rows)
        except asyncio.CancelledError:
            if self.is_active:
                self.status.show("Map series lookup cancelled.", "warning")
            raise
        except (ValueError, RuntimeError, OSError) as exc:
            if self.is_active:
                self.status.show(plain_text(f"Unable to read map series. {exc}"), "error")
        finally:
            self.busy = False
            self.actions.disabled = False
            self.series_worker = None
            if self.is_active and not opened:
                self.keys.update(f"↑↓ Move  Esc Back  {GLOBAL_KEYS}")
                self.update_keys()
                self.actions = self.actions.focus()

    def request(
        self, reviewed: tuple[Path, str] | None = None
    ) -> contract.BulkExport | contract.ReleasePreview:
        source = self.source
        if not self.has_data():
            self.actions.restore("data")
            if bool(self.required_build) and self.required_build != source.build:
                raise ValueError(f"This review needs game version {self.required_build}.")
            raise ValueError("Choose a game folder and version in Game data.")
        if self.export:
            export = contract.bulk_export(
                self.topic,
                game=source.game,
                patch=source.build,
                language=self.language,
                data_dir=None if self.bundled else source.directory(),
                output_dir=self.output,
                format=self.formats[0],
                module=self.module,
                series_id=self.series_id,
                alternate=self.alternate,
                config=app_of(self).session.path if self.use_profile else None,
            )
            if export.directory.exists() or export.directory.is_symlink():
                self.actions.restore("folder")
                raise ValueError("That folder already exists. Choose a new name.")
            return export
        if source.game != app_of(self).session.source.game:
            raise ValueError("The selected game changed. Choose a new comparison.")
        if self.output.exists() and not self.output.is_dir():
            self.actions.restore("folder")
            raise ValueError("Choose a folder for reports, not a file.")
        if self.live and app_of(self).session.offline:
            raise ValueError("Live reads are unavailable offline. Choose an offline copy.")
        if not self.live and not self.has_copy():
            self.refresh_mode("copies")
            raise ValueError("Saved copy unavailable. Choose a different source.")
        if bool(self.reviewed) and (not bool(reviewed) or not reviewed[0].is_file()):
            raise ValueError("Saved review not found. Reopen Wiki → Review history.")
        report = self.reviewed.review.report if bool(self.reviewed) else {}
        raw_fields = report.get("fields")
        fields = (
            tuple(item for item in raw_fields if isinstance(item, str))
            if _is_sequence(raw_fields)
            else ()
        )
        raw_modules = report.get("modules")
        modules = (
            tuple(item for item in raw_modules if isinstance(item, str))
            if _is_sequence(raw_modules)
            else ()
        )
        raw_series = report.get("series_id")
        series_id = raw_series if isinstance(raw_series, str) else self.series_id
        return contract.release_preview(
            self.topic,
            game=source.game,
            patch=source.build or "",
            data_dir=source.directory(),
            state_dir=self.output,
            snapshot=None if self.live else self.snapshot,
            live=self.live,
            login_reader=self.live and app_of(self).session.reader is not None,
            allow_download=self.live
            and self.check_artwork
            and app_of(self).session.artwork_download,
            cache_file=app_of(self).session.wiki_cache if self.live_items else None,
            seed_dump=self.seed_dump if self.live_items else None,
            discovery=self.matching_mode,
            titles=tuple(row.title for row in self.reviewed.rows)
            if bool(bool(fields) and self.reviewed)
            else (),
            fields=fields,
            modules=(self.module,) if bool(self.module) else modules,
            series_id=series_id,
            create=self.create,
            reviewed=reviewed[0] if bool(reviewed) else None,
            reviewed_sha256=reviewed[1] if bool(reviewed) else None,
        )

    def _live_message(self, reader: ReaderLogin | None) -> str:
        message = (
            f"{self.scope_label()} · {self.topic_label} · {self.source.build_label}\n"
            f"Account · {reader.user if reader else 'Anonymous'}\n\n"
            f"Read pages from www.{self.source.site.domain} and save a local report. No wiki edits."
        )
        if self.check_artwork:
            message += f"\nCheck artwork hashes and reuse saved images · {app_of(self).session.artwork_bundle_label}. No uploads."
        if self.live_items:
            message += " Checks the item index for renamed or duplicate articles."
        elif self.topic == "data":
            message += "\nBuilding the catalog and checking existing data modules can take several minutes."
        if bool(self.reviewed):
            message += "\n\n" + "\n".join(row.title for row in self.reviewed.rows)
        return message

    def _confirm_live_start(self) -> None:
        reader = app_of(self).session.reader
        message = self._live_message(reader)

        def answer(approved: CallbackFlag | None) -> None:
            if not self.is_active:
                return
            if not bool(approved):
                if self.direct:
                    require_scheduled(self.dismiss(), "screen dismissal")
                return
            if (
                app_of(self).session.offline
                or app_of(self).session.reader is not reader
                or app_of(self).session.source != self.source
            ):
                self.status.display = True
                self.status.show(
                    "Account or game data changed. Start the comparison again.", "error"
                )
                return
            self.start_request()

        require_scheduled(
            app_of(self).push_screen(
                Confirm("Compare online?", plain_text(message), f"Compare {self.topic_label}"),
                answer,
            ),
            "screen change",
        )

    def action_start(self) -> None:
        if bool(self.busy or app_of(self).write_task):
            return
        if not self.export and not self.live and not self.has_copy():
            self.refresh_mode("copies")
            return
        if self.live:
            self._confirm_live_start()
            return
        self.start_request()

    def start_request(self) -> None:
        if self.busy or bool(app_of(self).write_task) or not self.is_active:
            return
        self.busy = self.actions.disabled = True
        # Progress occupies the command slot; keep the settings above it visible.
        self.actions = self.actions = self.actions.remove_option("run")
        self.actions.highlighted = None
        self.status.display = True
        self.row_actions.update("")
        self.keys.update("Esc Stop")
        app_of(self).write_task = asyncio.create_task(self.execute())

    async def save_drafts(self, request: contract.BulkExport) -> tuple[str, bool]:
        started = monotonic()
        result = await app_of(self).run_wiki_task(request.argv)
        failed = bool(result.returncode) or not request.directory.is_dir()
        message = ("Save incomplete" if failed else "Drafts saved") + f"\n{request.directory}"
        report = request.report
        if bool(report) and (not report.is_file() or report.is_symlink()):
            report = None
        elapsed = int(monotonic() - started)
        outcome = "error" if failed else "success"
        title = f"Drafts: {self.topic_label} · {elapsed // 60:02}:{elapsed % 60:02}"
        require_scheduled(
            app_of(self).push_screen(
                Readout(
                    title, f"{message}\n\n{literal(result.stderr)}", report=report, outcome=outcome
                )
            ),
            "screen change",
        )
        return message, failed

    async def _prepare_request(self) -> contract.BulkExport | contract.ReleasePreview:
        reviewed = None
        if bool(self.reviewed):
            with self.status.activity("Checking selected changes", keys=self.keys):
                reviewed = await asyncio.to_thread(self.reviewed.prepare)
        return self.request(reviewed)

    async def _run_request(
        self, request: contract.BulkExport | contract.ReleasePreview
    ) -> tuple[str, bool]:
        verb = "Saving" if self.export else "Comparing"
        with self.status.activity(
            f"{verb} {self.topic_label}", str(request.directory), keys=self.keys
        ):
            if isinstance(request, contract.BulkExport):
                return await self.save_drafts(request)
            rows = self.reviewed.rows if bool(self.reviewed) else None
            screen = await ReviewScreen.compare(app_of(self), request, rows)
            failed = bool(screen.exit_code) or not screen.review.completed
            message = (
                "Cached comparison in "
                if screen.cached_age is not None
                else "Check reports in "
                if failed
                else "Reports saved in "
            ) + str(screen.review.directory)
            if self.direct:
                require_scheduled(app_of(self).switch_screen(screen), "screen switch")
            else:
                require_scheduled(app_of(self).push_screen(screen), "screen change")
            return message, failed

    async def execute(self) -> None:
        message, failed = "Interrupted. Check the destination.", True
        stopped = False
        request: contract.BulkExport | contract.ReleasePreview | None = None
        try:
            request = await self._prepare_request()
            message, failed = await self._run_request(request)
        except asyncio.CancelledError:
            message = "Comparison stopped."
            if self.export:
                message = f"Export stopped. Check for partial drafts in {self.output}"
            stopped = True
        except (OSError, RuntimeError, ValueError) as exc:
            message, failed = str(exc) or "The command timed out.", True
        finally:
            self.actions.disabled = False
            self.busy = False
            app_of(self).write_task = None
            selected = self.actions.highlighted_option
            focus = selected.id if bool(bool(selected) and selected.id) else "run"
            if isinstance(request, contract.BulkExport) and self.output.is_dir():
                self.output = self.new_folder()
                focus = "folder"
            self.refresh_mode(focus)
            self.status.display = True
            self.status.show(
                plain_text(message), "warning" if stopped else "error" if failed else "success"
            )
