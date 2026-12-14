"""User-visible feedback, including layout at the terminal's smallest supported size."""

import asyncio

import pytest

pytest.importorskip("textual")

from PyPoE.support.progress import Progress
from PyPoE.tui.feedback import ICONS, activity_text, icon
from PyPoE.tui.session import Session
from PyPoE.tui.shell import Shell


def screen_text(app):
    return "\n".join(line.text.rstrip() for line in app.screen._compositor.render_strips())


def test_progress_never_guesses_a_total_or_shows_stale_throughput():
    job = Progress("Downloading", 2048, 4096, "bytes", "index.bin", 1024)
    text = activity_text(job, 66, 0, 80)
    assert "01:06" in text and "50%" in text and "ETA 2s" in text and "index.bin" in text
    stale = activity_text(job, 90, 24, 80)
    assert "No update for 24s" in stale and "ETA" not in stale and "/s" not in stale
    unknown = activity_text(Progress("Checking", 17, unit="pages"), 5, 0, 40)
    assert "17 pages" in unknown and "%" not in unknown


def test_ascii_icons(monkeypatch):
    monkeypatch.setenv("PYPOE_ICONS", "ascii")
    assert all(len(icon(key)) == 1 and icon(key).isascii() for key in ICONS)


@pytest.mark.parametrize("size", [(48, 14), (60, 18), (80, 24), (100, 32), (120, 40)])
def test_focus_and_key_pairs(size):
    async def exercise():
        app = Shell(session=Session())
        async with app.run_test(size=size) as pilot:
            text = screen_text(app)
            assert icon("focus") in text and "Enter Open" in text and "Ctrl+Q Quit" in text
            await pilot.press("tab")
            assert app.search.has_focus
            text = screen_text(app)
            assert icon("selected") in text and icon("focus") not in text
            assert app.query_one("#keys").region.bottom <= size[1]

    asyncio.run(exercise())


def test_first_run_palette_and_settings(tmp_path, monkeypatch):
    monkeypatch.delenv("PYPOE_ICONS", raising=False)
    path = tmp_path / "preferences.toml"
    session = Session(path)

    async def exercise():
        app = Shell(session=session)
        async with app.run_test(size=(48, 14)) as pilot:
            assert "F3 Set up" in screen_text(app)
            await pilot.press("f4", *"zzz")
            assert "No matches" in screen_text(app) and "Enter Open" not in screen_text(app)
            await pilot.press("escape", *"settings", "enter")
            menu = app.screen
            for key in ("theme", "icons"):
                menu.actions.highlighted = menu.actions.get_option_index(key)
                await pilot.press("enter")
            assert "Unsaved:" in screen_text(app) and not path.exists()
            await pilot.press("ctrl+s")
            assert not session.changed_preferences()

    asyncio.run(exercise())
    restored = Session(path)
    restored.discover()
    assert (restored.theme, restored.icons) == ("contrast", "ascii")


def test_compact_search_scope_and_failed_preview():
    from PyPoE.tui.runner import Result

    async def runner(argv, **kwargs):
        if "export" in argv:
            return Result(1, b"", b"Test failure")
        return Result(0, b"Alpha\nBeta\n", b"")

    async def exercise():
        app = Shell(session=Session(), runner=runner)
        async with app.run_test(size=(48, 14)) as pilot:
            await pilot.press("/", *"zzz", "enter")
            await app.workers.wait_for_complete()
            await pilot.pause()
            text = screen_text(app)
            assert "not searched" in text and "F3 Set up" in text
            await pilot.press("escape", "a")
            await app.workers.wait_for_complete()
            await pilot.pause()
            text = screen_text(app)
            assert "Preview failed" in text and "Test failure" in text and "Enter Details" in text
            assert not app.screen.details.display
            await pilot.press("enter")
            assert "Scroll" in screen_text(app)

    asyncio.run(exercise())


def test_transfer_feedback_is_visible_during_protected_write():
    from PyPoE.tui.runner import Result, progress_listener

    async def exercise():
        finish = asyncio.Event()

        async def runner(argv, *, durable=False):
            assert durable
            report = progress_listener.get()
            assert report is not None
            report(Progress("Requesting bundle", 2, 5, "files"))
            report(Progress("Downloading", 2048, 4096, "bytes", "index.bin", 1024))
            await finish.wait()
            return Result(1, b"", b"Test interrupted transfer")

        app = Shell(session=Session(), runner=runner)
        async with app.run_test(size=(48, 14)) as pilot:
            try:
                await pilot.press("f3", "end", "enter", "enter", "ctrl+d")
                await pilot.pause()
                text = screen_text(app)
                for label in (
                    "Downloading file 3/5",
                    "50%",
                    "index.bin",
                    "KiB/s",
                    "ETA 2s",
                    "quit locked",
                ):
                    assert label in text, text
                assert "Not started" not in text
                await pilot.resize_terminal(100, 32)
                await pilot.pause(0.35)
                assert "[#####-----]" in screen_text(app)
            finally:
                finish.set()
                await pilot.pause()
            assert "Test interrupted transfer" in screen_text(app)

    asyncio.run(exercise())
