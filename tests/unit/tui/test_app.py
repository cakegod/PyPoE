"""Keyboard checks with no real game, settings, website or CLI processes."""

import asyncio
import shlex
from functools import partial
from typing import NamedTuple

import pytest

from PyPoE.tui.runner import LIMIT, Result


class Request(NamedTuple):
    argv: tuple[str, ...]


class FakeCommands:
    """Different spellings catch UI code that constructs CLI tokens on its own."""

    def unique_find(self, query: str) -> Request:
        return Request(("find-test", query))

    def unique_export(self, name: str, *, output=None) -> Request:
        assert output is None
        return Request(("draft-test", name))


class Script:
    def __init__(self, *responses: Result | Exception) -> None:
        self.responses = iter(responses)
        self.calls: list[tuple[str, ...]] = []

    async def __call__(self, argv: tuple[str, ...]) -> Result:
        self.calls.append(argv)
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def new_app():
    pytest.importorskip("textual")
    from PyPoE.tui.app import UniqueApp

    return partial(UniqueApp, FakeCommands())


@pytest.mark.parametrize("size", [(80, 24), (50, 16)])
def test_keyboard_preview_is_literal_and_only_enter_runs_a_command(new_app, size):
    name = "[red]Adonia's Ego"
    draft = "{{Item\n    |name = [[Adonia's Ego]]\n}}\n"
    runner = Script(
        Result(0, f"First\r\n{name}\r\n".encode(), b"Search warning"),
        Result(0, draft.encode(), b"Preview warning"),
    )
    app = new_app(runner)

    async def exercise():
        async with app.run_test(size=size) as pilot:
            assert app.search_box.has_focus
            await pilot.press("q")
            assert app.search_box.value == "q"
            assert not runner.calls
            await pilot.press("enter", "down")
            assert runner.calls == [("find-test", "q")]
            assert app.matches.has_focus and app.matches.highlighted == 1
            assert app.matches.option_count == 2
            assert "Search warning" in str(app.diagnostics.content)
            assert app.keys.region.bottom <= size[1]
            await pilot.press("enter")
            assert runner.calls[-1] == ("draft-test", name)
            assert app.details.has_focus and app.details.display
            assert app.matches.display == (size[0] == 80)
            assert app.body.content == draft
            assert "Preview warning" in str(app.diagnostics.content)
            examples = str(app.replay.content).splitlines()
            assert shlex.split(examples[examples.index("Matching install on PATH:") + 1]) == [
                "pypoe",
                *runner.calls[-1],
            ]
            assert shlex.split(examples[examples.index("From the checkout root:") + 1]) == [
                "uv",
                "run",
                "--locked",
                "--no-dev",
                "pypoe",
                *runner.calls[-1],
            ]
            await pilot.press("end", "escape")
            assert app.matches.has_focus and app.matches.highlighted == 1
            assert not app.replay.content
            await pilot.press("escape")
            assert app.search_box.has_focus and app.search_box.value == "q"
            assert len(runner.calls) == 2
            await pilot.press("ctrl+q")

    asyncio.run(exercise())


def test_canonical_selection_rejects_an_event_from_an_older_list(new_app):
    runner = Script(
        Result(0, b"Old name\n", b""),
        Result(0, b"Vow of Naoma\n", b""),
        Result(0, b"{{Item|name = Vow of Naoma}}", b""),
    )
    app = new_app(runner)

    async def exercise():
        async with app.run_test() as pilot:
            await pilot.press("enter")
            old = app.matches.OptionSelected(app.matches, app.matches.get_option_at_index(0), 0)
            await pilot.press("escape")
            app.search_box.value = "The Dancing Mirage"
            await pilot.press("enter")
            app.post_message(old)
            await pilot.pause()
            assert app.matches.has_focus and not app.replay.content
            assert runner.calls == [("find-test", ""), ("find-test", "The Dancing Mirage")]
            await pilot.press("enter")
            assert runner.calls[-1] == ("draft-test", "Vow of Naoma")

    asyncio.run(exercise())


def test_resize_while_running_and_discard_late_results(new_app):
    async def exercise():
        release = asyncio.Event()
        stopped = asyncio.Event()
        calls = []

        async def run(argv):
            calls.append(argv)
            if len(calls) == 1:
                return Result(0, b"Spinehail\nWidowhail\n", b"")
            try:
                await release.wait()
            except asyncio.CancelledError:
                stopped.set()
            return Result(0, b"Stale result", b"")

        app = new_app(run)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press("enter", "down", "enter", "enter")
            await pilot.resize_terminal(50, 16)
            assert len(calls) == 2
            assert "Cancel" in str(app.keys.content)
            await pilot.press("escape")
            assert stopped.is_set()
            assert app.matches.has_focus and app.matches.highlighted == 1
            assert not app.replay.content
            assert "Stale" not in str(app.body.content)
            await pilot.press("escape", "q", "enter")
            await pilot.resize_terminal(80, 24)
            app.search_box.value = "new query"
            release.set()
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert app.search_box.has_focus and not app.matches.option_count
            assert not app.replay.content and len(calls) == 3

    asyncio.run(exercise())


def test_quit_waits_for_the_active_preview_to_stop(new_app):
    async def exercise():
        stopped = asyncio.Event()

        async def run(argv):
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        app = new_app(run)
        async with app.run_test() as pilot:
            await pilot.press("enter", "ctrl+q")
        assert stopped.is_set()

    asyncio.run(exercise())


def test_empty_errors_and_retry_do_not_treat_diagnostics_as_results(new_app):
    runner = Script(
        Result(0, b"", b""),
        Result(1, b"partial result", b"[bold]Bad snapshot\x1b[2J"),
        Result(0, b"A\n" * 1025, b""),
        Result(0, b"Bad\x1b[2J\n", b""),
        OSError("No executable"),
        TimeoutError(),
        Result(0, b"One\n", b""),
        Result(1, b"partial draft", b"Could not export"),
        Result(0, b"", b""),
        Result(0, b"line\n" * (LIMIT // 5 + 1), b""),
    )
    app = new_app(runner)

    async def exercise():
        async with app.run_test(size=(50, 16)) as pilot:
            await pilot.press("enter")
            assert app.status.content == "No matches"
            for detail in (
                "[bold]Bad snapshot",
                "name list",
                "name list",
                "No executable",
                "timed out",
            ):
                await pilot.press("enter")
                assert app.status.content == "Search failed"
                assert detail in str(app.body.content)
                assert "\x1b" not in str(app.body.content)
                assert app.search_box.has_focus and not app.matches.option_count
            await pilot.press("enter")
            for detail in ("Could not export", "empty draft"):
                await pilot.press("enter")
                assert app.status.content == "Preview failed"
                assert app.details.has_focus and detail in str(app.body.content)
                assert "partial" not in str(app.body.content) and not app.replay.content
                await pilot.press("escape")
            await pilot.press("enter")
            assert str(app.body.content).endswith("[Preview truncated]")

    asyncio.run(exercise())


@pytest.mark.parametrize("size", [(80, 24), (50, 16)])
def test_stderr_is_readable_and_restored_without_rerunning(new_app, size):
    warnings = b"First warning\nSecond warning\n" + b"wrapped warning " * 120
    runner = Script(
        Result(0, b"First\nLast\n", warnings + b"\nSearchSentinel"),
        Result(0, b"{{Item}}", warnings + b"\nDraftSentinel"),
    )
    app = new_app(runner)

    async def exercise():
        async with app.run_test(size=size) as pilot:
            await pilot.press("enter", "down")
            for marker in ("SearchSentinel", "DraftSentinel", "SearchSentinel"):
                if marker == "DraftSentinel":
                    await pilot.press("enter")
                elif app.details.has_focus:
                    await pilot.press("escape")
                assert "Actions" in app.export_screenshot()
                await pilot.press(
                    *(() if app.details.has_focus else ("tab",)), "enter", *"diag", "enter"
                )
                assert marker not in app.export_screenshot()
                await pilot.press("end")
                await pilot.wait_for_scheduled_animations()
                assert marker in app.export_screenshot()
                await pilot.press("escape")
                assert app.matches.highlighted == 1
                if app.task_hint.has_focus:
                    await pilot.press("shift+tab")
                assert (app.details if marker == "DraftSentinel" else app.matches).has_focus
            assert runner.calls == [("find-test", ""), ("draft-test", "Last")]

    asyncio.run(exercise())


def test_last_result_stays_visible_when_layout_changes(new_app):
    results = [f"Unique item {i}" for i in range(513)] + ["Zerphi's Serape"]
    runner = Script(Result(0, "\n".join(results).encode(), b""), Result(0, b"{{Item}}", b""))
    app = new_app(runner)

    async def exercise():
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press("enter", "end")
            assert "Serape" in app.export_screenshot()
            for size in ((50, 16), (40, 12), (76, 16), (100, 35), (50, 16)):
                await pilot.resize_terminal(*size)
                await pilot.pause()
                assert app.matches.has_focus and app.matches.highlighted == 513
                assert "Serape" in app.export_screenshot(), size
            app.matches.scroll_home(animate=False)
            await pilot.pause()
            assert "Serape" not in app.export_screenshot()
            await pilot.press("enter")
            assert "Serape" in app.export_screenshot()
            assert runner.calls == [("find-test", "")]
            await pilot.press("enter")
            assert runner.calls == [("find-test", ""), ("draft-test", "Zerphi's Serape")]

    asyncio.run(exercise())


def test_unicode_draft_keeps_text_and_exposes_invisible_characters(new_app):
    text = "Épée\u00a0d'éclat\u202f\ufffd\u202e"
    runner = Script(Result(0, b"One\n", b""), Result(0, text.encode(), b"bad \xff\x1b"))
    app = new_app(runner)

    async def exercise():
        async with app.run_test(size=(50, 16)) as pilot:
            await pilot.press("enter", "enter")
            assert app.body.content == "Épée\\u00a0d'éclat\\u202f\ufffd\\u202e"
            assert r"\u00a0" in app.export_screenshot() and r"\u202f" in app.export_screenshot()
            assert r"bad \xff\u001b" in str(app.diagnostics.content)

    asyncio.run(exercise())
