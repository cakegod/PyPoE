"""Host-side task choices move focus, never start jobs or infer a new source."""

import asyncio
import json

import pytest

from PyPoE.cli import contract
from PyPoE.tui.runner import Result


@pytest.fixture
def ui():
    pytest.importorskip("textual")
    from PyPoE.tui import app, tables, task_browser

    return app, tables, task_browser


def _visible(app):
    return app.export_screenshot().replace("&#160;", " ")


def _rows():
    return json.dumps(
        [
            {
                "filename": "ItemClasses.dat",
                "header": [{"rowid": 0, "name": "Id"}],
                "data": [["First"], ["Chosen"]],
            }
        ]
    ).encode()


@pytest.mark.parametrize("table", [False, True])
def test_picker_offers_only_this_source_and_reopens_the_same_work_without_dispatch(
    ui, table, tmp_path
):
    apps, tables, browser = ui
    calls = []

    async def run(argv, *, durable=False):
        assert not durable
        calls.append(argv)
        if argv[1] == "find":
            output = b"First.dat\nItemClasses.dat" if table else b"First\nWidowhail"
        else:
            output = _rows() if table else b"Chosen"
        return Result(0, output, b"")

    if table:
        app = tables.TableApp(contract, game=1, data_dir=tmp_path, language="French", runner=run)
        tasks = {
            browser.TaskChoice("table-find", "schema"),
            browser.TaskChoice("table-export", "rows"),
        }
        expected = [
            contract.table_find("q", game=1).argv,
            contract.table_export(
                "ItemClasses.dat",
                game=1,
                data_dir=tmp_path.resolve(),
                language="French",
                compact=True,
            ).argv,
        ]
    else:
        app = apps.UniqueApp(contract, run)
        tasks = {
            browser.TaskChoice("unique-find", "bundled"),
            browser.TaskChoice("unique-export", "draft"),
        }
        expected = [contract.unique_find("q").argv, contract.unique_export("Widowhail").argv]

    async def exercise():
        async with app.run_test(size=(80, 24)) as pilot:
            host = app.screen
            for size in ((80, 24), (50, 16), (40, 12)):
                await pilot.resize_terminal(*size)
                await pilot.pause()
                assert "Actions…" in _visible(app) and not app.details.max_scroll_y
                if not table:
                    assert "pypoe tui table --help" in _visible(app)
            await pilot.press("q", "tab", "enter", *"tasks", "enter")
            picker = app.screen
            assert isinstance(picker, browser.TaskBrowser)
            assert app._task_views.keys() == tasks | {
                browser.TaskChoice("build-verify", "verify"),
                browser.TaskChoice("item-find", "search"),
                browser.TaskChoice("gem-find", "search"),
                browser.TaskChoice("gem-inspect", "print"),
            }
            assert "6 open here" in _visible(app)
            assert picker.rows.highlighted_option.id == app.find_mode.task_id
            await pilot.press("f4", "ctrl+s", "f2", "f3")
            assert app.screen is picker
            picker.search.value = "unique find" if table else "table find"
            await pilot.pause()
            await pilot.press("enter", "enter")
            assert "No view in this session" in str(picker.note.content)
            assert app.screen is picker and not calls
            await pilot.press("escape", "slash")
            picker.search.value = "table" if table else "unique"
            await pilot.pause()
            await pilot.press("down", "down", "enter", "enter")
            assert app.screen is host and app.search_box.has_focus and app.search_box.value == "q"
            assert not calls

            await pilot.press("enter", "down")
            assert app.matches.highlighted == 1
            old = app.matches.OptionSelected(app.matches, app.matches.get_option_at_index(1), 1)
            await pilot.press("tab", "enter", *"tasks", "enter")
            assert app.screen.search.value == ("table" if table else "unique")
            assert app.screen.rows.highlighted_option.id == app.preview_mode.task_id
            app.post_message(old)
            await pilot.press("enter", "enter")
            assert app.matches.has_focus and app.matches.highlighted == 1
            assert calls == expected[:1]
            await pilot.press("enter", "right")
            original = app.body.content, app.replay.content, app.status.content
            assert "Chosen" in _visible(app)
            await pilot.press("enter", *"tasks", "enter")
            await pilot.resize_terminal(50, 16)
            await pilot.press("escape")
            assert not app.screen.search.value
            await pilot.press("escape")
            assert app.details.has_focus and "Chosen" in _visible(app)
            await pilot.press(
                "enter",
                *"tasks",
                "enter",
                *("table" if table else "unique"),
                "down",
                "home",
                "enter",
                "enter",
            )
            assert app.search_box.has_focus and app.search_box.value == "q"
            await pilot.press("tab", "enter", *"tasks", "enter", "down", "down", "enter", "enter")
            assert app.details.has_focus and app.matches.highlighted == 1
            assert (app.body.content, app.replay.content, app.status.content) == original
            assert calls == expected

    asyncio.run(exercise())


def test_revoked_or_late_task_callback_cannot_steal_a_new_picker(ui):
    apps, _, _ = ui
    opened = []
    app = apps.UniqueApp(contract)
    choice = app.find_mode
    app._task_views[choice] = lambda: opened.append(choice)

    async def exercise():
        async with app.run_test() as pilot:
            await pilot.press("tab", "enter", *"tasks", "enter", "enter")
            old = app.screen
            assert app._task_state.highlighted == choice
            del app._task_views[choice]
            await old.dismiss(choice)
            await pilot.pause()
            assert not opened
            app._task_views[choice] = lambda: opened.append(choice)
            await pilot.press("enter", *"tasks", "enter")
            current = app.screen
            app._open_task(old, choice)
            assert app._picker is current and not opened
            await pilot.press("enter", "enter")
            assert opened == [choice]
            app._open_task(current, choice)
            assert opened == [choice]

    asyncio.run(exercise())


def test_tasks_never_cover_a_job_readout_or_save_review(ui, tmp_path):
    _, tables, _ = ui
    release_search = asyncio.Event()
    release_save = asyncio.Event()
    calls = []

    async def run(argv, *, durable=False):
        calls.append(argv)
        if durable:
            await release_save.wait()
            return Result(1, b"", b"Source changed")
        await release_search.wait()
        return Result(0, b"ItemClasses.dat" if argv[1] == "find" else _rows(), b"Local message")

    app = tables.TableApp(contract, game=1, data_dir=tmp_path, language="French", runner=run)

    async def exercise():
        async with app.run_test(size=(50, 16)) as pilot:
            host = app.screen
            await pilot.press("enter", "f4")
            assert app.screen is host and "F4" not in _visible(app)
            release_search.set()
            await app.workers.wait_for_complete()
            await pilot.pause()
            await pilot.press("enter")
            for key in ("diag", "source"):
                await pilot.press("enter", *key, "enter")
                readout = app.screen
                assert readout is not host
                await pilot.press("f4")
                assert app.screen is readout
                await pilot.press("escape")
            await pilot.press("enter", "enter")
            dialog = app.screen
            await pilot.press("f4")
            assert app.screen is dialog and dialog.destination.has_focus
            dialog.destination.value = str(tmp_path / "new.json")
            await pilot.press("enter", "f4")
            assert app.screen is dialog and len(calls) == 2
            try:
                await pilot.press("down", "enter", "f4", "escape")
                assert app.screen is dialog and app._saving and not app._picker
            finally:
                release_save.set()
            if app._saving:
                await app._saving
            await pilot.pause()
            assert dialog.destination.has_focus and len(calls) == 3
            await pilot.press("escape", "enter", *"tasks", "enter")
            assert app.screen is app._picker and "All tasks" in _visible(app)

    asyncio.run(asyncio.wait_for(exercise(), timeout=12))


@pytest.mark.parametrize("table", [False, True])
def test_verify_requires_a_new_scope_and_returns_to_the_same_preview(ui, tmp_path, table):
    from PyPoE.tui.build_verify import BuildVerify

    apps, tables, _ = ui
    calls = []
    cancelled = asyncio.Event()
    parent = tmp_path / "Fábio's local cache"
    request = contract.build_verify(game=2, patch="1.2", cache_dir=parent, tables=("ItemClasses",))

    async def run(argv, *, durable=False):
        assert not durable
        calls.append(argv)
        if argv[:2] == ("build", "verify"):
            if table:
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    cancelled.set()
                    return Result(0, b"stale response", b"")
            return Result(0, b"selected tables verified: fixture", b"")
        if argv[1] == "find":
            output = b"ItemClasses.dat" if table else b"Widowhail"
        else:
            output = _rows() if table else b"Chosen"
        return Result(0, output, b"")

    app = (
        tables.TableApp(contract, game=1, data_dir=tmp_path, language="French", runner=run)
        if table
        else apps.UniqueApp(contract, run)
    )

    async def exercise():
        async with app.run_test(size=(50, 16)) as pilot:
            host = app.screen
            await pilot.press("q", "enter", "enter", "right")
            original = app.body.content, app.replay.content, app.status.content
            assert "Chosen" in _visible(app) and app.details.has_focus
            await pilot.press("enter", *"tasks", "enter")
            app.screen.search.value = "build verify"
            await pilot.pause()
            await pilot.press("enter", "enter")
            form = app.screen
            assert isinstance(form, BuildVerify) and form.game.has_focus
            assert not (form.game.value or form.patch.value or form.parent_dir.value)
            assert form.scope.pressed_index == -1 and len(calls) == 2
            await pilot.press("f4", "ctrl+s", "f2", "f3")
            assert app.screen is form
            await pilot.press("2", "enter", "1", ".", "2", "enter")
            form.parent_dir.value = str(parent)
            await pilot.press("enter", "space", "tab")
            form.tables.text = "ItemClasses"
            await pilot.press("tab", "enter", "f4")
            assert app.screen is form and "Selected tables only" in _visible(app)
            assert len(calls) == 2
            await pilot.press("enter", "f4", "ctrl+s", "left", "enter")
            assert app.screen is form and calls[2:] == [request.argv]
            await pilot.resize_terminal(40, 12)
            if table:
                assert any(
                    "Esc Cancel" in line.text for line in app.screen._compositor.render_strips()
                )
            else:
                assert "Selected tables verified" in _visible(app)
            await pilot.press("escape")
            assert cancelled.is_set() == table
            assert form.review_button.has_focus and "stale" not in str(form.text.content)
            await pilot.press("escape")
            assert app.screen is host and app.details.has_focus
            assert (app.body.content, app.replay.content, app.status.content) == original
            assert app.search_box.value == "q" and "Chosen" in _visible(app)
            assert calls[2:] == [request.argv] and not parent.exists()

    asyncio.run(exercise())


@pytest.mark.parametrize("route", ["item find", "gem inspect"])
def test_direct_discovery_never_inherits_a_table_or_runs_on_open(ui, tmp_path, route):
    from PyPoE.tui.local_discovery import LocalDiscovery

    _, tables, _ = ui
    calls = []

    async def run(argv, *, durable=False):
        assert not durable
        calls.append(argv)
        return Result(1, b"", b"Local read failed")

    app = tables.TableApp(contract, game=1, data_dir=tmp_path, language="French", runner=run)

    async def exercise():
        async with app.run_test(size=(40, 12)) as pilot:
            host = app.screen
            await pilot.press("q", "tab", "enter", *"tasks", "enter")
            picker = app.screen
            picker.search.value = route
            await pilot.pause()
            await pilot.press("enter", "enter")
            screen = app.screen
            assert isinstance(screen, LocalDiscovery) and screen.directory.has_focus
            assert not screen.directory.value and not isinstance(screen.language.value, str)
            assert not screen.term.value and not screen.patch.value
            await pilot.press("ctrl+s", "f3", "f4")
            assert app.screen is screen and not calls
            screen.directory.value = str(tmp_path / "other")
            screen.language.value = "English"
            screen.term.value = "Arc"
            if route == "gem inspect":
                screen.selector.focus()
                await pilot.press("space")
                factory = contract.gem_inspect
            else:
                factory = contract.item_find
            screen.review_button.press()
            await pilot.pause()
            assert not calls
            await pilot.press("enter", "enter", "f4")
            expected = factory("Arc", data_dir=tmp_path / "other", language="English")
            assert calls == [expected.argv] and screen.status.has_class("error")
            await pilot.press("escape", "escape")
            assert app.screen is host and app.task_hint.has_focus and app.search_box.value == "q"

    asyncio.run(exercise())
