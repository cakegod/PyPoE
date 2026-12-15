"""One incremental browser for local resources and the included unique item database."""

from __future__ import annotations

import asyncio
import hashlib
import io
import re
import shlex
import unicodedata
from functools import lru_cache
from typing import TYPE_CHECKING

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.content import Content
from textual.screen import ModalScreen, Screen
from textual.visual import Visual
from textual.widgets import Input, Static
from textual.widgets.option_list import Option

from PyPoE.support.names import is_local_label
from PyPoE.tui import preview_cache, wiki_card
from PyPoE.tui.app import Readout, _literal, _names, plain_text
from PyPoE.tui.choices import ActionMenu
from PyPoE.tui.chrome import HeaderLine, navigation_label, resource_label
from PyPoE.tui.controls import Confirm, Document, Matches
from PyPoE.tui.feedback import GLOBAL_KEYS, KeyBar, RowActions, StatusLine
from PyPoE.tui.gem_reader import coalesce
from PyPoE.tui.icons import icon_style
from PyPoE.tui.infobox import render_infobox
from PyPoE.tui.local_discovery import _inspect
from PyPoE.tui.runner import LIMIT, REPORT_LIMIT, Result
from PyPoE.tui.save import SaveNew, SaveSpec, review_warning
from PyPoE.tui.session import RESOURCES, Source
from PyPoE.tui.tables import Table, _decode

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


@lru_cache(maxsize=256)
def _label(kind: str, label: str, width: int, _icons: str):
    row = navigation_label(kind, label)
    return Content.assemble(row.badge, " ", row.text).truncate(max(1, width), ellipsis=True)


def _fold(value: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(c)
    )


class SearchOption(Option):
    """Reuse the search index and option across queries. Style only visible rows."""

    def __init__(self, entry: tuple[str, str], mixed: bool):
        self.entry = entry
        kind, name = entry
        self.folded = _fold(name)
        self.compact = re.sub(r"[\W_]", "", self.folded)
        label = plain_text(name.replace("\\", "\\\\"))
        super().__init__(SearchRow(kind, f"{RESOURCES[kind]} · {label}" if mixed else label))


class SearchRow(Visual):
    def __init__(self, kind: str, label: str):
        self.kind, self.label = kind, label

    def get_height(self, rules, width):
        return 1

    def get_optimal_width(self, rules, container_width):
        return container_width

    def render_strips(self, width, height, style, options):
        return _label(self.kind, self.label, width, icon_style()).render_strips(
            width, 1, style, options
        )[:1]


class Report(ModalScreen[None]):
    AUTO_FOCUS = "#messages"
    BINDINGS = [
        ("escape,f6", "dismiss", "Close"),
        ("left", "page(-1)", "Previous"),
        ("right", "page(1)", "Next"),
    ]
    app: Shell

    def __init__(self, source: Source, name: str) -> None:
        super().__init__()
        self.source = source
        self.name_value = name
        self.pages: list[str] = []
        self.index = 0

    def compose(self) -> ComposeResult:
        yield HeaderLine("Gems / Source", "gem")
        self.title_bar = StatusLine(id="status", markup=False)
        yield self.title_bar
        self.text = Static(markup=False)
        self.panel = Document(self.text, id="messages")
        yield self.panel
        yield KeyBar("←→ Page  ↑↓ Scroll  Esc Back", id="keys")

    def on_mount(self) -> None:
        self.run_worker(self.load_report)

    async def load_report(self) -> None:
        command = ""
        try:
            request = self.source.gem_report(self.name_value)
            command = shlex.join(("pypoe", *request.argv))
            with self.title_bar.activity("Reading gem source"):
                result = await self.app.runner(request.argv)
            if result.returncode:
                raise ValueError(_literal(result.stderr))
            text = _inspect(
                result.stdout,
                request,
                self.name_value if self.name_value.startswith("Metadata/") else None,
                limit=REPORT_LIMIT,
                full=True,
            )
            text = plain_text(text)
            self.pages = [text[i : i + 12000] for i in range(0, len(text), 12000)]
            self.pages.append(command + "\n\n" + _literal(result.stderr))
            self.action_page(0)
            self.panel.focus()
        except (ValueError, RuntimeError, OSError) as exc:
            self.title_bar.show("Gem source unavailable", "error")
            self.text.update(f"{exc or 'Timed out'}\n\n{command}")

    def action_page(self, delta: int) -> None:
        if 0 <= self.index + delta < len(self.pages):
            self.index += delta
            self.title_bar.update(
                f"Gem source · JSON · {self.index + 1}/{len(self.pages)} · Command on last page"
            )
            self.text.update(self.pages[self.index])
            self.panel.scroll_home(animate=False)


class ResourceActions(ActionMenu):
    def enter_verb(self, key: str) -> str:
        return "Toggle" if key == "bundles" else super().enter_verb(key)

    def choice_label(self, key: str, label: str):
        if key == "bundles":
            return navigation_label(
                "switch", "Game bundles   ", self.app.session.artwork_bundle_label
            )
        return super().choice_label(key, label)

    def choose(self, key: str) -> None:
        if key != "bundles":
            super().choose(key)
            return
        try:
            self.app.session.toggle_artwork_bundles()
        except (OSError, ValueError, RuntimeError) as exc:
            self.status.display = True
            self.problem(f"Cannot save game bundle preference: {exc}")
        else:
            self.status.display = False
            self.refresh_choices()


class Browser(Screen[None]):
    help_text = "Type to filter resource names. ↓ browses results, Enter opens details. Enter in Details opens Actions for saving a local file, reading wikitext or JSON, and inspecting the source. Save never edits the wiki. Tables use ← and → to change rows. Esc returns to the list, clears a filter, then goes Home."
    app: Shell
    AUTO_FOCUS = "#query"
    DEFAULT_CSS = """
    Browser #status.info, Browser #status.working {
        height: 1; text-wrap: nowrap; text-overflow: ellipsis;
    }
    """
    BINDINGS = [
        ("enter", "actions", "Actions"),
        ("escape", "back", "Back"),
        ("down", "move(1)", "Next"),
        ("up", "move(-1)", "Previous"),
        ("slash", "search", "Search"),
        ("left", "row(-1)", "Previous"),
        ("right", "row(1)", "Next"),
        ("ctrl+left", "edge(False)", "First"),
        ("ctrl+right", "edge(True)", "Last"),
    ]

    def __init__(self, kind: str) -> None:
        super().__init__()
        self.kind = kind
        self.entries: list[tuple[str, str]] = []
        self.filtered: list[tuple[str, str]] = []
        self.current: tuple[str, str] | None = None
        self.table: Table | None = None
        self.row = 0
        self.draft = ""
        self.review_warning = ""
        self.diagnostics = ""
        self.failures: list[str] = []
        self.sequence = 0
        self.opened = False
        self.card_pending: tuple[int, str] | None = None
        self.last_selection = 0.0
        self.flush = asyncio.Event()
        self.ready = False
        self.preview_failed = False
        self.loaded = False
        self.submitted = False
        self.count_label = ""
        self.generation = 0
        self.rows: dict[tuple[str, str], SearchOption] = {}
        self.aliases: list[tuple[str, str]] = []

    def compose(self) -> ComposeResult:
        header = HeaderLine(RESOURCES.get(self.kind, "All resources"), self.kind)
        self.heading = header.context
        yield header
        self.status = StatusLine(id="status", markup=False)
        yield self.status
        with Horizontal():
            self.matches = Matches(id="matches", markup=False)
            self.matches.click_selects = True
            yield self.matches
            self.body = Static(markup=False)
            self.picture = None
            with Document(id="details") as self.details:
                yield self.body
                if self.app.image_widget:
                    self.picture = self.app.image_widget(id="published-card")
                    self.picture.display = False
                    yield self.picture
        self.search = Input(
            placeholder="Search by name", id="query", select_on_focus=False, max_length=512
        )
        self.matches.search_field = self.search
        self.search.border_title = "Search"
        yield self.search
        self.row_actions = RowActions(id="row-actions")
        yield self.row_actions
        self.keys = KeyBar(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.reload()

    def reload(self) -> None:
        if self.generation and self.source == self.app.session.source:
            for kind in RESOURCES:
                self.app.session.names.pop((self.source, kind), None)
            if self.app.gems:
                self.app.gems.invalidate()
        self.generation += 1
        self.rows.clear()
        self.aliases.clear()
        self.loaded = False
        self.submitted = False
        self.reset_preview()
        self.matches.clear_options()
        self.entries.clear()
        self.filtered.clear()
        self.failures.clear()
        self.source = self.app.session.source
        self.key = (self.source, self.kind)
        query, self.initial = self.app.session.positions.get(self.key, (self.search.value, 0))
        self.initial_query = query
        self.before_search = 0
        self.last_query = query
        self.search.value = query
        label = "PoE 2 · Bundled uniques" if self.kind == "unique" else self.source.summary
        self.heading.update(plain_text(label))
        self.search.placeholder = (
            "Find a bundled schema name"
            if self.kind == "table"
            else "Search by name or Metadata/… ID"
            if self.kind in ("gem", "item")
            else "Search by name"
        )
        self.limited = self.kind == "all" and (not self.source.root or self.source.game == 1)
        self.index_progress = "Loading names…"
        self.status.show(self.index_progress, "working")
        self.search.focus()
        self.layout_panes()
        self.run_worker(self.load_names(self.generation), group="names", exclusive=True)

    async def read_resource(
        self,
        source: Source,
        kind: str,
        name: str,
        argv: tuple[str, ...],
        flush: asyncio.Event | None = None,
    ):
        if self.app.gems and (kind in ("unique", "table") or (source.game == 2 and source.build)):
            try:
                return await self.app.gems.read(source, name, kind=kind, flush=flush)
            except (OSError, ValueError, RuntimeError):
                # Broken transport only; normal validation errors are Result values.
                pass
        else:
            await coalesce(flush)
        return await self.app.runner(argv), None

    async def load_names(self, generation: int) -> None:
        source = self.source
        kinds = list(RESOURCES) if self.kind == "all" else [self.kind]
        if self.limited:
            kinds = ["unique", "table"]
        groups: dict[str, list[tuple[str, str]]] = {}
        all_cached = all((source, k) in self.app.session.names for k in kinds)

        async def index(kind: str) -> None:
            key = (source, kind)
            cache = self.app.session.names
            entries = []
            try:
                if key not in cache:
                    result, _ = await self.read_resource(source, kind, "", source.find(kind))
                    if generation != self.generation:
                        return
                    if result.returncode:
                        raise ValueError(_literal(result.stderr))
                    names = _names(result.stdout, 4096, valid=is_local_label)
                    if kind == "unique" and self.app.gems and self.app.gems.aliases is not None:
                        self.app.session.aliases = self.app.gems.aliases
                    elif kind == "unique":
                        from PyPoE.wiki.poe2.uniques import UniquesParser

                        parser = await asyncio.to_thread(UniquesParser, None)
                        if generation != self.generation:
                            return
                        self.app.session.aliases = parser.aliases
                    cache[key] = names
                if kind == "unique":
                    self.aliases = [
                        (_fold(alias), target) for alias, target in self.app.session.aliases.items()
                    ]
                entries = [(kind, n) for n in cache[key]]
            except (ValueError, RuntimeError, OSError) as exc:
                if generation != self.generation:
                    return
                self.failures.append(f"{RESOURCES[kind]}: {exc or 'Timed out'}")
            groups[kind] = entries
            for entry in entries:
                self.rows[entry] = SearchOption(entry, self.kind == "all")
            self.loaded = len(groups) == len(kinds)
            if not self.loaded and all_cached:
                return
            self.entries = [e for k in kinds for e in groups.get(k, ())]
            # Keep an explicit selection by identity. A provisional search hit
            # must not steal focus or start a read before higher ranks arrive.
            position = (
                self.initial if self.loaded and self.initial_query == self.search.value else 0
            )
            self.index_progress = f"Loading names · {len(groups)}/{len(kinds)} checked"
            self.filter_names(position, keep=self.current)
            if self.loaded and self.submitted:
                self.submitted = False
                if self.filtered:
                    self.open_preview()
                else:
                    self.preview_keys()

        await asyncio.gather(*(index(kind) for kind in kinds))

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input is self.search and event.value == self.search.value:
            self.submitted = False
            if event.value != self.initial_query:
                self.initial = 0
            if event.value and not self.last_query:
                self.before_search = self.matches.highlighted or 0
            self.filter_names(0 if event.value else self.before_search)

    def _matching_names(self, raw: str, needle: str) -> list[tuple[str, str]]:
        if not needle:
            return self.entries.copy()
        if raw.startswith("Metadata/") and self.kind in ("gem", "item"):
            return [(self.kind, raw)]
        found = [e for e in self.entries if needle in self.rows[e].folded]
        targets = {target for alias, target in self.aliases if needle in alias}
        if targets:
            seen = set(found)
            for entry in self.entries:
                if entry[0] == "unique" and entry[1] in targets and entry not in seen:
                    seen.add(entry)
                    found.append(entry)
        if found:

            def rank(entry):
                name = self.rows[entry].folded
                return name != needle and not (
                    entry[0] == "table" and name.removesuffix(".dat") == needle
                )

            found.sort(key=rank)
        elif compact := re.sub(r"[\W_]", "", needle):
            found = [e for e in self.entries if compact in self.rows[e].compact]
        return found

    def option_for(self, entry: tuple[str, str]) -> SearchOption:
        # Equal labels may occupy separate rows. Textual uses each Option's
        # identity for mouse clicks, so only reuse it for the original row.
        row = self.rows.get(entry)
        return row if row and row.entry is entry else SearchOption(entry, self.kind == "all")

    def filter_names(self, index: int, *, keep: tuple[str, str] | None = None) -> None:
        raw = self.last_query = self.search.value
        needle = _fold(raw).strip()
        matches = self._matching_names(raw, needle)
        if matches != self.filtered:
            self.filtered = matches
            if matches:
                self.matches.set_options(map(self.option_for, matches))
            else:
                self.matches.clear_options()
        if keep and keep in self.filtered:
            index = self.filtered.index(keep)
        else:
            keep = None
        count = len(self.filtered)
        self.matches.can_focus = self.details.can_focus = bool(count)
        status = "1 match" if count == 1 else f"{count:,} matches" if count else "No matches"
        if self.failures:
            missing = ", ".join(error.partition(":")[0] for error in self.failures)
            status += f" · Missing {missing}"
        elif self.limited:
            status += " · Uniques and tables only"
        previous = self.count_label
        self.count_label = status
        self.preview_keys()
        if count:
            index = min(index, count - 1)
            self.matches.highlighted = index
            if (needle and self.loaded) or keep:
                if self.current != self.filtered[index]:
                    self.select_preview()
                elif previous != status:
                    # Keep the preview and any pending read. Replacing just the
                    # count preserves the rest of the label, including its style.
                    current = self.status.content
                    if isinstance(current, (str, Content)) and str(current).startswith(previous):
                        self.status.update(status + current[len(previous) :])
                return
        self.reset_preview()
        if not self.loaded:
            self.show_loading()
            return
        if count:
            self.status.show(status, "warning" if self.failures else "info")
            self.body.update("Select a result to preview it.")
            return
        if self.failures:
            message = f"Unavailable: {missing}.\nOpen Actions to retry."
        elif self.limited:
            message = "Gems and base items not searched.\nSelect PoE 2 in Game data."
        elif self.kind == "all" and raw.startswith("Metadata/"):
            message = "Open Gems or Base items to search by ID."
        elif not self.entries:
            message = "Empty index · Check Game data"
        else:
            message = "No matches · Try another name."
        self.status.show(message, "error" if self.failures else "warning")

    def show_loading(self) -> None:
        count = f"{self.count_label} · " if self.filtered else ""
        label = "Opening after names load…" if self.submitted else count + self.index_progress
        self.status.show(label, "working")
        self.preview_keys()

    def reset_preview(self, *, clear: bool = True) -> None:
        self.sequence += 1
        self.opened = False
        self.card_pending = None
        self.workers.cancel_group(self, "preview")
        self.workers.cancel_group(self, "published")
        self.show_local()
        self.current = None
        self.ready = False
        self.preview_failed = False
        self.table = None
        self.draft = self.diagnostics = self.review_warning = ""
        if clear:
            self.details.remove_class("wiki-card")
            self.body.update("")

    def on_option_list_option_highlighted(self, event: Matches.OptionHighlighted) -> None:
        if event.option is self.matches.highlighted_option and self.matches.has_focus:
            self.select_preview()

    def action_move(self, delta: int) -> None:
        if not self.filtered or self.details.has_focus:
            return
        self.submitted = False
        self.matches.focus()
        if delta < 0:
            self.matches.action_cursor_up()
        self.select_preview()

    def action_search(self) -> None:
        self.opened = False
        self.search.display = True
        self.search.focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input is self.search and event.value == self.search.value:
            if not self.loaded:
                self.submitted = True
                self.show_loading()
            elif self.filtered:
                self.open_preview()
            else:
                self.action_actions()

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        clicked = self.matches.clicked
        self.matches.clicked = False
        if not (self.is_active and event.option is self.matches.highlighted_option):
            return
        if clicked:
            self.matches.focus()
            self.select_preview()
            return
        self.open_preview()

    def open_preview(self) -> None:
        self.submitted = False
        self.details.display = True
        self.set_focus(self.details)
        self.select_preview(immediate=True)
        self.opened = True
        if self.ready:
            self.auto_card()

    def select_preview(self, immediate: bool = False) -> None:
        index = self.matches.highlighted
        if index is None or index >= len(self.filtered):
            return
        entry = self.filtered[index]
        if self.current == entry:
            if immediate:
                self.flush.set()
            return
        self.reset_preview(clear=False)
        self.current = entry
        now = asyncio.get_running_loop().time()
        self.flush = asyncio.Event()
        # A partial name often changes again before the reader can start.
        typing = self.search.has_focus and self.search.value
        if immediate or (not typing and now - self.last_selection > 0.1):
            self.flush.set()
        self.last_selection = now
        kind, name = entry
        try:
            argv = self.source.export(kind, name)
            self.diagnostics = shlex.join(("pypoe", *argv))
            if self.app.gems and (cached := self.app.gems.cached(self.source, kind, name)):
                self._display_preview(entry, *cached)
                return
        except (ValueError, RuntimeError, OSError) as exc:
            self._preview_error(exc)
            return
        self.body.update("")
        self.preview_keys()
        self.status.show(f"{self.count_label} · Loading {plain_text(name)}…", "working")
        self.run_worker(
            self.preview(self.sequence, entry, argv, self.flush), group="preview", exclusive=True
        )

    def _card_status(self, kind: str, name: str, label: str = "Draft") -> None:
        if self.review_warning:
            self.status.show("Needs review\n" + self.review_warning, "warning")
            return
        prefix = f"{self.count_label} · {label}: "
        self.status.show(resource_label(kind, plain_text(name), prefix=prefix))

    async def preview(
        self, sequence: int, entry: tuple[str, str], argv: tuple[str, ...], flush: asyncio.Event
    ) -> None:
        kind, name = entry
        try:
            result, icon = await self.read_resource(self.source, kind, name, argv, flush)
            if sequence == self.sequence:
                self._display_preview(entry, result, icon)
        except (ValueError, RuntimeError, OSError) as exc:
            if sequence == self.sequence:
                self._preview_error(exc)

    def _display_preview(self, entry: tuple[str, str], result: Result, icon: str | None) -> None:
        kind, name = entry
        self.icon_id = icon
        diagnostics = _literal(result.stderr)
        self.diagnostics += "\n\n" + diagnostics
        if result.returncode:
            raise ValueError(diagnostics or f"CLI exit {result.returncode}")
        if not result.stdout.strip():
            raise ValueError("Empty preview.")
        if kind == "table":
            self.details.remove_class("wiki-card")
            if len(result.stdout) > LIMIT:
                raise ValueError("Over 64 KiB. No partial rows shown. See Source and commands.")
            self.table = _decode(name, result.stdout)
            self.row = 0
            self.render_row()
            self.ready = self.table.previewable
        else:
            if len(result.stdout) > LIMIT:
                raise ValueError("Over 64 KiB. No partial cards shown. See Source and commands.")
            self.review_warning = review_warning(diagnostics)
            self.draft = plain_text(result.stdout.decode().replace("\r\n", "\n"))
            card = render_infobox(kind, self.draft)
            self._card_status(kind, name)
            self.details.add_class("wiki-card")
            self.body.update(card)
            self.ready = True
        self.details.scroll_home(animate=False)
        self.preview_keys()
        if self.ready:
            self.auto_card()

    def _preview_error(self, exc: Exception) -> None:
        self.preview_failed = True
        reason = plain_text(str(exc).strip() or "Read timed out.")
        self.details.remove_class("wiki-card")
        self.status.show("Preview failed\n" + " ".join(reason.split())[:78], "error")
        self.diagnostics += "\n" + reason if reason not in self.diagnostics else ""
        self.body.update(reason)
        self.preview_keys()

    def preview_keys(self) -> None:
        back = "Esc Clear" if self.search.value else "Esc Back"
        if self.submitted:
            actions = ""
            hint = f"Esc Cancel  {GLOBAL_KEYS}"
        elif self.details.has_focus:
            actions = "Enter Actions"
            if self.table and len(self.table.rows) > 1:
                actions += "  ←→ Row"
            hint = f"↑↓ Scroll  Esc Back  {GLOBAL_KEYS}"
        elif self.filtered:
            actions = "Enter Details"
            if self.matches.has_focus:
                hint = f"↑↓ Move  / Search  {back}  {GLOBAL_KEYS}"
            else:
                hint = f"↓ Browse  {back}  {GLOBAL_KEYS}"
        elif self.loaded:
            actions = ""
            hint = f"Enter Actions  {back}  {GLOBAL_KEYS}"
        else:
            actions = ""
            hint = f"{back}  {GLOBAL_KEYS}"
        if actions != self.row_actions.content:
            self.row_actions.update(actions)
        if hint != self.keys.content:
            self.keys.update(hint)

    def action_actions(self) -> None:
        if not self.is_active or (self.filtered and not self.details.has_focus):
            return
        rows = []
        if self.preview_failed:
            rows.append(("preview", "Retry preview", "refresh"))
        if self.ready:
            label = (
                "Save full table…"
                if self.table and self.table.sample_total
                else "Save local draft…"
                if self.picture is not None and self.picture.display
                else "Save as…"
            )
            rows.append(("save", label, "export"))
        if self.draft:
            rows.append(("draft", "View wikitext", "draft"))
            if self.source.game == 2 and not self.app.session.offline:
                rows.append(("artwork", "Check artwork online", "assets images icons"))
                rows.append(("bundles", "Game bundles", "artwork download local"))
        if self.current and self.current[0] == "gem" and self.source.build:
            rows.append(("report", "View gem JSON", "source"))
        if self.wiki_title():
            rows.append(("wiki", "Open wiki in browser…", ""))
            if self.picture is not None:
                rows.append(
                    (
                        "switch",
                        "Show local text" if self.picture.display else "Load online card…",
                        "preview",
                    )
                )
        if self.failures:
            rows.append(("retry", "Retry loading names", "reload refresh"))
        rows.append(("info", "Technical details", "diagnostics source commands"))
        self.app.push_screen(ResourceActions("Resource actions", rows), self.choose_action)

    def choose_action(self, action: str | None) -> None:
        if action and self.is_active:
            handlers = {
                "preview": self.retry_preview,
                "retry": self.retry,
                "save": self.action_save_new,
                "draft": self.action_draft,
                "artwork": self.action_artwork,
                "report": self.action_report,
                "wiki": self.action_wiki,
                "switch": self.action_toggle_card,
                "info": self.action_diagnostics,
            }
            handlers[action]()

    def retry_preview(self) -> None:
        if not self.preview_failed or self.app.session.source != self.source:
            return
        if self.app.gems:
            self.app.gems.invalidate()
        self.reset_preview()
        self.open_preview()

    def retry(self) -> None:
        self.remember()
        self.matches.display = self.search.display = True
        self.reload()

    def show_local(self) -> None:
        if self.picture is not None:
            self.picture.display = False
            self.picture.image = None
        self.body.display = True

    def wiki_title(self) -> str | None:
        if self.app.session.offline or not self.current or not self.draft:
            return None
        # Never pass a search string, game ID, path or wikitext to a remote service.
        from PyPoE.wiki.poe2.article import article_fields

        try:
            name = article_fields(self.draft).get("name", "")
        except ValueError:
            return None
        return name if is_local_label(name) and not name.startswith("Metadata/") else None

    def action_wiki(self) -> None:
        if title := self.wiki_title():
            self.app.confirm_browser(wiki_card.wiki_url(title))

    def action_toggle_card(self) -> None:
        title = self.wiki_title()
        if self.picture is None or not self.current or not title:
            return
        if self.picture.display:
            self.show_local()
            self.details.scroll_home(animate=False)
            self._card_status(*self.current)
            return
        self.request_card(title, ask=True)

    def auto_card(self) -> None:
        if self.picture is None or self.picture.display:
            return
        if title := self.wiki_title():
            # Cards load automatically. Manual loading still asks for approval.
            self.request_card(title, ask=False, approved=True)

    def request_card(self, title: str, *, ask: bool, approved: bool = False) -> None:
        if self.card_pending == (self.sequence, title):
            return
        self.card_pending = (self.sequence, title)
        self.run_worker(
            self.load_published(self.sequence, title, ask=ask, approved=approved),
            group="published",
            exclusive=True,
        )

    def confirm_card(self, sequence: int, title: str) -> None:
        def load(approved: bool | None) -> None:
            if (
                approved
                and self.is_active
                and sequence == self.sequence
                and title == self.wiki_title()
            ):
                self.run_worker(
                    self.load_published(sequence, title, approved=True),
                    group="published",
                    exclusive=True,
                )

        self.app.push_screen(
            Confirm(
                "Load online card?",
                f"{title}\n\nRead the article or download artwork and fonts from poe2wiki.net and cdn.poe2db.tw for this card. Assets may be cached locally.",
                "Load this card",
            ),
            load,
        )

    async def load_published(
        self, sequence: int, title: str, *, ask: bool = False, approved: bool = False
    ) -> None:
        try:
            await self._load_published(sequence, title, ask=ask, approved=approved)
        finally:
            if self.card_pending == (sequence, title):
                self.card_pending = None

    async def _load_published(
        self, sequence: int, title: str, *, ask: bool = False, approved: bool = False
    ) -> None:
        if (
            not self.current
            or self.picture is None
            or sequence != self.sequence
            or self.app.session.offline
        ):
            return
        kind, _ = self.current
        from PyPoE.wiki.poe2.article import article_fields

        cache = self.app.wiki_cards
        fields = article_fields(self.draft) if kind == "gem" else {}
        illustrated = bool(
            fields.get("metadata_id", "").startswith("Metadata/") and fields.get("skill_id")
        )
        if illustrated:
            digest = hashlib.sha256(self.draft.encode()).hexdigest()
            key = f"gem-card-v6:{self.source.build}:{digest}:{self.icon_id}"
        else:
            key = f"published-card-v1:{title}"
        try:
            if key not in cache:
                saved = await asyncio.to_thread(preview_cache.get, key, days=1)
                if saved and saved.startswith(b"\x89PNG"):
                    if len(cache) >= 12:
                        del cache[next(iter(cache))]
                    cache[key] = saved
            if sequence != self.sequence or self.app.session.offline:
                return
            if key not in cache:
                if not approved:
                    if ask and self.is_active and self.details.has_focus:
                        self.confirm_card(sequence, title)
                    return
                self.status.show(f"{self.count_label} · Loading card…", "working")
                async with asyncio.timeout(30):
                    if illustrated:
                        from PyPoE.tui import gem_card

                        icon_id = self.icon_id
                        if icon_id is None:
                            request = self.source.gem_report(fields["metadata_id"])
                            result = await self.app.runner(request.argv)
                            icon_id = (
                                gem_card.icon_path(fields, result.stdout)
                                if not result.returncode
                                else ""
                            )
                        png = await gem_card.capture(fields, icon_id, self.app.renderer)
                    else:
                        png = await wiki_card.capture(title)
                await asyncio.to_thread(preview_cache.put, key, png)
                if len(cache) >= 12:
                    del cache[next(iter(cache))]
                cache[key] = png
            if sequence != self.sequence or self.app.session.offline:
                return
            # With both axes auto, textual-image shrinks tall cards to the
            # viewport height. Preserve native width and scroll vertically.
            from PIL import Image

            with Image.open(io.BytesIO(cache[key])) as image:
                cols = max(1, round(image.width / (2 if illustrated else 1) / self.app.cell_pixels))
            pixels = cache[key]
            if illustrated and self.app.sixel_height:
                from PyPoE.tui.gem_card import sixel_image

                width = (
                    min(cols, max(1, self.details.content_size.width - 1)) * self.app.cell_pixels
                )
                picture = await asyncio.to_thread(sixel_image, pixels, width, self.app.sixel_height)
                if sequence != self.sequence or self.app.session.offline:
                    return
            else:
                picture = io.BytesIO(pixels)
            self.picture.styles.width = cols
            self.picture.image = picture
            self.picture.display = True
            self.body.display = False
            self.details.scroll_home(animate=False)
            self._card_status(kind, title, "Gem card" if illustrated else "Published")
            if illustrated:
                self.diagnostics += "\n\nLocal draft · PoE2DB artwork · PoE2Wiki Fontin fonts"
            else:
                self.diagnostics += "\n\nPublished page (not the export): " + wiki_card.wiki_url(
                    title
                )
        except (ValueError, RuntimeError, OSError, ImportError) as exc:
            if sequence == self.sequence:
                self.show_local()
                self.status.show(f"{self.count_label} · Local draft · Card unavailable", "warning")
                self.diagnostics += "\n\nWiki: " + plain_text(str(exc) or "Timed out")

    def render_row(self) -> None:
        table = self.table
        if not table or not self.current:
            return
        name = self.current[1]
        if not table.rows:
            self.status.show(f"No rows · {name}", "warning")
            self.body.update("\n".join(table.columns))
            return
        if table.sample_total:
            label = f"Sample {self.row + 1}/{len(table.rows)} · {table.sample_total:,} total"
        else:
            label = f"Row {self.row + 1} of {len(table.rows)}"
        self.status.show(f"{label} · {name}")
        text = table.row_text(self.row)
        self.body.update(
            text if text is not None else "Row exceeds 64 KiB. See Source and commands."
        )
        self.details.scroll_home(animate=False)

    def action_edge(self, last: bool) -> None:
        if self.table and self.table.rows:
            self.row = len(self.table.rows) - 1 if last else 0
            self.render_row()

    def action_row(self, delta: int) -> None:
        if self.table and self.table.rows:
            self.row = max(0, min(self.row + delta, len(self.table.rows) - 1))
            self.render_row()

    def action_diagnostics(self) -> None:
        info = (
            "Included PoE 2 unique item database"
            if self.current and self.current[0] == "unique"
            else self.source.label
        )
        commands = [info, *self.failures]
        for kind in RESOURCES if self.kind == "all" else [self.kind]:
            if (self.source, kind) in self.app.session.names:
                try:
                    commands.append(shlex.join(("pypoe", *self.source.find(kind))))
                except (ValueError, RuntimeError, OSError) as exc:
                    commands.append(str(exc))
        commands.append(self.diagnostics)
        self.app.push_screen(Readout("Source and commands", plain_text("\n\n".join(commands))))

    def action_report(self) -> None:
        if self.current and self.current[0] == "gem" and self.source.build:
            self.app.push_screen(Report(self.source, self.current[1]))

    def action_artwork(self) -> None:
        from PyPoE.tui.artwork import Artwork

        if self.draft:
            self.app.push_screen(
                Artwork(title=self.wiki_title() or "", draft=self.draft, build=self.source.build)
            )

    def action_draft(self) -> None:
        if self.draft:
            self.app.push_screen(Readout("Wiki draft", self.draft))

    def action_save_new(self) -> None:
        if not self.current or not self.ready or not self.is_active:
            return
        kind, name = self.current
        source = self.source
        info = "Included unique item database" if kind == "unique" else source.label
        if self.review_warning:
            info = f"Needs review: {self.review_warning}\n{info}"
        spec = SaveSpec(
            RESOURCES[kind],
            plain_text(f"{name}\n{info}"),
            "Export all rows, not just the sample."
            if self.table and self.table.sample_total
            else "Export all rows again."
            if kind == "table"
            else "Export the complete wiki draft again.",
            ".json" if kind == "table" else "",
        )

        selected = self.matches.highlighted_option

        def start(target):
            if (
                not selected
                or self.matches.highlighted_option is not selected
                or self.current != (kind, name)
                or self.app.session.source != source
                or not self.ready
            ):
                raise ValueError("Selection changed. Preview it again.")
            self.app.start_save(dialog, target, source.export(kind, name, target))

        dialog = SaveNew(spec, start)
        self.app.push_screen(dialog)

    def on_resize(self, event: events.Resize) -> None:
        self.set_class(event.size.width < 68, "narrow")
        self.layout_panes()

    def on_descendant_focus(self) -> None:
        if self.matches.has_focus:
            self.submitted = False
            self.select_preview()
        self.layout_panes()

    def on_key(self, event: events.Key) -> None:
        if event.key in ("tab", "shift+tab") and not self.search.display:
            self.action_search()
            event.stop()

    def layout_panes(self) -> None:
        narrow = self.has_class("narrow")
        self.matches.display = self.search.display = not narrow or not self.details.has_focus
        self.details.display = not narrow or self.details.has_focus
        self.preview_keys()

    def remember(self) -> None:
        self.app.session.positions[self.key] = (self.search.value, self.matches.highlighted or 0)

    def action_back(self) -> None:
        self.opened = False
        if self.submitted:
            self.submitted = False
            self.show_loading()
        elif self.details.has_focus:
            self.matches.display = self.search.display = True
            self.matches.focus()
        elif self.search.value:
            self.search.value = ""
            self.search.focus()
        else:
            self.remember()
            self.dismiss()
