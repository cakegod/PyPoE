"""Inspect one local table at a time without consulting saved settings."""

import json
from functools import partial
from pathlib import Path
from typing import NamedTuple, Protocol

from PyPoE.tui.app import Invocation, PreviewApp, Runner
from PyPoE.tui.readout import Readout, plain_text
from PyPoE.tui.runner import LIMIT, run_cli
from PyPoE.tui.save import SaveSpec
from PyPoE.tui.task_browser import TaskChoice


class TableCommands(Protocol):
    def table_find(self, query: str, /, *, game: int) -> Invocation: ...
    def table_export(
        self,
        name: str,
        /,
        *,
        game: int,
        data_dir: Path,
        language: str,
        compact: bool,
        output: Path | None = None,
    ) -> Invocation: ...


class Table(NamedTuple):
    columns: list[str]
    rows: list[list[str]]
    sample_total: int | None = None

    def row_text(self, index: int) -> str | None:
        """Formatting can expand compact JSON. Never show only part of a field."""
        fields = zip(self.columns, self.rows[index], strict=True)
        text = "\n".join(f"{key}: {value}" for key, value in fields)
        return text if len(text.encode()) <= LIMIT else None

    @property
    def previewable(self) -> bool:
        # Count the repeated labels once, not once per row. Refuse a whole-table
        # save even when the oversized row isn't the one currently on screen.
        labels = sum(len(key.encode()) + 3 for key in self.columns) - 1  # ': ' and line breaks
        return bool(self.rows) and all(
            labels + sum(len(value.encode()) for value in row) <= LIMIT for row in self.rows
        )


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate JSON key.")
    return fields


def _decode(name: str, data: bytes) -> Table:
    """Map the CLI's single-table JSON response to literal cells, never a partial row."""
    try:
        document = json.loads(data.decode(), object_pairs_hook=_object)
        if not isinstance(document, list) or len(document) != 1:
            raise ValueError
        table = document[0]
        if not isinstance(table, dict) or table.get("filename") != name:
            raise ValueError
        header, rows = table.get("header"), table.get("data")
        if not isinstance(header, list) or not header or not isinstance(rows, list):
            raise ValueError
        columns = []
        for index, field in enumerate(header):
            if (
                not isinstance(field, dict)
                or type(field.get("rowid")) is not int
                or field["rowid"] != index
            ):
                raise ValueError
            key = field.get("name")
            if not isinstance(key, str) or not key.strip() or not key.isprintable():
                raise ValueError
            columns.append(key)
        if any(not isinstance(row, list) or len(row) != len(columns) for row in rows):
            raise ValueError
        total = table.get("preview_total")
        if "preview_total" in table and (type(total) is not int or not 0 < len(rows) < total):
            raise ValueError
        encode = json.JSONEncoder(ensure_ascii=False, allow_nan=False).encode
        return Table(columns, [[plain_text(encode(value)) for value in row] for row in rows], total)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"Expected one complete JSON table for {name}.") from exc


class TableApp(PreviewApp):
    """Schema discovery is independent of which tables exist in this local build."""

    has_source = True
    find_mode = TaskChoice("table-find", "schema")
    preview_mode = TaskChoice("table-export", "rows")
    prompt = "Find a bundled schema name"
    kind = "Table"
    max_matches = 2048
    BINDINGS = [
        ("left", "row('previous')", "Previous row"),
        ("right", "row('next')", "Next row"),
        ("ctrl+left", "row('first')", "First row"),
        ("ctrl+right", "row('last')", "Last row"),
    ]

    def __init__(
        self,
        commands: TableCommands,
        *,
        game: int,
        data_dir: Path,
        language: str,
        runner: Runner = run_cli,
    ) -> None:
        # Pass the canonical directory to every child, not a mutable alias.
        selected = data_dir.expanduser().absolute()
        root = selected.resolve()
        if not all(value.isprintable() for value in (str(selected), str(root), language)):
            raise ValueError("Choose a local path and language without control characters.")

        def export(name: str, *, output: Path | None = None) -> Invocation:
            try:
                changed = selected.resolve() != root
            except RuntimeError:  # Python < 3.13 can raise this for a new symlink loop.
                changed = True
            if changed:
                raise ValueError(
                    "The data directory changed. Reopen the browser to select a source."
                )
            return commands.table_export(
                name, game=game, data_dir=root, language=language, compact=True, output=output
            )

        super().__init__(partial(commands.table_find, game=game), export, runner)
        self.heading = f"PoE {game} schema"
        self.pick = (
            "Some matches may be missing locally. "
            f"Preview up to {LIMIT // 1024} KiB of compact JSON. "
            "Enter opens Actions after preview."
        )
        self.intro = "Enter part of a name or leave blank for all.\n\n" + self.pick
        self._format = f"PoE {game} compact JSON"
        self._source_info = f"Requested language: {language}"
        if language != "English":
            self._source_info += "\nA missing translation may fall back to English."
        self._source_info += f"\nResolved directory: {root}"
        if selected != root:
            self._source_info += f"\nSelected path: {selected}"
        self._source = (
            "Search uses the bundled schema, not a scan of this directory. "
            "Preview reads local data only."
            f"\n\n{self._source_info}"
        )
        self._table: Table | None = None
        self._index = 0

    def action_source(self) -> None:
        if self._host_ready():
            self.push_screen(Readout("Local table source", self._source))

    def _preview_content(self, name: str, data: bytes) -> tuple[str, str]:
        self._table = None
        self._index = 0
        if len(data) > LIMIT:
            return (
                f"Over the {LIMIT // 1024} KiB preview limit · {name}",
                "No partial rows are shown. Use the command below to print the complete JSON.",
            )
        self._table = _decode(name, data)
        if not self._table.rows:
            fields = "\n".join(self._table.columns)
            return f"No rows · {name}", f"Columns:\n{fields}"
        return self._row_content(name, self._table)

    def _row_content(self, name: str, table: Table) -> tuple[str, str]:
        title = f"Row {self._index + 1} of {len(table.rows)} · {name}"
        text = table.row_text(self._index)
        if text is None:
            return (
                f"Row {self._index + 1} exceeds {LIMIT // 1024} KiB when formatted",
                "No partial fields are shown. Use the command below to print the complete JSON.",
            )
        return title, text

    def _save_spec(self, name: str) -> SaveSpec | None:
        if not self._table or not self._table.previewable:
            return None
        return SaveSpec(
            self._format,
            f"Table: {name}\n{self._source_info}",
            "Export all rows again from local data.",
            required_suffix=".json",
            name=name.removesuffix(".dat"),
        )

    def _preview_keys(self) -> str:
        rows = "←→ Row  Ctrl+←→ First/last  " if self._table and len(self._table.rows) > 1 else ""
        return f"{rows}↑↓ Scroll\nEnter Actions  Esc Back"

    def action_row(self, target: str) -> None:
        table = self._table
        if not (
            self._preview
            and self._host_ready()
            and self.details.has_focus
            and self.replay.content
            and table
            and table.rows
        ):
            return
        index = {
            "previous": self._index - 1,
            "next": self._index + 1,
            "first": 0,
            "last": len(table.rows) - 1,
        }[target]
        if index != self._index and 0 <= index < len(table.rows):
            self._index = index
            title, text = self._row_content(self._preview, table)
            self.status.update(title)
            self.body.update(text)
            self.details.scroll_home(animate=False)
