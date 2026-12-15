"""Exercise the task picker without giving it any execution capability."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace

import pytest

from PyPoE.tui.task_catalog import TASKS, Capability, Effect


def _display(pilot):
    return pilot.app.export_screenshot().replace("&#160;", " ")


@pytest.fixture
def browser(monkeypatch):
    pytest.importorskip("textual")

    from PyPoE.tui import runner, task_browser
    from PyPoE.tui.app import UniqueApp

    def unexpected(*args, **kwargs):
        pytest.fail("Browsing tasks must not build or run a command")

    class NoCommands:
        unique_find = unique_export = unexpected

    monkeypatch.setattr(runner, "run_cli", unexpected)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", unexpected)

    @asynccontextmanager
    async def open_browser(size=(80, 24), *, offers=None):
        state = task_browser.BrowserState()
        outcomes = []
        app = UniqueApp(NoCommands(), runner=unexpected)
        if offers is None:
            offers = {
                task_browser.TaskChoice(task.id, mode.id)
                for task in TASKS
                for mode in task.modes
                if mode.capability is Capability.NATIVE and mode.effect is Effect.LOCAL_READ
            }
        async with app.run_test(size=size) as pilot:
            screen = task_browser.TaskBrowser(state, available=offers)
            await app.push_screen(screen, outcomes.append)
            await pilot.pause()
            yield task_browser, pilot, screen, state, outcomes

    return open_browser


@pytest.mark.parametrize("size", [(80, 24), (40, 12)])
def test_keyboard_browsing_returns_one_view_request_only(browser, size):
    async def exercise():
        async with browser(size) as (ui, pilot, screen, state, outcomes):
            assert screen.search.has_focus
            assert screen.rows.option_count == len(TASKS)
            assert screen.rows.highlighted_option.id == "unique-find"
            assert "open here" in str(screen.heading.content)
            await pilot.press(*"unique", "down", "down", "enter")
            assert screen.modes.has_focus
            assert "pypoe help unique export" in _display(pilot)
            assert "Enter Open" in str(screen.row_actions.content)
            await pilot.press("down", "enter")
            assert not outcomes
            assert "Enter Open" not in str(screen.row_actions.content)
            assert state.highlighted == ui.TaskChoice("unique-export", "save")
            assert "preview" in str(screen.modes.highlighted_option.prompt)
            assert "review" in str(screen.note.content)
            await pilot.press("escape", "enter")
            assert screen.modes.highlighted_option.id == "save"
            await pilot.press("home", "enter")
            assert outcomes == [ui.TaskChoice("unique-export", "draft")]
            assert pilot.app.search_box.has_focus

            # Reopen from the host without rerunning the view or losing the filter.
            other = ui.TaskBrowser(state, available=set())
            await pilot.app.push_screen(other, outcomes.append)
            await pilot.pause()
            assert other.search.value == "unique"
            assert other.rows.highlighted_option.id == "unique-export"
            await pilot.press("enter", "enter", "enter")
            assert "No view in this session" in str(other.note.content)
            await pilot.press("escape", "escape")
            assert not other.search.value
            await pilot.press("escape")
            assert outcomes == [ui.TaskChoice("unique-export", "draft"), None]

    asyncio.run(exercise())


def test_refine_empty_result_resize_and_back_preserve_the_task(browser):
    async def exercise():
        async with browser() as (ui, pilot, screen, state, outcomes):
            await pilot.press("down", "end")
            assert state.highlighted == ui.TaskChoice("config-unset", "reset")
            for size in ((40, 12), (80, 24), (50, 16)):
                await pilot.resize_terminal(*size)
                await pilot.pause()
                assert "Reset a preference" in _display(pilot)
            screen.rows.scroll_home(animate=False)
            await pilot.pause()
            assert "Reset a preference" not in _display(pilot)
            await pilot.press("enter")
            assert screen.rows.has_focus and "Reset a preference" in _display(pilot)
            await pilot.press("slash", *"config")
            assert screen.rows.highlighted_option.id == "config-unset"
            screen.search.value = "no such [mode] --help"
            await pilot.pause()
            await pilot.press("enter", "down")
            assert screen.search.has_focus and not screen.rows.option_count
            assert "No matches" in _display(pilot)
            screen.search.value = ""
            await pilot.pause()
            assert screen.rows.highlighted_option.id == "config-unset"
            await pilot.press("enter")
            await pilot.resize_terminal(80, 24)
            await pilot.press("escape")
            assert screen.rows.has_focus and screen.rows.highlighted_option.id == "config-unset"
            assert not outcomes

    asyncio.run(exercise())


def test_exact_labels_rank_first_and_mode_matches_are_not_other_previews(browser):
    async def exercise():
        async with browser() as (_, pilot, screen, _, outcomes):
            for task in TASKS:
                screen.search.value = "   ".join(task.label.upper().split())
                await pilot.pause()
                assert screen.rows.options[0].id == task.id
                assert screen.rows.highlighted_option.id == task.id
            screen.search.value = "parquet"
            await pilot.pause()
            assert "0 open here" in str(screen.heading.content)
            await pilot.press("enter", "enter", "enter")
            assert screen.modes.option_count == 1
            assert screen.modes.highlighted_option.id == "parquet"
            assert "pypoe help table export" in _display(pilot)
            assert not outcomes

    asyncio.run(exercise())


def test_broad_registration_still_opens_only_enabled_local_views(browser):
    from PyPoE.tui.task_browser import TaskChoice, _can_open

    offers = {TaskChoice(task.id, mode.id) for task in TASKS for mode in task.modes}
    assert {
        (task.id, mode.id) for task in TASKS for mode in task.modes if _can_open(task, mode, offers)
    } == {
        ("unique-find", "bundled"),
        ("unique-export", "draft"),
        ("table-find", "schema"),
        ("table-export", "rows"),
        ("build-verify", "verify"),
        ("item-find", "search"),
        ("gem-find", "search"),
        ("gem-inspect", "print"),
    }


def test_no_effectful_mode_can_open_even_if_mislabeled_and_registered(browser, monkeypatch):
    from PyPoE.tui import task_browser as ui

    # Bad catalog metadata plus an overbroad host registration is still not authority.
    requested = {
        ("unique-export", "save"): "review",
        ("table-export", "save"): "review",
        ("config-set", "save"): "review",
        ("build-download", "download"): "offline",
        ("wiki-preview", "diff"): "offline",
        ("release-preview", "live"): "offline",
        ("wiki-apply", "publish"): "publishing",
        ("release-publish", "publish"): "publishing",
    }
    offers = {ui.TaskChoice(*pair) for pair in requested}
    tasks = {
        " ".join(task.route): replace(
            task,
            modes=(replace(mode, capability=Capability.NATIVE),),
        )
        for task in TASKS
        for mode in task.modes
        if (task.id, mode.id) in requested
    }
    monkeypatch.setattr(ui, "find_tasks", lambda query: (tasks[query],) if query else ())

    async def exercise():
        async with browser((40, 12), offers=offers) as (_, pilot, screen, _, outcomes):
            for query, task in tasks.items():
                screen.search.value = query
                await pilot.pause()
                await pilot.press("enter", "enter", "enter")
                assert not outcomes
                assert screen.modes.has_focus
                assert requested[task.id, task.modes[0].id] in str(screen.note.content)
                assert task.help_command in _display(pilot)
                assert "Enter Open" not in str(screen.row_actions.content)
                await pilot.press("escape", "slash")

    asyncio.run(exercise())


def test_stale_selection_replacement_and_revocation_never_dispatch(browser):
    from PyPoE.tui.task_browser import TaskChoice

    def selection(rows):
        return rows.OptionSelected(rows, rows.highlighted_option, rows.highlighted)

    async def exercise():
        offers = {TaskChoice("unique-find", "bundled"), TaskChoice("table-find", "schema")}
        async with browser(offers=offers) as (_, pilot, screen, state, outcomes):
            await pilot.press("down")
            stale_task = selection(screen.rows)
            await pilot.press("enter")
            stale_mode = selection(screen.modes)
            await pilot.press("escape", "slash", *"table")
            await pilot.press("down")
            screen.post_message(stale_task)
            await pilot.pause()
            assert screen.rows.has_focus
            await pilot.press("enter")
            screen.post_message(stale_mode)
            await pilot.pause()
            assert screen.modes.highlighted_option.id == "schema" and not outcomes

            # A late event from the exact same mode before Back is stale too.
            old = selection(screen.modes)
            await pilot.press("escape", "enter")
            screen.post_message(old)
            await pilot.pause()
            assert not outcomes
            offers.clear()
            await pilot.press("enter", "enter")
            assert not outcomes and "Enter Open" not in str(screen.row_actions.content)
            offers.add(TaskChoice("table-find", "schema"))
            await pilot.press("enter")
            assert not outcomes
            state.highlighted = None
            await pilot.press("enter")
            assert not outcomes
            await pilot.press("escape", "enter", "enter")
            assert outcomes == [TaskChoice("table-find", "schema")]

    asyncio.run(exercise())


def test_registration_alone_cannot_enable_pending_or_cli_only_reads(browser):
    from PyPoE.tui.task_browser import TaskChoice

    async def exercise():
        offers = {
            TaskChoice("config-get", "get"),
            TaskChoice("unique-find", "snapshot"),
            TaskChoice("gem-inspect", "article"),
        }
        async with browser(offers=offers) as (_, pilot, screen, _, outcomes):
            for query, note in (
                ("config get", "No form yet"),
                ("unique find", "CLI only"),
                ("gem inspect article", "CLI only"),
            ):
                screen.search.value = query
                await pilot.pause()
                await pilot.press("enter", "enter", "end", "enter")
                assert not outcomes
                assert note in str(screen.note.content)
                assert "Enter Open" not in str(screen.row_actions.content)
                await pilot.press("escape", "slash")

    asyncio.run(exercise())
