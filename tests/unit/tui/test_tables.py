"""Local table browse, selection and row navigation, independent of CLI spellings."""

import asyncio
import json
from io import StringIO
from pathlib import Path

import pytest

from PyPoE.game.formats.identity import Language
from PyPoE.game.schemas import load
from PyPoE.table_export.json import JsonOptions, write_tables
from PyPoE.table_export.plan import ExportPlan, iter_dat_files
from PyPoE.tui.runner import LIMIT, Result

TABLE = "ItemClasses.dat"


@pytest.fixture
def ui():
    pytest.importorskip("textual")
    from PyPoE.tui import preview

    return preview


def _response(rows, **changes):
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
def test_incomplete_or_misaligned_json_is_not_a_preview(ui, payload):
    with pytest.raises(ValueError, match="complete JSON table"):
        ui._decode(TABLE, payload)


def test_list_columns_keep_their_positions_even_if_labels_repeat(ui):
    header = [{"name": "Id", "rowid": i} for i in range(2)]
    table = ui._decode(TABLE, _response([[5, 6]], header=header))
    assert table.columns == ["Id", "Id"] and table.rows == [["5", "6"]]


def test_displayed_unicode_cell_round_trips_as_json(ui):
    value = "Épée\u00a0e\u0301\u202f\ufffd\u202e"
    text = ui._decode(TABLE, _response([[value]])).row_text(0)
    assert "Épée" in text and r"\u00a0" in text and r"\u202f" in text
    assert json.loads(text.removeprefix("Id: ")) == value


def test_table_save_counts_formatted_labels_and_utf8_bytes_at_the_limit(ui):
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


def test_table_cells_keep_json_literals_and_escape_nonprinting_text(ui):
    rows = [[[False, None, "Épée"]], [{"x": "a\u202fb"}], ["[red]\n"]]
    table = ui._decode(TABLE, _response(rows))
    assert table.row_text(0) == 'Id: [false, null, "Épée"]'
    assert table.row_text(1) == r'Id: {"x": "a\u202fb"}'
    assert table.row_text(2) == r'Id: "[red]\n"'


def test_preview_reader_reuses_filesystem_without_resolving_foreign_keys(monkeypatch):
    from types import SimpleNamespace

    from PyPoE.game.storage.filesystem import FileSystem
    from PyPoE.tui import gem_reader

    root = Path(__file__).resolve().parents[2] / "fixtures" / "minimal_data"
    context = SimpleNamespace(
        base_path=str(root),
        file_system=FileSystem(root_path=str(root)),
        language="English",
        specification=load(),
    )
    expected = StringIO()
    plan = ExportPlan.select(context.specification, [TABLE], Language("English"))
    write_tables(expected.write, iter_dat_files(plan, root), JsonOptions(compact=True))
    assert gem_reader._table_preview(context, TABLE) == expected.getvalue() + "\n"
    monkeypatch.setattr(gem_reader, "LIMIT", 256)
    with pytest.raises(ValueError, match="No partial rows"):
        gem_reader._table_preview(context, TABLE)


def test_table_sample_preserves_whole_rows_and_exact_limit(ui):
    from PyPoE.table_export.json import preview_table

    root = Path(__file__).resolve().parents[2] / "fixtures" / "minimal_data"
    plan = ExportPlan.select(load(), [TABLE], Language("English"))
    (loaded,) = iter_dat_files(plan, root)
    complete = preview_table(loaded, limit=LIMIT).encode()
    full = ui._decode(TABLE, complete)
    assert full.sample_total is None
    assert preview_table(loaded, limit=len(complete)).encode() == complete
    for limit in (len(complete) - 1, len(complete) // 2):
        data = preview_table(loaded, limit=limit).encode()
        assert len(data) <= limit
        sample = ui._decode(TABLE, data)
        assert 0 < len(sample.rows) < sample.sample_total == len(full.rows)
        assert (sample.columns, sample.rows) == (full.columns, full.rows[: len(sample.rows)])
    for invalid in (None, True, 0, 1, "8"):
        with pytest.raises(ValueError, match="complete JSON table"):
            ui._decode(TABLE, _response([[1]], preview_total=invalid))


def test_retry_preview_preserves_filter_and_exports_the_full_table(ui, tmp_path):
    from PyPoE.tui.browser import Browser
    from PyPoE.tui.save import SaveNew
    from PyPoE.tui.session import Session, Source
    from PyPoE.tui.shell import Shell

    from . import highlighted

    calls = []
    output = tmp_path / "complete.json"

    async def run(argv, *, durable=False):
        calls.append((argv, durable))
        if "find" in argv:
            return Result(0, b"AnotherItem.dat\nItemClasses.dat\n", b"")
        if durable:
            output.write_bytes(_response([[1], [2], [3]]))
            return Result(0, b"", b"")
        if TABLE not in argv or calls.count((argv, durable)) == 1:
            return Result(1, b"", b"Missing data")
        return Result(0, _response([[1]], preview_total=3), b"")

    async def exercise():
        session = Session(offline=True)
        session.source = Source(2, tmp_path, "1.0.0.2.8")
        app = Shell(session=session, runner=run, initial="table")
        async with app.run_test(size=(102, 30)) as pilot:
            await app.workers.wait_for_complete()
            await pilot.press(*"item", "down", "down", "enter")
            browser = app.screen
            await app.workers.wait_for_complete()
            assert isinstance(browser, Browser)
            assert browser.preview_failed and not browser.ready
            assert highlighted(browser.actions).id == "preview"
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert browser.search.value == "item" and browser.current == ("table", TABLE)
            assert browser.ready and "Sample 1/1" in str(browser.status.content)
            assert browser.actions.has_focus
            assert "Save as…" in str(highlighted(browser.actions).prompt)
            await pilot.press("enter")
            assert isinstance(app.screen, SaveNew)
            assert "all rows" in app.screen.spec.effect
            app.screen.destination.value = str(output)
            await pilot.press("enter", "down", "enter")
            assert calls[-1] == (session.source.export("table", TABLE, output), True)
            assert len(ui._decode(TABLE, output.read_bytes()).rows) == 3

    asyncio.run(exercise())
