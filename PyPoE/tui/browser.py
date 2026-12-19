"""One incremental browser for local resources and the included unique item database."""

from __future__ import annotations

import asyncio
import hashlib
import io
import shlex
from functools import lru_cache
from typing import TYPE_CHECKING, ClassVar, NamedTuple, final

from rich.cells import cell_len
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.visual import RenderOptions, Visual
from textual.widgets import Input, Static
from textual.widgets.option_list import Option
from typing_extensions import override

from PyPoE.export.resources import ALL_RESOURCES, NAMES, RESOURCES
from PyPoE.support.names import is_local_label, search_ranks
from PyPoE.tui import preview_cache, wiki_card
from PyPoE.tui.appearance import AppearanceScreen
from PyPoE.tui.apptypes import app_of
from PyPoE.tui.calls import (
    cancel_workers,
    focus_widget,
    gather_tasks,
    prevent_event,
    require_scheduled,
    stop_event,
)
from PyPoE.tui.choices import ChoiceList, matches_query
from PyPoE.tui.chrome import (
    HeaderLine,
    navigation_label,
    resource_label,
    semantic_color,
)
from PyPoE.tui.controls import Confirm, Document, Matches, command_option
from PyPoE.tui.feedback import GLOBAL_KEYS, KeyBar, RowActions, StatusLine
from PyPoE.tui.gem_reader import coalesce
from PyPoE.tui.icons import icon_style
from PyPoE.tui.infobox import render_infobox
from PyPoE.tui.preview import Table, decode_table, inspect_report, literal, parse_names
from PyPoE.tui.readout import Readout, plain_text
from PyPoE.tui.runner import LIMIT, REPORT_LIMIT, Result
from PyPoE.tui.save import SaveNew, SaveSpec, review_warning
from PyPoE.tui.session import Source

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from textual import events
    from textual.app import ComposeResult
    from textual.binding import BindingType
    from textual.css.styles import RulesMap
    from textual.strip import Strip
    from textual.style import Style
    from textual_image.widget import AutoImage, SixelImage, TGPImage

    from PyPoE.tui.apptypes import CallbackFlag


_POE2 = 2


_SELECTION_DELAY = 0.1
_MAX_IMAGE_CACHE = 12


@lru_cache(maxsize=256)
def _label(kind: str, label: str, width: int, _icons: str, _color: str) -> Content:
    row = navigation_label(kind, label)
    return Content.assemble(row.badge, " ", row.text).truncate(max(1, width), ellipsis=True)


@final
class _CardRequest(NamedTuple):
    illustrated: bool
    fields: dict[str, str]
    key: str
    ask: bool
    approved: bool


@final
class SearchOption(Option):
    """Reuse the search index and option across queries. Style only visible rows."""

    def __init__(self, entry: tuple[str, str], *, mixed: bool) -> None:
        self.entry = entry
        kind, name = entry
        label = plain_text(name)
        super().__init__(SearchRow(kind, f"{NAMES[kind]} · {label}" if mixed else label))


@final
class SearchRow(Visual):
    def __init__(self, kind: str, label: str) -> None:
        self.kind, self.label = kind, label

    @override
    def get_height(self, rules: RulesMap, width: int) -> int:
        return 1

    @override
    def get_optimal_width(self, rules: RulesMap, container_width: int) -> int:
        return container_width

    @override
    def render_strips(
        self, width: int, height: int | None, style: Style, options: RenderOptions
    ) -> list[Strip]:
        color = semantic_color(self.kind)
        return _label(self.kind, self.label, width, icon_style(), color).render_strips(
            width, 1, style, options
        )[:1]


@final
class Report(Readout):
    empty_text = ""

    def __init__(self, source: Source, name: str) -> None:
        super().__init__("Gem JSON", "", kind="gem")
        self.source = source
        self.name_value = name
        self.diagnostics = ""
        self.status = StatusLine(id="status", markup=False)

    @override
    def compose(self) -> ComposeResult:
        yield from super().compose()
        yield self.status

    @override
    def on_mount(self) -> None:
        self.heading_bar.context.update(plain_text(self.name_value))
        require_scheduled(self.run_worker(self.load_report), "background worker")

    async def load_report(self) -> None:
        try:
            await self._read_report()
        except (ValueError, RuntimeError, OSError) as exc:
            self.status.show("Gem JSON unavailable", "error")
            self.data = plain_text(str(exc) or "Timed out")
        self.action_page(0)

    async def _read_report(self) -> None:
        request = self.source.gem_report(self.name_value)
        self.diagnostics = shlex.join(("pypoe", *request.argv))
        with self.status.activity("Reading gem JSON"):
            result = await app_of(self).runner(request.argv)
        messages = literal(result.stderr)
        if messages:
            self.diagnostics += "\n" + messages
        if result.returncode:
            raise ValueError(messages or f"CLI exit {result.returncode}")
        self.data = plain_text(inspect_report(result.stdout, request, limit=REPORT_LIMIT))
        self.status.show("See Technical details for warnings." if messages else "", "warning")


class ResourceAction(NamedTuple):
    key: str
    label: str
    run: Callable[[], None]
    aliases: str = ""


@final
class Browser(AppearanceScreen[None]):
    help_text = (
        "Search by name, then open a result to see its actions beside the preview. "
        "Typing in Actions filters the commands. Returning to results keeps your selection. "
        "Saving creates a local file and never edits the wiki."
    )

    header: HeaderLine
    matches: Matches
    actions: ChoiceList
    status: StatusLine
    body: Static
    picture: AutoImage | SixelImage | TGPImage | None
    details: Document
    subject: Static
    search: Input
    action_filter: Input
    row_actions: RowActions
    keys: KeyBar
    report_details: str
    icon_id: str | None
    AUTO_FOCUS = "#query"
    BINDINGS: ClassVar[list[BindingType]] = [
        ("escape", "back", "Back"),
        ("down", "browse", "Results"),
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
        self.card_pending: tuple[int, str] | None = None
        self.last_selection = 0.0
        self.flush = asyncio.Event()
        self.ready = False
        self.preview_failed = False
        self.loaded = False
        self.submitted = False
        self.commands: list[ResourceAction] = []
        self.preview_message = ("", "info")
        self.generation = 0
        self.rows: dict[tuple[str, str], SearchOption] = {}
        self.source = Source()
        self.key: tuple[Source, str] = (self.source, self.kind)
        self.initial = 0
        self.initial_query = ""
        self.before_search = 0
        self.last_query = ""
        self.limited = False
        self.index_progress = ""

        self.action_filter = Input()
        self.actions = ChoiceList(markup=False)
        self.body = Static(markup=False)
        self.details = Document()
        self.icon_id = None
        self.keys = KeyBar("")
        self.matches = Matches(markup=False)
        self.picture = None
        self.report_details = ""
        self.row_actions = RowActions()
        self.search = Input()
        self.subject = Static(markup=False)

    @override
    def compose(self) -> ComposeResult:
        self.header = HeaderLine(RESOURCES.get(self.kind, ALL_RESOURCES), self.kind)
        yield self.header
        with Horizontal():
            self.matches = Matches(id="matches", markup=False)
            self.matches.preview_on_click = True
            yield self.matches
            self.actions = ChoiceList(id="resource-actions", classes="inline-actions", markup=False)
            self.actions.movement_label = "Actions"
            self.actions.display = False
            yield self.actions
            with Vertical(id="resource-preview"):
                self.status = StatusLine(id="status", markup=False)
                yield self.status
                self.body = Static(markup=False)
                self.picture = None
                with Document(id="details", can_focus=False) as self.details:
                    self.subject = Static(markup=False)
                    self.subject.display = False
                    yield self.subject
                    yield self.body
                    image_widget = app_of(self).image_widget
                    if image_widget is not None:
                        self.picture = image_widget(id="published-card")
                        self.picture.display = False
                        yield self.picture
        self.search = Input(id="query", select_on_focus=False, max_length=512)
        self.matches.search_field = self.search
        self.search.border_title = "Search"
        yield self.search
        self.action_filter = Input(
            placeholder="Type part of a command",
            id="action-filter",
            select_on_focus=False,
            max_length=512,
        )
        self.action_filter.display = False
        self.action_filter.border_title = "Filter"
        self.actions.search_field = self.action_filter
        yield self.action_filter
        self.row_actions = RowActions(id="row-actions")
        yield self.row_actions
        self.keys = KeyBar(id="keys")
        yield self.keys

    @override
    def on_mount(self) -> None:
        self.watch(self.details, "virtual_size", self.preview_keys, init=False)
        self.reload()

    @override
    def resumed(self, *, appearance_changed: bool) -> None:
        if not self.generation:
            return
        if self.source != app_of(self).session.source:
            self.remember()
            self.reload(position=app_of(self).session.positions[self.key])
            return
        if appearance_changed:
            selected = self.matches.highlighted
            self.matches = self.matches.set_options(map(self.option_for, self.filtered))
            self.matches.highlighted = selected
            require_scheduled(
                self.matches.call_after_refresh(self.matches.scroll_to_highlight),
                "refresh callback",
            )
            self.commands.clear()
        self.refresh_actions()

    def reload(self, *, position: tuple[str, int] | None = None) -> None:
        if self.generation and self.source == app_of(self).session.source:
            for kind in RESOURCES:
                key = (self.source, kind)
                if key in app_of(self).session.names:
                    del app_of(self).session.names[key]
            gems = app_of(self).gems
            if gems is not None:
                gems.invalidate()
        self.generation += 1
        self.show_results()
        self.rows.clear()
        self.loaded = False
        self.submitted = False
        self.reset_preview()
        self.matches = self.matches.clear_options()
        self.entries.clear()
        self.filtered.clear()
        self.failures.clear()
        self.source = app_of(self).session.source
        self.key = (self.source, self.kind)
        query, self.initial = position or app_of(self).session.positions.get(
            self.key, (self.search.value, 0)
        )
        self.initial_query = query
        self.before_search = 0
        self.last_query = query
        self.search.value = query
        self.search.placeholder = (
            "Find a bundled schema name"
            if self.kind == "table"
            else "Name or Metadata/… ID"
            if self.kind in {"gem", "item"}
            else "Name"
        )
        self.limited = self.kind == "all" and (not self.source.root or self.source.game == 1)
        self.index_progress = "Loading names…"
        self.update_scope()
        self.matches.border_title = "Results"
        self.search = self.search.focus()
        self.show_loading()
        require_scheduled(
            self.run_worker(self.load_names(self.generation), group="names", exclusive=True),
            "background worker",
        )

    async def read_resource(
        self,
        source: Source,
        kind: str,
        name: str,
        argv: tuple[str, ...],
        flush: asyncio.Event | None = None,
    ) -> tuple[Result, str | None]:
        gems = app_of(self).gems
        if gems is not None and (
            kind in {"unique", "table"} or (source.game == _POE2 and source.build)
        ):
            try:
                return await gems.read(source, name, kind=kind, flush=flush)
            except (OSError, ValueError, RuntimeError):
                # Broken transport only; normal validation errors are Result values.
                pass
        else:
            await coalesce(flush)
        return await app_of(self).runner(argv), None

    async def _cached_kind_entries(
        self, source: Source, kind: str, generation: int
    ) -> list[tuple[str, str]] | None:
        key = (source, kind)
        cache = app_of(self).session.names
        if key not in cache:
            try:
                names = await self._read_kind_names(source, kind, generation)
            except (ValueError, RuntimeError, OSError) as exc:
                if generation != self.generation:
                    return None
                self.failures.append(f"{RESOURCES[kind]}: {exc or 'Timed out'}")
                return []
            if names is None:
                return None
            cache[key] = names
        return [(kind, name) for name in cache[key]]

    async def _read_kind_names(
        self, source: Source, kind: str, generation: int
    ) -> list[str] | None:
        result, _ = await self.read_resource(source, kind, "", source.find(kind))
        if generation != self.generation:
            return None
        if result.returncode:
            raise ValueError(literal(result.stderr))
        names = parse_names(result.stdout, 4096, valid=is_local_label)
        gems = app_of(self).gems
        if kind == "unique" and gems is not None and gems.aliases is not None:
            app_of(self).session.aliases = gems.aliases
        elif kind == "unique":
            from PyPoE.wiki.poe2.uniques import UniquesParser

            parser = await asyncio.to_thread(UniquesParser, None)
            if generation != self.generation:
                return None
            app_of(self).session.aliases = parser.aliases
        return names

    async def load_names(self, generation: int) -> None:
        source = self.source
        kinds = list(RESOURCES) if self.kind == "all" else [self.kind]
        if self.limited:
            kinds = ["unique", "table"]
        groups: dict[str, list[tuple[str, str]]] = {}
        all_cached = all((source, k) in app_of(self).session.names for k in kinds)

        async def index(kind: str) -> None:
            entries = await self._cached_kind_entries(source, kind, generation)
            if entries is None:
                return
            groups[kind] = entries
            for entry in entries:
                self.rows[entry] = SearchOption(entry, mixed=self.kind == "all")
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

        await gather_tasks(*(index(kind) for kind in kinds))

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input is self.action_filter:
            if event.value == self.action_filter.value:
                self.refresh_actions()
        elif self.search.display and event.value == self.search.value:
            self.submitted = False
            if event.value != self.initial_query:
                self.initial = 0
            if event.value and not self.last_query:
                self.before_search = self.matches.highlighted or 0
            self.filter_names(0 if event.value else self.before_search)

    def _matching_names(self, raw: str) -> list[tuple[str, str]]:
        if not raw.strip():
            return self.entries.copy()
        if raw.startswith("Metadata/") and self.kind in {"gem", "item"}:
            return [(self.kind, raw)]
        groups: dict[str, list[str]] = {}
        for kind, name in self.entries:
            groups.setdefault(kind, []).append(name)
        ranks: dict[str, dict[str, int]] = {
            kind: search_ranks(
                names,
                raw,
                table=kind == "table",
                aliases=app_of(self).session.aliases if kind == "unique" else None,
            )
            for kind, names in groups.items()
        }
        # Preserve the identity of equal game rows. A renamed unique is
        # only one result however many of its aliases matched.
        found: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for entry in self.entries:
            kind, name = entry
            if name in ranks[kind] and entry not in seen:
                found.append(entry)
                if kind == "unique":
                    seen.add(entry)
        found.sort(key=lambda entry: ranks[entry[0]][entry[1]])
        return found

    def option_for(self, entry: tuple[str, str]) -> SearchOption:
        # Equal labels may occupy separate rows. Textual uses each Option's
        # identity for mouse clicks, so only reuse it for the original row.
        row = self.rows.get(entry)
        return row if row and row.entry is entry else SearchOption(entry, mixed=self.kind == "all")

    def filter_names(self, index: int, *, keep: tuple[str, str] | None = None) -> None:
        raw = self.last_query = self.search.value
        matches = self._matching_names(raw)
        if matches != self.filtered:
            self.filtered = matches
            if matches:
                self.matches = self.matches.set_options(map(self.option_for, matches))
            else:
                self.matches = self.matches.clear_options()
        if keep and keep in self.filtered:
            index = self.filtered.index(keep)
        else:
            keep = None
        count = len(self.filtered)
        self.matches.can_focus = bool(count)
        self.matches.border_title = (
            "1 match"
            if count == 1
            else f"{count:,} matches"
            if count
            else "No matches"
            if self.loaded
            else "Results"
        )
        self.update_scope()
        if count:
            index = min(index, count - 1)
            self.matches.highlighted = index
            if (raw.strip() and self.loaded) or keep:
                self.select_preview()
                self.preview_keys()
                return
        self.reset_preview()
        if not self.loaded:
            self.show_loading()
            return
        if count:
            self.show_status("Select a result to preview it.")
        else:
            self._show_empty_status(raw)
        self.preview_keys()

    def _show_empty_status(self, raw: str) -> None:
        if self.failures:
            self.show_status("Could not load names", "error")
            self.body.update(plain_text("\n".join(self.failures)))
        elif self.limited:
            self.show_status("Choose PoE 2 in Game data for gems and base items.")
        elif self.kind == "all" and raw.startswith("Metadata/"):
            self.show_status("Open Gems or Base items to search by ID.")
        elif not self.entries:
            self.show_status("Empty index · Check Game data", "warning")
        else:
            self.show_status("Try another name.")

    def update_scope(self) -> None:
        label = "PoE 2 · Included snapshot" if self.kind == "unique" else self.source.summary
        if self.failures and self.entries:
            missing = ", ".join(error.partition(":")[0] for error in self.failures)
            label = f"Unavailable: {missing} · {label}"
        elif self.limited:
            label = f"Unique items and tables only · {label}"
        self.header.context.update(plain_text(label))

    def show_loading(self) -> None:
        self.show_status(
            "Opening after names load…" if self.submitted else self.index_progress, "working"
        )
        self.preview_keys()

    def show_status(self, message: str, kind: str = "info") -> None:
        self.preview_message = message, kind
        self.update_title()

    def update_title(self) -> None:
        """The result row owns the name until it is hidden or truncated."""
        message, severity = self.preview_message
        title = Content("")
        self.subject.display = False
        option = self.matches.highlighted_option
        if self.current and isinstance(option, SearchOption):
            kind, _ = self.current
            row = option.prompt
            if isinstance(row, SearchRow) and (
                self.actions.display
                or cell_len(row.label) + 6 > self.matches.scrollable_content_region.width
            ):
                label = resource_label(kind, row.label)
                if label.cell_length + cell_len(message) + 6 <= self.status.content_size.width:
                    title = label + " · "
                else:
                    self.subject.update(label)
                    self.subject.display = True
        self.status.show(title + message, severity)

    def reset_preview(self, *, clear: bool = True) -> None:
        self.sequence += 1
        self.card_pending = None
        cancel_workers(self, "preview")
        cancel_workers(self, "published")
        self.show_local()
        self.current = None
        self.ready = False
        self.preview_failed = False
        self.table = None
        self.draft = self.diagnostics = self.report_details = self.review_warning = ""
        if clear:
            self.details = self.details.remove_class("wiki-card")
            self.body.update("")

    def on_option_list_option_highlighted(self, event: Matches.OptionHighlighted) -> None:
        if event.option is self.matches.highlighted_option and self.matches.has_focus:
            self.select_preview()
        elif event.option_list is self.actions:
            self.preview_keys()

    def action_browse(self) -> None:
        choices = self.actions if self.actions.display else self.matches
        if choices.option_count and not self.details.has_focus:
            self.submitted = False
            choices = choices.focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        stop_event(event)
        if not self.is_active or not event.input.display or event.value != event.input.value:
            return
        if event.input is self.action_filter:
            if self.actions.option_count:
                self.actions = self.actions.focus()
                self.actions.action_select()
        elif not self.loaded:
            self.submitted = True
            self.show_loading()
        elif self.filtered:
            self.open_preview()
        elif self.failures:
            self.retry()

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if app_of(self).session.source != self.source:
            return
        if self.actions.accepts(event):
            self.choose_action(event.option_id)
        elif self.matches.accepts(event):
            if self.loaded:
                self.open_preview()
            else:
                self.submitted = True
                self.show_loading()

    def show_results(self) -> None:
        self.matches.display = self.search.display = True
        self.actions.display = self.action_filter.display = False
        self.action_filter.value = ""
        self.actions.before_search = None
        self.actions = self.actions.clear_options()
        self.commands.clear()

    def open_preview(self) -> None:
        self.submitted = False
        self.select_preview(immediate=True)
        if not self.current:
            return
        self.matches.display = self.search.display = False
        self.actions.display = self.action_filter.display = True
        self.set_focus(self.actions)
        self.update_title()
        self.refresh_actions()

    def select_preview(self, *, immediate: bool = False) -> None:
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
        if immediate or (not typing and now - self.last_selection > _SELECTION_DELAY):
            self.flush.set()
        self.last_selection = now
        kind, name = entry
        try:
            argv = self.source.export(kind, name)
            self.diagnostics = shlex.join(("pypoe", *argv))
            gems = app_of(self).gems
            if gems is not None and (cached := gems.cached(self.source, kind, name)):
                self._display_preview(entry, *cached)
                return
        except (ValueError, RuntimeError, OSError) as exc:
            self._preview_error(exc)
            return
        self.body.update("")
        self.preview_keys()
        self.show_status("Loading preview…", "working")
        require_scheduled(
            self.run_worker(
                self.preview(self.sequence, entry, argv, self.flush),
                group="preview",
                exclusive=True,
            ),
            "background worker",
        )

    def _card_status(self, label: str = "Local draft") -> None:
        if self.review_warning:
            self.show_status(
                "Needs review · " + " · ".join(self.review_warning.splitlines()), "warning"
            )
        else:
            self.show_status(label)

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
        diagnostics = literal(result.stderr)
        self.diagnostics += "\n\n" + diagnostics
        if result.returncode:
            raise ValueError(diagnostics or f"CLI exit {result.returncode}")
        if not result.stdout.strip():
            raise ValueError("Empty preview.")
        if kind == "table":
            self.details = self.details.remove_class("wiki-card")
            if len(result.stdout) > LIMIT:
                raise ValueError(
                    "Over 64 KiB. No partial rows shown. See Actions → Technical details."
                )
            self.table = decode_table(name, result.stdout)
            self.row = 0
            self.render_row()
            self.ready = self.table.previewable
        else:
            if len(result.stdout) > LIMIT:
                raise ValueError(
                    "Over 64 KiB. No partial cards shown. See Actions → Technical details."
                )
            # Check holds before clipping terminal output; a full capture may be incomplete.
            if len(result.stderr) >= LIMIT:
                self.review_warning = "Export diagnostics truncated."
            else:
                warning = review_warning(result.stderr.decode(errors="replace"))
                self.review_warning = literal(warning.encode())
            self.draft = plain_text(result.stdout.decode().replace("\r\n", "\n"))
            card = render_infobox(kind, self.draft, selected_name=plain_text(name))
            self._card_status()
            self.details = self.details.add_class("wiki-card")
            self.body.update(card)
            self.ready = True
        self.details.scroll_home(animate=False, immediate=True)
        self.refresh_actions()
        if self.ready:
            self.auto_card()

    def _preview_error(self, exc: Exception) -> None:
        self.preview_failed = True
        reason = plain_text(str(exc).strip() or "Read timed out.")
        self.details = self.details.remove_class("wiki-card")
        self.show_status("Preview failed", "error")
        self.diagnostics += "\n" + reason if reason not in self.diagnostics else ""
        self.body.update(reason)
        self.details.scroll_home(animate=False, immediate=True)
        self.refresh_actions()

    def _preview_focus_hints(self, *, opened: bool) -> tuple[str, list[str]]:
        movement: list[str] = []
        primary = ""
        if opened:
            primary, move = self.actions.shortcuts()
            if move:
                movement.append(move)
        elif self.filtered:
            if self.loaded:
                primary = "Enter Actions"
            if self.matches.has_focus:
                if len(self.filtered) > 1:
                    movement.append("↑↓ Move")
                movement.append("/ Search")
            else:
                movement.append("↓ Results")
        elif self.loaded and self.failures:
            primary = "Enter Retry loading names"
        return primary, movement

    def _preview_key_state(self, *, opened: bool, field: Input) -> tuple[str, list[str], str]:
        scrollable = bool(self.details.max_scroll_y)
        self.details.can_focus = scrollable
        movement: list[str] = []
        primary = ""
        back = "Esc Clear" if field.value else "Esc Back"
        if self.details.has_focus:
            if scrollable:
                movement.append("↑↓ Scroll")
            movement.append("Tab Actions" if opened else "Tab Results")
            back = "Esc Back"
        elif self.submitted:
            back = "Esc Cancel"
        else:
            primary, hints = self._preview_focus_hints(opened=opened)
            movement.extend(hints)
        if scrollable and not self.details.has_focus:
            movement.append("Tab Preview")
        if self.table and len(self.table.rows) > 1 and not field.has_focus:
            movement.extend(("←→ Row", "Ctrl+←→ First/last"))
        return primary, movement, back

    def preview_keys(self) -> None:
        opened = self.actions.display
        field = self.action_filter if opened else self.search
        primary, movement, back = self._preview_key_state(opened=opened, field=field)
        hint = "  ".join((*movement, back, GLOBAL_KEYS))
        if primary != self.row_actions.content:
            self.row_actions.update(primary)
        if hint != self.keys.content:
            self.keys.update(hint)

    @property
    def preview_complete(self) -> bool:
        return self.current is not None and (
            self.ready or self.preview_failed or self.table is not None
        )

    def available_actions(self) -> Iterator[ResourceAction]:
        if not self.preview_complete:
            return
        if self.preview_failed:
            yield ResourceAction("preview", "Retry preview", self.retry_preview, "refresh")
        if self.ready:
            yield ResourceAction("save", "Save as…", self.action_save_new, "export")
        if self.draft:
            yield ResourceAction("draft", "View wikitext", self.action_draft, "draft")
            if self._can_check_artwork():
                yield ResourceAction(
                    "artwork",
                    app_of(self).session.artwork_action,
                    self.action_artwork,
                    "assets images icons",
                )
        if self.current and self.current[0] == "gem" and self.source.build:
            yield ResourceAction("report", "View gem JSON", self.action_report, "source")
        if self.wiki_title():
            yield ResourceAction("wiki", "Open wiki in browser…", self.action_wiki)
            if self.picture is not None:
                label = "Show local text" if self.picture.display else "Load online card…"
                yield ResourceAction("switch", label, self.action_toggle_card, "preview")
        if self.failures:
            yield ResourceAction("retry", "Retry loading names", self.retry, "reload refresh")
        yield ResourceAction(
            "info", "Technical details", self.action_diagnostics, "diagnostics source commands"
        )

    def refresh_actions(self) -> None:
        if self.actions.display:
            commands = [
                command
                for command in self.available_actions()
                if matches_query(self.action_filter.value, command.label, command.aliases)
            ]
            if commands != self.commands:
                self.commands = commands
                options = [
                    command_option(c.key, c.label, "external" if c.key == "wiki" else c.key)
                    for c in commands
                ]
                self.actions.populate(options, "Actions")
            if not commands:
                self.actions.border_title = (
                    "No matches"
                    if self.action_filter.value and self.preview_complete
                    else "Actions"
                )
        self.preview_keys()

    def choose_action(self, key: str | None) -> None:
        command = next((command for command in self.commands if command.key == key), None)
        if (
            command is None
            or app_of(self).write_task
            or self.search.value != self.last_query
            or not matches_query(self.action_filter.value, command.label, command.aliases)
            or command not in self.available_actions()
        ):
            return
        if self.action_filter.value:
            self.action_filter.value = ""
            self.actions.before_search = None
            self.refresh_actions()
        command.run()

    def retry_preview(self) -> None:
        if not self.preview_failed or app_of(self).session.source != self.source:
            return
        gems = app_of(self).gems
        if gems is not None:
            gems.invalidate()
        self.reset_preview()
        self.refresh_actions()
        self.select_preview(immediate=True)

    def retry(self) -> None:
        self.remember()
        self.reload()

    def show_local(self) -> None:
        if self.picture is not None:
            self.picture.display = False
            self.picture.image = None
        self.body.display = True

    def wiki_title(self) -> str | None:
        if app_of(self).session.offline or not self.current or not self.draft:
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
            app_of(self).confirm_browser(wiki_card.wiki_url(title))

    def action_toggle_card(self) -> None:
        title = self.wiki_title()
        if self.picture is None or not self.current or not title:
            return
        if self.picture.display:
            self.show_local()
            self.details.scroll_home(animate=False, immediate=True)
            self._card_status()
            self.refresh_actions()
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
        require_scheduled(
            self.run_worker(
                self.load_published(self.sequence, title, ask=ask, approved=approved),
                group="published",
                exclusive=True,
            ),
            "background worker",
        )

    def confirm_card(self, sequence: int, title: str) -> None:
        def load(approved: CallbackFlag | None) -> None:
            if (
                approved
                and self.is_active
                and sequence == self.sequence
                and title == self.wiki_title()
            ):
                require_scheduled(
                    self.run_worker(
                        self.load_published(sequence, title, approved=True),
                        group="published",
                        exclusive=True,
                    ),
                    "background worker",
                )

        require_scheduled(
            app_of(self).push_screen(
                Confirm(
                    "Load online card?",
                    f"{title}\n\nRead the article or download artwork and fonts from poe2wiki.net and cdn.poe2db.tw for this card. Assets may be cached locally.",
                    "Load this card",
                ),
                load,
            ),
            "screen change",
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
            or app_of(self).session.offline
        ):
            return
        kind, _ = self.current
        from PyPoE.wiki.poe2.article import article_fields

        fields = article_fields(self.draft) if kind == "gem" else {}
        illustrated = bool(
            fields.get("metadata_id", "").startswith("Metadata/") and fields.get("skill_id")
        )
        if illustrated:
            digest = hashlib.sha256(self.draft.encode()).hexdigest()
            key = f"gem-card-v6:{self.source.build}:{digest}:{self.icon_id}"
        else:
            key = f"published-card-v1:{title}"
        request = _CardRequest(
            illustrated=illustrated, fields=fields, key=key, ask=ask, approved=approved
        )
        try:
            pixels = await self._fetch_card(sequence, title, request)
            if pixels is not None:
                await self._display_card(sequence, title, illustrated=illustrated, pixels=pixels)
        except (ValueError, RuntimeError, OSError, ImportError) as exc:
            if sequence == self.sequence:
                self.show_local()
                self.show_status("Local draft · Card unavailable", "warning")
                self.diagnostics += "\n\nWiki: " + plain_text(str(exc) or "Timed out")

    async def _fetch_card(self, sequence: int, title: str, request: _CardRequest) -> bytes | None:
        cache = app_of(self).wiki_cards
        key = request.key
        if key not in cache:
            saved = await asyncio.to_thread(preview_cache.get, key, days=1)
            if saved and saved.startswith(b"\x89PNG"):
                if len(cache) >= _MAX_IMAGE_CACHE:
                    del cache[next(iter(cache))]
                cache[key] = saved
        if sequence != self.sequence or app_of(self).session.offline:
            return None
        if key not in cache:
            if not request.approved:
                if request.ask and self.is_active and self.actions.display:
                    self.confirm_card(sequence, title)
                return None
            png = await self._capture_card(
                illustrated=request.illustrated, fields=request.fields, title=title
            )
            await asyncio.to_thread(preview_cache.put, key, png)
            if len(cache) >= _MAX_IMAGE_CACHE:
                del cache[next(iter(cache))]
            cache[key] = png
        if sequence != self.sequence or app_of(self).session.offline:
            return None
        return cache[key]

    async def _capture_card(
        self, *, illustrated: bool, fields: dict[str, str], title: str
    ) -> bytes:
        self.show_status("Loading card…", "working")
        async with asyncio.timeout(30):
            if illustrated:
                from PyPoE.tui import gem_card

                icon_id = self.icon_id
                if icon_id is None:
                    request = self.source.gem_report(fields["metadata_id"])
                    result = await app_of(self).runner(request.argv)
                    icon_id = (
                        gem_card.icon_path(fields, result.stdout) if not result.returncode else ""
                    )
                return await gem_card.capture(fields, icon_id, app_of(self).renderer)
            return await wiki_card.capture(title)

    async def _display_card(
        self, sequence: int, title: str, *, illustrated: bool, pixels: bytes
    ) -> None:
        # With both axes auto, textual-image shrinks tall cards to the
        # viewport height. Preserve native width and scroll vertically.
        from PIL import Image

        with Image.open(io.BytesIO(pixels)) as image:
            cols = max(1, round(image.width / (2 if illustrated else 1) / app_of(self).cell_pixels))
        if illustrated and app_of(self).sixel_height:
            from PyPoE.tui.gem_card import sixel_image

            width = (
                min(cols, max(1, self.details.content_size.width - 1)) * app_of(self).cell_pixels
            )
            picture = await asyncio.to_thread(sixel_image, pixels, width, app_of(self).sixel_height)
            if sequence != self.sequence or app_of(self).session.offline:
                return
        else:
            picture = io.BytesIO(pixels)
        if self.picture is None:
            return
        self.picture.styles.width = cols
        self.picture.image = picture
        self.picture.display = True
        self.body.display = False
        self.details.scroll_home(animate=False, immediate=True)
        self._card_status(
            "Gem card" if illustrated else "Published card · Saves use the local draft"
        )
        self.refresh_actions()
        if illustrated:
            self.diagnostics += "\n\nLocal draft · PoE2DB artwork · PoE2Wiki Fontin fonts"
        else:
            self.diagnostics += "\n\nPublished page (not the export): " + wiki_card.wiki_url(title)

    def render_row(self) -> None:
        table = self.table
        if not table or not self.current:
            return
        if not table.rows:
            self.show_status("No rows", "warning")
            self.body.update("\n".join(table.columns))
            return
        if table.sample_total:
            label = f"Sample {self.row + 1}/{len(table.rows)} · {table.sample_total:,} total"
        else:
            label = f"Row {self.row + 1} of {len(table.rows)}"
        self.show_status(label)
        text = table.row_text(self.row)
        self.body.update(
            text if text is not None else "Row exceeds 64 KiB. See Actions → Technical details."
        )
        self.details.scroll_home(animate=False, immediate=True)

    def action_edge(self, last: CallbackFlag) -> None:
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
            if (self.source, kind) in app_of(self).session.names:
                try:
                    commands.append(shlex.join(("pypoe", *self.source.find(kind))))
                except (ValueError, RuntimeError, OSError) as exc:
                    commands.append(str(exc))
        commands.append(self.diagnostics)
        if self.report_details:
            commands.append(self.report_details)
        require_scheduled(
            app_of(self).push_screen(
                Readout("Technical details", plain_text("\n\n".join(commands)), kind="info")
            ),
            "screen change",
        )

    def action_report(self) -> None:
        if self.current and self.current[0] == "gem" and self.source.build:
            report = Report(self.source, self.current[1])
            sequence = self.sequence

            def remember(_: None) -> None:
                if self.sequence == sequence:
                    self.report_details = report.diagnostics

            require_scheduled(app_of(self).push_screen(report, remember), "screen change")

    def _can_check_artwork(self) -> bool:
        return (
            self.ready
            and bool(self.draft)
            and not self.review_warning
            and self.source.game == _POE2
            and bool(self.source.root and self.source.build)
            and not app_of(self).session.offline
        )

    def action_artwork(self) -> None:
        from PyPoE.tui.artwork import Artwork

        if self._can_check_artwork():
            require_scheduled(
                app_of(self).push_screen(
                    Artwork(
                        title=self.wiki_title() or "", draft=self.draft, build=self.source.build
                    )
                ),
                "screen change",
            )

    def action_draft(self) -> None:
        if self.draft:
            require_scheduled(
                app_of(self).push_screen(Readout("Wiki draft", self.draft, kind="draft")),
                "screen change",
            )

    def action_save_new(self) -> None:
        if not self.current or not self.ready or not self.is_active or self.submitted:
            return
        index = self.matches.highlighted
        if (
            index is None
            or self.current != self.filtered[index]
            or self.last_query != self.search.value
        ):
            return
        kind, name = self.current
        source = self.source
        info = "Included unique item database" if kind == "unique" else source.label
        if self.review_warning:
            info = f"Needs review: {self.review_warning}\n{info}"
        spec = SaveSpec(
            RESOURCES[kind],
            plain_text(f"{name}\n{info}"),
            "Export all rows." if kind == "table" else "Export the complete local wiki draft.",
            ".json" if kind == "table" else "",
            name.removesuffix(".dat")
            if kind == "table"
            else name.rsplit("/", 1)[-1]
            if name.startswith("Metadata/")
            else name,
        )

        selected = self.matches.highlighted_option

        def start(target: Path) -> None:
            if (
                not selected
                or self.matches.highlighted_option is not selected
                or self.current != (kind, name)
                or app_of(self).session.source != source
                or not self.ready
            ):
                raise ValueError("Selection changed. Preview it again.")
            app_of(self).start_save(dialog, target, source.export(kind, name, target))

        dialog = SaveNew(spec, start)
        require_scheduled(app_of(self).push_screen(dialog), "screen change")

    def on_resize(self) -> None:
        require_scheduled(self.call_after_refresh(self.update_title), "refresh callback")
        require_scheduled(self.call_after_refresh(self.preview_keys), "refresh callback")

    def on_descendant_focus(self) -> None:
        if self.matches.has_focus:
            self.submitted = False
            self.select_preview()
        self.preview_keys()

    def on_key(self, event: events.Key) -> None:
        if event.key not in {"tab", "shift+tab"}:
            return
        stop_event(event)
        prevent_event(event)
        if self.details.has_focus:
            self.focus_list()
        elif self.details.can_focus:
            self.details = self.details.focus()
        else:
            self.action_browse()

    def focus_list(self) -> None:
        choices = self.actions if self.actions.display else self.matches
        field = self.action_filter if self.actions.display else self.search
        focus_widget(choices if choices.option_count else field)

    def remember(self) -> None:
        app_of(self).session.positions[self.key] = (
            self.search.value,
            self.matches.highlighted or 0,
        )

    def action_back(self) -> None:
        if self.submitted:
            self.submitted = False
            self.show_loading()
        elif self.details.has_focus:
            self.focus_list()
        elif self.actions.display and self.action_filter.value:
            self.action_filter.value = ""
            self.actions = self.actions.focus()
        elif self.actions.display:
            self.show_results()
            self.matches = self.matches.focus()
            require_scheduled(
                self.matches.call_after_refresh(self.matches.scroll_to_highlight),
                "refresh callback",
            )
            require_scheduled(self.call_after_refresh(self.update_title), "refresh callback")
        elif self.search.value:
            self.search.value = ""
            self.search = self.search.focus()
        else:
            self.remember()
            require_scheduled(self.dismiss(), "screen dismissal")
