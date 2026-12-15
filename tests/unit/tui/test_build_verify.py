"""Build verification is a read-only, scoped request, never a repair shortcut."""

import asyncio
import shlex
from contextlib import asynccontextmanager

import pytest

from PyPoE.cli import contract
from PyPoE.tui.runner import Result, run_cli


class Script:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []

    async def __call__(self, argv, *, durable=False):
        assert not durable
        self.calls.append(argv)
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def form():
    pytest.importorskip("textual")
    from PyPoE.tui.app import UniqueApp
    from PyPoE.tui.build_verify import BuildVerify

    @asynccontextmanager
    async def start(runner, *, size=(80, 24)):
        host = Script()
        app = UniqueApp(contract, runner=host)
        async with app.run_test(size=size) as pilot:
            screen = BuildVerify(runner=runner)
            await app.push_screen(screen)
            await pilot.pause()
            yield pilot, screen
        assert not host.calls

    return start


async def _fill(pilot, screen, parent):
    await pilot.press("2", "enter", "1", ".", "2", "enter")
    screen.parent_dir.value = str(parent)
    await pilot.press("enter")
    assert screen.scope.has_focus and screen.scope.pressed_index == -1


@pytest.mark.parametrize("size", [(80, 24), (40, 12)])
def test_review_selected_tables_then_explicitly_choose_whole_build(
    form, monkeypatch, tmp_path, size
):
    monkeypatch.chdir(tmp_path)
    parent = "[Cache] that's local · Café"
    runner = Script(
        Result(0, b"selected tables verified: fixture", b"Warning [red]\x1b[2J"),
        Result(0, b"cache complete: fixture (3 files)", b""),
    )

    async def exercise():
        async with form(runner, size=size) as (pilot, screen):
            await _fill(pilot, screen, parent)
            await pilot.press("space", "tab")
            assert screen.tables.has_focus
            await pilot.press(*"ItemClasses", "enter", *"--force")
            assert not runner.calls
            await pilot.press("tab", "enter")
            assert not runner.calls and screen.details.has_focus
            assert "Selected tables only" in str(screen.status.content)
            review = str(screen.text.content)
            assert "No downloads or repairs" in review
            assert str(tmp_path / parent / "1.2") in review
            assert "local manifest" in review and "does not prove authenticity" in review
            other = (40, 12) if size == (80, 24) else (80, 24)
            await pilot.resize_terminal(*other)
            assert screen.details.has_focus and screen.text.content == review
            request = contract.build_verify(
                game=2, patch="1.2", cache_dir=parent, tables=("ItemClasses", "--force")
            )
            assert shlex.split(review.splitlines()[-1]) == ["pypoe", *request.argv]
            await pilot.press("enter", "enter")
            assert runner.calls == [request.argv]
            assert screen.status.content == "Selected tables verified"
            assert "cache complete" not in str(screen.text.content)
            assert r"Warning [red]\u001b[2J" in str(screen.text.content)

            await pilot.press("escape")
            assert screen.review_button.has_focus
            await pilot.press("shift+tab")
            assert screen.tables.has_focus
            screen.scope.focus()
            await pilot.press("right", "space")
            pilot.app.screen.review_button.press()
            await pilot.pause()
            assert "Whole build" in str(screen.status.content)
            assert "ItemClasses" not in str(screen.text.content)
            whole = contract.build_verify(game=2, patch="1.2", cache_dir=parent)
            await pilot.press("enter")
            assert runner.calls == [request.argv, whole.argv]
            assert screen.status.content == "Build cache checked"
            await pilot.press("escape", "escape")
            assert pilot.app.search_box.has_focus

    asyncio.run(exercise())


def test_no_defaults_no_network_shares_and_no_silent_widening(form):
    runner = Script()

    async def exercise():
        async with form(runner) as (pilot, screen):
            pilot.app.screen.review_button.press()
            await pilot.pause()
            assert "game" in str(screen.status.content)
            await _fill(pilot, screen, ".")
            pilot.app.screen.review_button.press()
            await pilot.pause()
            assert "Choose selected" in str(screen.status.content)
            screen.scope.focus()
            await pilot.press("space")
            pilot.app.screen.review_button.press()
            await pilot.pause()
            assert "at least one" in str(screen.status.content)
            for value in ("", "Stats\n\nWords", "Stats\n \nWords", "Stats\x1b[2J", "X" * 8193):
                screen.tables.text = value
                pilot.app.screen.review_button.press()
                await pilot.pause()
                assert screen.form.display and screen.status.has_class("error")
            screen.tables.text = "Words"
            for value in (
                "",
                "   ",
                "https://example.invalid",
                r"https:\\example.invalid",
                "//host/share",
                r"\\host\share",
            ):
                screen.parent_dir.value = value
                pilot.app.screen.review_button.press()
                await pilot.pause()
                assert screen.form.display and screen.status.has_class("error")
            screen.parent_dir.value = "."
            for value in ("latest", "", "1.2 --force"):
                screen.patch.value = value
                pilot.app.screen.review_button.press()
                await pilot.pause()
                assert screen.form.display and screen.status.has_class("error")
            assert not runner.calls

    asyncio.run(exercise())


def test_input_change_invalidates_review_and_empty_reports_are_not_success(form):
    runner = Script(Result(0, b"", b"empty response"), TimeoutError(), OSError("no process"))

    async def exercise():
        async with form(runner) as (pilot, screen):
            await _fill(pilot, screen, "cache")
            await pilot.press("right", "space")
            for changed in ("1.3", "2 --force"):
                pilot.app.screen.review_button.press()
                await pilot.pause()
                screen.patch.value = changed
                await pilot.press("enter")
                assert not runner.calls and screen.form.display and screen.scope.has_focus
                assert "changed" in str(screen.status.content)
                screen.patch.value = "1.2"
            for expected in ("empty response", "No conclusion", "no process"):
                pilot.app.screen.review_button.press()
                await pilot.pause()
                await pilot.press("enter")
                assert screen.status.has_class("error") and expected in str(screen.text.content)
                assert "pypoe build verify --offline" in str(screen.text.content)
                assert "build download" not in str(screen.text.content)
                await pilot.press("escape")
            assert len(runner.calls) == 3

    asyncio.run(exercise())


@pytest.mark.parametrize("end", ["escape", "ctrl+q"])
def test_cancellation_reaps_the_read_and_ignores_late_results(form, end):
    async def exercise():
        stopped = asyncio.Event()
        calls = []

        async def hold(argv):
            calls.append(argv)
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                stopped.set()
                return Result(0, b"stale result", b"")

        async with form(hold) as (pilot, screen):
            await _fill(pilot, screen, ".")
            await pilot.press("right", "space")
            pilot.app.screen.review_button.press()
            await pilot.pause()
            await pilot.press("enter", "enter")
            assert len(calls) == 1 and "Esc Cancel" in str(screen.keys.content)
            await pilot.press(end)
            if end == "escape":
                assert screen.form.display and "cancelled" in str(screen.status.content)
                assert "stale" not in str(screen.text.content)
        assert stopped.is_set() and len(calls) == 1

    asyncio.run(exercise())


def test_real_incomplete_cli_never_runs_the_repair_hint(form, tmp_path):
    parent = tmp_path / "empty cache"
    calls = []

    async def run(argv):
        calls.append(argv)
        assert argv[:3] == ("build", "verify", "--offline")
        return await run_cli(argv)

    async def exercise():
        async with form(run) as (pilot, screen):
            await _fill(pilot, screen, parent)
            await pilot.press("right", "space")
            pilot.app.screen.review_button.press()
            await pilot.pause()
            await pilot.press("enter")
            await pilot.app.workers.wait_for_complete()
            await pilot.pause()
            assert screen.status.content == "Check failed · CLI exit 1"
            report = str(screen.text.content)
            assert "No repair or download was attempted" in report
            assert "cache incomplete" in report and "pypoe build download" in report
            await pilot.press("enter", "f5", "enter")
            assert len(calls) == 1
        assert not parent.exists()

    asyncio.run(exercise())
