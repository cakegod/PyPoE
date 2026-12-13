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

    def table_export(self, name, *, game, data_dir, language, compact):
        assert isinstance(data_dir, Path) and data_dir.is_absolute()
        assert compact is True
        return Request(("rows-test", str(game), str(data_dir), language, name))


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
            await pilot.press("f2")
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
    expanded = _response([[None]]).replace(b"null", b"[" + b"1e15," * 5000 + b"0]")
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
            assert "F3" in app.export_screenshot()
            await pilot.press("f3")
            assert (
                "French" in app.export_screenshot()
                and "SourceMarker" not in app.export_screenshot()
            )
            await pilot.press("end")
            await pilot.wait_for_scheduled_animations()
            assert "SourceMarker" in app.export_screenshot()
            await pilot.press("escape")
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
                await pilot.press("escape", "enter", "right")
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
