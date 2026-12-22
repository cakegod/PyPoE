"""Local table browse, selection and row navigation, independent of CLI spellings."""

import asyncio
import json
from io import StringIO
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from pypoe.game.formats.identity import Language
from pypoe.game.schemas import load
from pypoe.table_export.json import JsonOptions, write_tables
from pypoe.table_export.plan import ExportPlan, iter_dat_files
from pypoe.tui.runner import LIMIT, Result
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Callable


pytest.importorskip("textual")
from pypoe.tui import preview as ui
from pypoe.tui.calls import write_bytes

from . import attr, screen_of, wait_workers

TABLE = "ItemClasses.dat"


_EXPECTED_ROWS = 3


def _response(rows: object, **changes: object) -> bytes:
    table = {"filename": TABLE, "header": [{"rowid": 0, "name": "Id"}], "data": rows}
    return json.dumps([table | changes]).encode()


@pytest.mark.parametrize(
    "payload",
    [
        b"{",
        b"[]",
        b"\xff",
        _response([["ok"], []]),
        _response([["ok"]]).replace(b'"data":', b'"data": [], "data":'),
        _response([["ok"]]).replace(b'"rowid":', b'"rowid": 1, "rowid":'),
        _response({"not": "an array"}),
        _response([[1]], header=[{"name": "Id", "rowid": 1}]),
        _response([[1]], header=[{"name": "Id", "rowid": False}]),
        _response([[float("inf")]]),
        _response([["a"]])[:-1] + b",{}]",
    ],
)
@pytest.mark.shared_native
def test_incomplete_or_misaligned_json_is_not_a_preview(
    native: Native | None, payload: bytes
) -> None:
    with pytest.raises(ValueError, match="complete JSON table"):
        assert ui.decode_table(TABLE, payload).columns
    if native is not None:
        assert "complete JSON table" in native.reject("terminal.table", TABLE, payload)


@pytest.mark.shared_native
def test_list_columns_keep_their_positions_even_if_labels_repeat(native: Native | None) -> None:
    header = [{"name": "Id", "rowid": i} for i in range(2)]
    table = ui.decode_table(TABLE, _response([[5, 6]], header=header))
    assert table.columns == ["Id", "Id"]
    assert table.rows == [["5", "6"]]
    if native is not None:
        assert native("terminal.table", TABLE, _response([[5, 6]], header=header)) == [
            table.columns,
            table.rows,
            None,
        ]


@pytest.mark.shared_native
def test_displayed_unicode_cell_round_trips_as_json(native: Native | None) -> None:
    value = "Épée\u00a0e\u0301\u202f\ufffd\u202e"
    display = ui.decode_table(TABLE, _response([[value]])).row_text(0)
    assert display is not None
    assert "Épée" in display
    assert r"\u00a0" in display
    assert r"\u202f" in display
    assert json.loads(display.removeprefix("Id: ")) == value
    if native is not None:
        assert native("terminal.row", TABLE, _response([[value]]), 0) == display


@pytest.mark.shared_native
def test_table_save_counts_formatted_labels_and_utf8_bytes_at_the_limit(
    native: Native | None,
) -> None:
    # Repeating the header for each row must neither clip nor miscount a multibyte label.
    labels = ["Épée", "Last"]
    size = len("Épée: \nLast: ".encode())
    exact = ["x" * (LIMIT - size), ""]
    too_large = [exact[0], "1"]
    assert ui.Table(labels, [exact]).previewable
    table = ui.Table(labels, [exact, too_large])
    assert not table.previewable
    assert table.row_text(0) == f"Épée: {exact[0]}\nLast: "
    assert table.row_text(1) is None
    if native is not None:
        assert native("terminal.previewable", labels, [exact], LIMIT) == [True, [table.row_text(0)]]
        assert native("terminal.previewable", labels, [exact, too_large], LIMIT) == [
            False,
            [table.row_text(0), None],
        ]


@pytest.mark.shared_native
def test_table_cells_keep_json_literals_and_escape_nonprinting_text(native: Native | None) -> None:
    rows = [[[False, None, "Épée"]], [{"x": "a\u202fb"}], ["[red]\n"]]
    table = ui.decode_table(TABLE, _response(rows))
    assert table.row_text(0) == 'Id: [false, null, "Épée"]'
    assert table.row_text(1) == r'Id: {"x": "a\u202fb"}'
    assert table.row_text(2) == r'Id: "[red]\n"'
    scalars = ui.decode_table(TABLE, _response([[True], [-7], [1.0], [None]]))
    assert scalars.rows == [["true"], ["-7"], ["1.0"], ["null"]]
    if native is not None:
        for i in range(len(rows)):
            assert native("terminal.row", TABLE, _response(rows), i) == table.row_text(i)
        assert native("terminal.table", TABLE, _response([[True], [-7], [1.0], [None]])) == [
            scalars.columns,
            scalars.rows,
            None,
        ]


@pytest.mark.shared_native
def test_preview_reader_reuses_filesystem_without_resolving_foreign_keys(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pypoe.export.context import DataContext
    from pypoe.tui import gem_reader

    root = Path(__file__).resolve().parents[2] / "fixtures" / "minimal_data"
    context = DataContext(str(root), Language("English"), game=1)
    expected = StringIO()
    plan = ExportPlan.select(context.specification, [TABLE], Language("English"))
    assert write_tables(expected.write, iter_dat_files(plan, root), JsonOptions(compact=True))
    table_preview = cast(
        "Callable[[DataContext, str], str]",
        attr(gem_reader, "_table_preview"),
    )
    assert table_preview(context, TABLE) == expected.getvalue() + "\n"
    monkeypatch.setattr(gem_reader, "LIMIT", 256)
    with pytest.raises(ValueError, match="No partial rows"):
        assert table_preview(context, TABLE)
    if native is not None:
        assert native("terminal.sample", str(root), TABLE, LIMIT) == expected.getvalue() + "\n"
        assert "No partial rows" in native.reject("terminal.sample", str(root), TABLE, 256)


@pytest.mark.shared_native
def test_table_sample_preserves_whole_rows_and_exact_limit(native: Native | None) -> None:
    from pypoe.table_export.json import preview_table

    root = Path(__file__).resolve().parents[2] / "fixtures" / "minimal_data"
    plan = ExportPlan.select(load(), [TABLE], Language("English"))
    (loaded,) = iter_dat_files(plan, root)
    complete = preview_table(loaded, limit=LIMIT).encode()
    full = ui.decode_table(TABLE, complete)
    assert full.sample_total is None
    assert preview_table(loaded, limit=len(complete)).encode() == complete
    for limit in (len(complete) - 1, len(complete) // 2):
        data = preview_table(loaded, limit=limit).encode()
        assert len(data) <= limit
        sample = ui.decode_table(TABLE, data)
        assert sample.sample_total is not None
        assert 0 < len(sample.rows) < sample.sample_total == len(full.rows)
        assert (sample.columns, sample.rows) == (full.columns, full.rows[: len(sample.rows)])
    for invalid in (None, True, 0, 1, "8"):
        with pytest.raises(ValueError, match="complete JSON table"):
            assert ui.decode_table(TABLE, _response([[1]], preview_total=invalid)).columns
    if native is not None:
        for size in (len(complete), len(complete) - 1, len(complete) // 2):
            assert native("terminal.sample", str(root), TABLE, size).rstrip("\n") == preview_table(
                loaded, limit=size
            ).rstrip("\n")
        for bad in (None, True, 0, 1, "8"):
            assert "complete JSON table" in native.reject(
                "terminal.table", TABLE, _response([[1]], preview_total=bad)
            )


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_retry_preview_preserves_filter_and_exports_the_full_table(tmp_path: Path) -> None:
    from pypoe.tui.browser import Browser
    from pypoe.tui.save import SaveNew
    from pypoe.tui.session import Session, Source
    from pypoe.tui.shell import Shell

    from . import highlighted

    calls: list[tuple[tuple[str, ...], bool]] = []
    output = tmp_path / "complete.json"

    async def run(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        calls.append((argv, durable))
        if "find" in argv:
            return Result(0, b"AnotherItem.dat\nItemClasses.dat\n", b"")
        if durable:
            write_bytes(output, _response([[1], [2], [3]]))
            return Result(0, b"", b"")
        if TABLE not in argv or calls.count((argv, durable)) == 1:
            return Result(1, b"", b"Missing data")
        return Result(0, _response([[1]], preview_total=3), b"")

    session = Session(offline=True)
    session.source = Source(2, tmp_path, "1.0.0.2.8")
    app = Shell(session=session, runner=run, initial="table")
    async with app.run_test(size=(102, 30)) as pilot:
        await wait_workers(app)
        await pilot.press(*"item", "down", "down", "enter")
        browser = app.screen
        await wait_workers(app)
        assert isinstance(browser, Browser)
        assert browser.preview_failed
        assert not browser.ready
        assert highlighted(browser.actions).id == "preview"
        await pilot.press("enter")
        await wait_workers(app)
        await pilot.pause()
        assert browser.search.value == "item"
        assert browser.current == ("table", TABLE)
        assert browser.ready
        assert "Sample 1/1" in str(browser.status.content)
        assert browser.actions.has_focus
        assert "Save as…" in str(highlighted(browser.actions).prompt)
        await pilot.press("enter")
        save = screen_of(app.screen, SaveNew)
        assert "all rows" in save.spec.effect
        save.destination.value = str(output)
        await pilot.press("enter", "down", "enter")
        assert calls[-1] == (session.source.export("table", TABLE, output), True)
        assert len(ui.decode_table(TABLE, output.read_bytes()).rows) == _EXPECTED_ROWS
