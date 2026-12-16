"""Local table browse, selection and row navigation, independent of CLI spellings."""

import asyncio
import json
import shlex
from io import StringIO
from pathlib import Path
from shutil import copytree
from typing import NamedTuple

import pytest

from PyPoE.game.formats.identity import Language
from PyPoE.game.schemas import load
from PyPoE.table_export.json import JsonOptions, write_tables
from PyPoE.table_export.plan import ExportPlan, iter_dat_files
from PyPoE.tui.runner import LIMIT, Result

TABLE = "ItemClasses.dat"


class Request(NamedTuple):
    argv: tuple[str, ...]


class Commands:
    def table_find(self, query, *, game):
        return Request(("schema-test", str(game), query))

    def table_export(self, name, *, game, data_dir, language, compact, output=None):
        assert isinstance(data_dir, Path) and data_dir.is_absolute()
        assert compact is True
        args = (str(game), str(data_dir), language, name)
        if output is not None:
            return Request(("save-test", *args, str(output)))
        return Request(("rows-test", *args))


@pytest.fixture
def ui():
    pytest.importorskip("textual")
    from PyPoE.tui import tables

    return tables


@pytest.mark.parametrize("size", [(80, 24), (50, 16)])
def test_browse_real_fixture_rows_without_rerunning(ui, tmp_path, monkeypatch, size):
    monkeypatch.chdir(tmp_path)
    root = Path("Fábio's local data")
    copytree(Path(__file__).resolve().parents[2] / "fixtures" / "minimal_data", root)
    output = StringIO()
    plan = ExportPlan.select(load(), [TABLE], Language("English"))
    write_tables(output.write, iter_dat_files(plan, root), JsonOptions(compact=True))
    data = output.getvalue().encode()
    assert 16384 < len(data) < LIMIT  # Decode before clipping the displayed text.
    calls = []

    async def run(argv):
        calls.append(argv)
        if argv[0] == "schema-test":
            return Result(0, b"Another.dat\nItemClasses.dat\n", b"Schema warning")
        return Result(0, data, b"Local warning")

    app = ui.TableApp(Commands(), game=1, data_dir=root, language="English", runner=run)

    async def exercise():
        async with app.run_test(size=size) as pilot:
            assert "missing" in app.export_screenshot()
            await pilot.press("q", "left", "a")
            assert app.search_box.value == "aq"
            assert not calls
            await pilot.press("enter", "down")
            assert calls == [("schema-test", "1", "aq")]
            assert app.matches.has_focus
            await pilot.press("enter")
            assert calls[-1] == ("rows-test", "1", str(root.absolute()), "English", TABLE)
            assert app.details.has_focus and "LifeFlask" in app.export_screenshot()
            await pilot.press("left", "right")
            assert "ManaFlask" in app.export_screenshot()
            await pilot.press("end", "ctrl+right", "right")
            await pilot.wait_for_scheduled_animations()
            assert "Row 105 of 105" in str(app.status.content)
            assert "VisualBowArrow" in app.export_screenshot()
            await pilot.resize_terminal(40, 12)
            await pilot.press("enter", *"diag", "enter")
            assert "Local" in app.export_screenshot()
            await pilot.press("left", "escape")
            assert "VisualBowArrow" in app.export_screenshot()
            await pilot.press("ctrl+left")
            assert "LifeFlask" in app.export_screenshot()
            lines = str(app.replay.content).splitlines()
            command = lines[lines.index("Matching install on PATH:") + 1]
            assert shlex.split(command) == ["pypoe", *calls[-1]]
            await pilot.press("escape")
            assert app.matches.has_focus and app.matches.highlighted == 1
            assert "Schema warning" in str(app.diagnostics.content)
            assert not app.replay.content and len(calls) == 2

    asyncio.run(exercise())


def _response(rows, **changes):
    table = {"filename": TABLE, "header": [{"rowid": 0, "name": "Id"}], "data": rows}
    return json.dumps([table | changes]).encode()


def test_large_schema_and_non_previewable_tables_never_reuse_previous_rows(ui, tmp_path):
    names = [f"Other{i}.dat" for i in range(1397)] + [TABLE]
    expanded = _response([["Small"], [None]]).replace(b"null", b"[" + b"1e15," * 5000 + b"0]")
    assert len(expanded) < LIMIT
    script = iter(
        [
            Result(0, "\n".join(names).encode(), b""),
            Result(0, _response([["[red]First\x1b"], ["Last"]]), b""),
            Result(1, b"partial", b"No local file"),
            Result(0, _response([["Wrong"]], filename="Other.dat"), b""),
            Result(0, b"x" * (LIMIT + 1), b""),
            Result(0, expanded, b""),
            Result(0, _response([]), b""),
        ]
    )
    calls = []

    async def run(argv):
        calls.append(argv)
        return next(script)

    source = tmp_path / ("directory name/" * 32) / "nested SourceMarker"
    app = ui.TableApp(Commands(), game=2, data_dir=source, language="French", runner=run)

    async def exercise():
        async with app.run_test(size=(50, 16)) as pilot:
            await pilot.press("enter", "end")
            assert TABLE in app.export_screenshot()
            assert "Actions" in app.export_screenshot()
            await pilot.press("tab", "enter", *"source", "enter")
            assert (
                "French" in app.export_screenshot()
                and "SourceMarker" not in app.export_screenshot()
            )
            await pilot.press("end")
            await pilot.wait_for_scheduled_animations()
            assert "SourceMarker" in app.export_screenshot()
            await pilot.press("escape")
            assert app.task_hint.has_focus
            await pilot.press("shift+tab")
            assert app.matches.has_focus and TABLE in app.export_screenshot()
            assert calls == [("schema-test", "2", "")]
            await pilot.press("enter")
            assert calls[-1] == ("rows-test", "2", str(source), "French", TABLE)
            assert r"[red]First\u001b" in str(app.body.content)
            await pilot.press("right")
            assert "Last" in app.export_screenshot()
            for expected, error in (
                ("No local file", True),
                ("complete JSON", True),
                ("No partial rows", False),
                ("No partial fields", False),
                ("Columns:", False),
            ):
                await pilot.press("escape", "enter", "ctrl+s")
                assert app.screen is app.details.screen and "Ctrl+S" not in str(app.keys.content)
                # The small first row must not enable Save when another row can't be displayed.
                if expected == "No partial fields":
                    assert "Small" in app.export_screenshot()
                await pilot.press("right", "ctrl+s")
                assert app.screen is app.details.screen
                assert expected in str(app.body.content)
                assert "Last" not in app.export_screenshot()
                assert app.status.has_class("error") is error
                assert bool(app.replay.content) is not error
            assert "No rows" in str(app.status.content)
            assert len(calls) == 7

    asyncio.run(exercise())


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


@pytest.mark.parametrize(("size", "nbytes"), [((80, 24), 16501), ((50, 16), LIMIT)])
def test_large_complete_row_keeps_its_last_field_and_replay(ui, tmp_path, size, nbytes):
    header = [{"name": "FirstField", "rowid": 0}, {"name": "LastField", "rowid": 1}]
    row = _response([["X", "TailValue"]], header=header)
    payload = row.replace(b"X", b"x" * (nbytes - len(row) + 1))
    assert len(payload) == nbytes

    async def run(argv):
        return Result(0, TABLE.encode() if argv[0] == "schema-test" else payload, b"")

    app = ui.TableApp(Commands(), game=1, data_dir=tmp_path, language="English", runner=run)

    async def exercise():
        async with app.run_test(size=size) as pilot:
            await pilot.press("enter", "enter")
            assert "FirstField" in app.export_screenshot()
            await pilot.press("end")
            await pilot.wait_for_scheduled_animations()
            assert "rows-test" in app.export_screenshot()
            for _ in range(8):
                if "LastField" in app.export_screenshot():
                    break
                await pilot.press("pageup")
                await pilot.wait_for_scheduled_animations()
            assert "LastField" in app.export_screenshot() and "TailValue" in app.export_screenshot()

    asyncio.run(exercise())


def test_displayed_unicode_cell_round_trips_as_json(ui, tmp_path):
    app = ui.TableApp(Commands(), game=1, data_dir=tmp_path, language="French")
    value = "Épée\u00a0e\u0301\u202f\ufffd\u202e"
    _, text = app._preview_content(TABLE, _response([[value]]))
    assert "Épée" in text and r"\u00a0" in text and r"\u202f" in text
    assert json.loads(text.removeprefix("Id: ")) == value


def test_table_save_review_is_explicit_and_never_switches_row_or_selection(ui, tmp_path):
    source = tmp_path / "Fábio's local data"
    target = tmp_path / "output.json"
    calls = []

    async def run(argv, *, durable=False):
        calls.append((argv, durable))
        if durable:
            return Result(1, b"", b"Source not found")
        if argv[0] == "schema-test":
            return Result(0, b"Another.dat\nItemClasses.dat\n", b"")
        return Result(0, _response([["First"], ["Chosen"]]), b"LocalNote")

    app = ui.TableApp(Commands(), game=2, data_dir=source, language="French", runner=run)

    async def exercise():
        async with app.run_test(size=(50, 16)) as pilot:
            await pilot.press("q", "enter", "down", "enter", "right")
            assert "Chosen" in app.export_screenshot() and "Actions" in app.export_screenshot()
            await pilot.press("enter", *"diag", "enter")
            assert "LocalNote" in app.export_screenshot()
            await pilot.press("escape", "enter", "enter")
            dialog = app.screen
            dialog.destination.value = "not-a-table.parquet"
            await pilot.press("enter", "ctrl+s")
            assert dialog.destination.has_focus and ".json" in app.export_screenshot()
            dialog.destination.value = str(target)
            await pilot.press("enter", "left", "f3")
            assert len(calls) == 2 and app.screen is dialog and not target.exists()
            assert "French" in app.export_screenshot() and "JSON" in app.export_screenshot()
            assert str(source) in str(dialog.text.content) and TABLE in str(dialog.text.content)
            await pilot.resize_terminal(40, 12)
            await pilot.press("pagedown")
            await pilot.wait_for_scheduled_animations()
            assert dialog.confirmation.highlighted_option.id == "cancel"
            assert dialog.messages.scroll_y > 0
            await pilot.press("tab", "end")
            await pilot.wait_for_scheduled_animations()
            assert "Changes" in app.export_screenshot()
            assert dialog.confirmation.scrollable_content_region.height == 2
            await pilot.press("tab", "down", "enter")
            assert "Source" in app.export_screenshot() and dialog.destination.has_focus
            assert calls[-1] == (
                ("save-test", "2", str(source), "French", TABLE, str(target)),
                True,
            )
            await pilot.press("enter")
            app.matches.highlighted = 0
            await pilot.press("down", "enter")
            assert "selection changed" in str(dialog.text.content) and len(calls) == 3
            app.matches.highlighted = 1
            await pilot.press("escape")
            assert app.details.has_focus and app.search_box.value == "q"
            assert "Chosen" in app.export_screenshot() and not list(tmp_path.iterdir())

    asyncio.run(exercise())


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
