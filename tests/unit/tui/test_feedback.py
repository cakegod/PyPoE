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
