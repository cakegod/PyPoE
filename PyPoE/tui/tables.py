"""Inspect one local table at a time without consulting saved settings."""

import json
from functools import partial
from pathlib import Path
from typing import NamedTuple, Protocol

from PyPoE.tui.app import Invocation, PreviewApp, Readout, Runner, plain_text
from PyPoE.tui.runner import LIMIT, run_cli


class TableCommands(Protocol):
    def table_find(self, query: str, /, *, game: int) -> Invocation: ...
    def table_export(
        self, name: str, /, *, game: int, data_dir: Path, language: str, compact: bool
    ) -> Invocation: ...


class Table(NamedTuple):
    columns: list[str]
    rows: list[list[str]]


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
        return Table(
            columns,
            [
                [json.dumps(value, ensure_ascii=False, allow_nan=False) for value in row]
                for row in rows
            ],
        )
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"Expected one complete JSON table for {name}.") from exc


class TableApp(PreviewApp):
    """Schema discovery is independent of which tables exist in this local build."""

    prompt = "Find a bundled schema name"
    kind = "Table"
    max_matches = 2048
    BINDINGS = [
        ("f3", "source", "Source"),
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
        # The child runs from the installed package, not the caller's directory.
        root = data_dir.expanduser().absolute()
        if not str(root).isprintable() or not language.isprintable():
            raise ValueError("Choose a local path and language without control characters.")
        super().__init__(
            partial(commands.table_find, game=game),
            partial(
                commands.table_export, game=game, data_dir=root, language=language, compact=True
            ),
            runner,
        )
        self.heading = f"PoE {game} schema · Read only · F3 Source"
        self.pick = (
            "Schema matches may be missing locally. "
            f"Preview one local table up to {LIMIT // 1024} KiB of compact JSON."
        )
        self.intro = "Enter part of a name or leave blank for all.\n\n" + self.pick
        self._source = (
            "Search uses the bundled schema, not a scan of this directory. "
            "Preview reads local data only."
            f"\n\nLanguage: {language}\nDirectory: {root}"
        )
        self._table: Table | None = None
        self._index = 0

    def action_source(self) -> None:
        if not self._job:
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
        fields = zip(table.columns, table.rows[self._index], strict=True)
        text = "\n".join(f"{key}: {value}" for key, value in fields)
        # Formatting can expand compact JSON. Never display only part of a field.
        if len(text.encode(errors="backslashreplace")) > LIMIT:
            return (
                f"Row {self._index + 1} exceeds {LIMIT // 1024} KiB when formatted",
                "No partial fields are shown. Use the command below to print the complete JSON.",
            )
        return title, plain_text(text)

    def _preview_keys(self) -> str:
        if self._table and len(self._table.rows) > 1:
            return "←→ Row  Ctrl+←→ First/last  ↑↓ Scroll\nEnd Commands  Esc Back"
        return super()._preview_keys()

    def action_row(self, target: str) -> None:
        table = self._table
        if not (
            self._preview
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
