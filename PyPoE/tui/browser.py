"""One incremental browser for local resources and the bundled snapshot."""

from __future__ import annotations

import asyncio
import re
import shlex
from typing import TYPE_CHECKING

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import Input, Static
from textual.widgets.option_list import Option

from PyPoE.support.names import is_local_label
from PyPoE.tui.app import Matches, Readout, _literal, _names, plain_text
from PyPoE.tui.local_discovery import _inspect
from PyPoE.tui.runner import LIMIT, REPORT_LIMIT
from PyPoE.tui.save import SaveNew, SaveSpec
from PyPoE.tui.session import RESOURCES, Source
from PyPoE.tui.tables import Table, _decode

if TYPE_CHECKING:
    from PyPoE.tui.shell import Shell


def overview(text: str) -> str:
    """Display ordinary Item fields; never reconstruct an export from this summary."""
    lines = []
    start = 0
    for key, value in re.findall(r"^[ \t]*\|(\w+) *= *(.+)$", text, re.M):
        if key in {"metadata_id", "gem_format", "skill_id", "gem_effect_id", "active_skill_name"}:
            continue
        value = re.sub(r"\[\[(?:[^]|]*\|)?([^]]+)\]\]", r"\1", value).replace("<br>", "\n")
        if key == "name":
            lines.append(f"\n{value}\n")
            start = len(lines)
        elif key == "gem_description":
            lines.insert(start, value + "\n")
        else:
            label = key.removesuffix("_id").replace("_", " ").capitalize()
            lines.append(f"{label}: {value}")
    return "\n".join(lines).strip() or text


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
        self.title_bar = Static("Reading gem source…", id="source", markup=False)
        yield self.title_bar
        self.text = Static(markup=False)
        self.panel = VerticalScroll(self.text, id="messages")
        yield self.panel
        yield Static("←→ Page  ↑↓ Scroll  Esc Back", id="keys")

    def on_mount(self) -> None:
        self.run_worker(self.load_report)

    async def load_report(self) -> None:
        command = ""
        try:
            request = self.source.gem_report(self.name_value)
            command = shlex.join(("pypoe", *request.argv))
            result = await self.app.runner(request.argv)
            if result.returncode:
                raise ValueError(_literal(result.stderr))
            _inspect(
                result.stdout,
                request,
                self.name_value if self.name_value.startswith("Metadata/") else None,
                limit=REPORT_LIMIT,
            )
            text = plain_text(result.stdout.decode())
            self.pages = [text[i : i + 12000] for i in range(0, len(text), 12000)]
            self.pages.append(command + "\n\n" + _literal(result.stderr))
            self.action_page(0)
            self.panel.focus()
        except (ValueError, RuntimeError, OSError) as exc:
            self.title_bar.update("Gem source unavailable")
            self.text.update(f"{exc or 'Timed out'}\n\n{command}")

    def action_page(self, delta: int) -> None:
        if 0 <= self.index + delta < len(self.pages):
            self.index += delta
            self.title_bar.update(
                f"Gem source · JSON · {self.index + 1}/{len(self.pages)} · Command on last page"
            )
            self.text.update(self.pages[self.index])
            self.panel.scroll_home(animate=False)


class Browser(Screen[None]):
    app: Shell
    AUTO_FOCUS = "#query"
    BINDINGS = [
        ("escape", "back", "Back"),
        ("down", "move(1)", "Next"),
        ("up", "move(-1)", "Previous"),
        ("slash", "search", "Search"),
        ("f2", "diagnostics", "Diagnostics"),
        ("f5", "draft", "Wiki draft"),
        ("f6", "report", "Gem source"),
        ("ctrl+s", "save_new", "Save"),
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
        self.diagnostics = ""
        self.failures: list[str] = []
        self.sequence = 0
        self.ready = False
        self.loaded = False

    def compose(self) -> ComposeResult:
        self.heading = Static(id="source", markup=False)
        yield self.heading
        self.search = Input(
            placeholder="Search by name", id="query", select_on_focus=False, max_length=512
        )
        yield self.search
        self.status = Static(id="status", markup=False)
        yield self.status
        with Horizontal():
            self.matches = Matches(id="matches", markup=False)
            yield self.matches
            self.body = Static(markup=False)
            self.details = VerticalScroll(self.body, id="details")
            yield self.details
        self.keys = Static(id="keys")
        yield self.keys

    def on_mount(self) -> None:
        self.reload()

    def reload(self) -> None:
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
        self.search.value = query
        label = "PoE 2 · Bundled snapshot" if self.kind == "unique" else self.source.summary
        self.heading.update(
            plain_text(f"PyPoE / {RESOURCES.get(self.kind, 'All resources')} · {label}")
        )
        self.search.placeholder = (
            "Find a bundled schema name"
            if self.kind == "table"
            else "Search by name or Metadata/… ID"
            if self.kind in ("gem", "item")
            else "Search by name"
        )
        self.status.update("Loading names…")
        self.search.focus()
        self.layout_panes()
        self.run_worker(self.load_names, group="names", exclusive=True)

    async def load_names(self) -> None:
        source = self.source
        kinds = list(RESOURCES) if self.kind == "all" else [self.kind]
        if self.kind == "all":
            kinds = (
                ["unique", "table"]
                if source.game == 1
                else [k for k in kinds if source.root or k in ("unique", "table")]
            )

        async def load(kind: str) -> list[tuple[str, str]]:
            key = (source, kind)
            cache = self.app.session.names
            try:
                if key not in cache:
                    argv = source.find(kind)
                    result = await self.app.runner(argv)
                    if result.returncode:
                        raise ValueError(_literal(result.stderr))
                    cache[key] = _names(result.stdout, 4096, valid=is_local_label)
                    if kind == "unique":
                        # The CLI lists canonical names only for an empty query.
                        from PyPoE.wiki.poe2.uniques import UniquesParser

                        self.app.session.aliases = UniquesParser(None).aliases
                return [(kind, n) for n in cache[key]]
            except (ValueError, RuntimeError, OSError) as exc:
                self.failures.append(f"{RESOURCES[kind]}: {exc or 'Timed out'}")
                return []

        groups = await asyncio.gather(*(load(k) for k in kinds))
        self.entries = [entry for group in groups for entry in group]
        self.loaded = True
        self.filter_names(self.initial)
        if self.submitted and self.filtered:
            self.open_preview()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input is self.search and event.value == self.search.value:
            self.submitted = False
            if self.loaded:
                self.filter_names(0)

    def filter_names(self, index: int) -> None:
        self.reset_preview()
        raw = self.search.value
        needle = raw.casefold().strip()
        self.filtered = [entry for entry in self.entries if needle in entry[1].casefold()]
        if needle and self.kind in ("unique", "all"):
            targets = {
                target
                for alias, target in self.app.session.aliases.items()
                if needle in alias.casefold()
            }
            self.filtered.extend(
                e
                for e in self.entries
                if e[0] == "unique" and e[1] in targets and e not in self.filtered
            )
        if not self.filtered and needle:
            compact = re.sub(r"[\W_]", "", needle)
            if compact:
                self.filtered = [
                    e for e in self.entries if compact in re.sub(r"[\W_]", "", e[1].casefold())
                ]
        if raw.startswith("Metadata/") and self.kind in ("gem", "item"):
            self.filtered = [(self.kind, raw)]
        if needle:
            self.filtered.sort(key=lambda e: e[1].casefold() != needle)
        self.matches.set_options(
            [
                Option(
                    (RESOURCES[k] + " · " if self.kind == "all" else "")
                    + plain_text(n.replace("\\", "\\\\"))
                )
                for k, n in self.filtered
            ]
        )
        count = len(self.filtered)
        status = f"{count} match" if count == 1 else f"{count} matches" if count else "No matches"
        if self.failures:
            status += " · Some names unavailable (F2)"
        self.count_label = status
        self.status.update(status)
        if count:
            self.matches.highlighted = min(index, count - 1)
            self.matches.call_after_refresh(self.matches.scroll_to_highlight)
            self.body.update("Select a result to preview it.")
            if needle:
                self.select_preview()
        else:
            self.body.update("\n".join(self.failures) or "Try a different search.")

    def reset_preview(self) -> None:
        self.sequence += 1
        self.workers.cancel_group(self, "preview")
        self.current = None
        self.ready = False
        self.table = None
        self.draft = self.diagnostics = ""
        self.body.update("")
        self.keys.update("↑↓ Browse  Enter Details  F2 Source  F3 Game Data  F4 Menu  Esc Back")

    def on_option_list_option_highlighted(self, event: Matches.OptionHighlighted) -> None:
        if event.option is self.matches.highlighted_option and self.matches.has_focus:
            self.select_preview()

    def action_move(self, delta: int) -> None:
        if not self.filtered or self.details.has_focus:
            return
        self.matches.focus()
        if delta < 0:
            self.matches.action_cursor_up()
        self.select_preview()

    def action_search(self) -> None:
        self.search.focus()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input is self.search:
            if not self.loaded:
                self.submitted = True
            elif self.filtered:
                self.open_preview()

    def on_option_list_option_selected(self, event: Matches.OptionSelected) -> None:
        if self.is_active and event.option is self.matches.highlighted_option:
            self.open_preview()

    def open_preview(self) -> None:
        self.details.display = True
        self.details.focus()
        self.select_preview(immediate=True)

    def select_preview(self, immediate: bool = False) -> None:
        index = self.matches.highlighted
        if index is None or index >= len(self.filtered):
            return
        entry = self.filtered[index]
        if self.current == entry:
            return
        self.reset_preview()
        self.current = entry
        self.status.update(f"{self.count_label} · Loading {plain_text(entry[1])}…")
        self.run_worker(
            self.preview(self.sequence, entry, immediate), group="preview", exclusive=True
        )

    async def preview(self, sequence: int, entry: tuple[str, str], immediate: bool) -> None:
        kind, name = entry
        try:
            if not immediate:
                await asyncio.sleep(0.25)
            argv = self.source.export(kind, name)
            self.diagnostics = shlex.join(("pypoe", *argv))
            result = await self.app.runner(argv)
            if sequence != self.sequence:
                return
            self.diagnostics += "\n\n" + _literal(result.stderr)
            if result.returncode:
                raise ValueError(_literal(result.stderr) or f"CLI exit {result.returncode}")
            if not result.stdout.strip():
                raise ValueError("Empty preview.")
            if kind == "table":
                if len(result.stdout) > LIMIT:
                    raise ValueError(
                        "Over 64 KiB. No partial rows shown. F2 for the export command."
                    )
                self.table = _decode(name, result.stdout)
                self.row = 0
                self.render_row()
                self.ready = self.table.previewable
            else:
                self.draft = _literal(result.stdout)
                self.status.update(f"{self.count_label} · Draft: {plain_text(name)}")
                self.body.update(overview(self.draft))
                self.ready = True
            self.details.scroll_home(animate=False)
        except (ValueError, RuntimeError, OSError) as exc:
            if sequence != self.sequence:
                return
            self.status.update(f"{self.count_label} · No preview")
            self.body.update(plain_text(str(exc) or "Read timed out. F2 for command."))
        extra = "←→ Row  " if self.table else "F5 Wiki  " if self.draft else ""
        if kind == "gem" and self.source.build:
            extra += "F6 JSON  "
        if self.ready:
            extra += "Ctrl+S Export  "
        self.keys.update(extra + "F2 Source  F3 Data  F4 Menu  Esc Back")

    def render_row(self) -> None:
        table = self.table
        if not table or not self.current:
            return
        name = self.current[1]
        if not table.rows:
            self.status.update(f"No rows · {name}")
            self.body.update("\n".join(table.columns))
            return
        self.status.update(f"Row {self.row + 1} of {len(table.rows)} · {name}")
        text = "\n".join(
            f"{k}: {v}" for k, v in zip(table.columns, table.rows[self.row], strict=True)
        )
        self.body.update(
            text if len(text.encode()) <= LIMIT else "Row exceeds 64 KiB. F2 for command."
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
            "Bundled PoE 2 snapshot"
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

    def action_draft(self) -> None:
        if self.draft:
            self.app.push_screen(Readout("Wiki draft", self.draft))

    def action_save_new(self) -> None:
        if not self.current or not self.ready or not self.is_active:
            return
        kind, name = self.current
        source = self.source
        info = "Bundled snapshot" if kind == "unique" else source.label
        spec = SaveSpec(
            RESOURCES[kind],
            plain_text(f"{name}\n{info}"),
            "Export all rows again."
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
        self.set_class(event.size.height < 18, "short")
        self.set_class(event.size.width < 68, "narrow")
        self.layout_panes()

    def on_descendant_focus(self) -> None:
        self.layout_panes()

    def layout_panes(self) -> None:
        narrow = self.has_class("narrow")
        self.matches.display = not narrow or not self.details.has_focus
        self.details.display = not narrow or self.details.has_focus

    def remember(self) -> None:
        self.app.session.positions[self.key] = (self.search.value, self.matches.highlighted or 0)

    def action_back(self) -> None:
        if self.details.has_focus:
            self.matches.display = True
            self.matches.focus()
        else:
            self.remember()
            self.dismiss()
