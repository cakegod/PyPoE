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


def test_first_run_palette_and_settings(tmp_path):
    path = tmp_path / "preferences.toml"
    session = Session(path)

    async def exercise():
        app = Shell(session=session)
        async with app.run_test(size=(48, 14)) as pilot:
            assert "Choose Game data" in screen_text(app)
            await pilot.press("f4", *"zzz")
            assert "No matches" in screen_text(app) and "Enter Open" not in screen_text(app)
            await pilot.press("escape", *"settings", "enter")
            menu = app.screen
            menu.actions.highlighted = menu.actions.get_option_index("theme")
            await pilot.press("enter")
            assert "Unsaved:" in screen_text(app) and not path.exists()
            await pilot.press("ctrl+s")
            assert not session.changed_preferences()

    asyncio.run(exercise())
    restored = Session(path)
    restored.discover()
    assert restored.theme == "contrast"


def test_compact_search_scope_and_failed_preview():
    from PyPoE.tui.runner import Result

    async def runner(argv, **kwargs):
        if "export" in argv:
            return Result(1, b"", b"Test failure")
        return Result(0, b"Alpha\nBeta\n", b"")

    async def exercise():
        app = Shell(session=Session(), runner=runner)
        async with app.run_test(size=(48, 14)) as pilot:
            await pilot.press("/", *"zzz")
            await app.workers.wait_for_complete()
            await pilot.pause()
            text = screen_text(app)
            assert "not searched" in text and "Enter Actions" in text
            await pilot.press("enter")
            assert "Game data" in screen_text(app) and "Source and commands" in screen_text(app)
            await pilot.press("escape")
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
                await pilot.press("f3", "end", "enter", "enter", "down", "enter")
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


def test_topic_badges_match_home_in_wiki_tools():
    from rich.cells import cell_len

    from PyPoE.tui.chrome import RESOURCE_COLORS

    assert all(cell_len(icon(key)) == 1 for key in ICONS)

    def check(widget, index, kind, title):
        line = widget.render_line(index)
        column = line.text.index(title)
        assert line.text[column - 4 : column] == f" {icon(kind)}  "
        for text in (title, f" {icon(kind)} "):
            segment = next(s for s in line if text in s.text)
            assert segment.style.color.get_truecolor().hex == RESOURCE_COLORS[kind]
        return column

    async def exercise():
        app = Shell(session=Session())
        async with app.run_test(size=(48, 14)) as pilot:
            column = check(app.home, 1, "gem", "Gems")
            assert check(app.home, 2, "item", "Base items") == column
            await pilot.press("f4", *"wiki tools", "enter")

            for i, (kind, label) in enumerate(
                [
                    ("gem", "Gems"),
                    ("item", "Base items"),
                    ("mod", "Modifiers"),
                    ("passive", "Passive skills"),
                    ("area", "Areas"),
                    ("ascendancy", "Ascendancies"),
                ]
            ):
                assert check(app.screen.actions, i, kind, label) == column
            await pilot.press(*"draft", "enter")
            assert check(app.screen.actions, 0, "gem", "Gems") == column
            await pilot.press("escape", "escape", *"compare gem")
            assert check(app.screen.actions, 0, "gem", "Gems") == column

    asyncio.run(exercise())


def test_nerd_font_continuous_row():
    async def exercise():
        app = Shell(session=Session())
        async with app.run_test(size=(84, 28)) as pilot:
            app.home.highlighted = app.home.get_option_index("settings")
            await pilot.pause()
            row = next(
                line for line in app.screen._compositor.render_strips() if "Settings" in line.text
            )
            assert "\U000f0493" in row.text
            segments = [
                s
                for s in row.crop(row.text.index(icon("focus")))
                if s.text.strip() and s.text != "│"
            ]
            assert len({s.style.bgcolor for s in segments}) == 1
            assert segments[0].style.color.get_truecolor().hex == "#74edff"
            assert next(s for s in segments if "Settings" in s.text).style.bold
            assert not segments[-1].style.bold

    asyncio.run(exercise())


def test_home_sections_reclaim_space_before_scrolling():
    session = Session()
    session.recent = ["unique"]

    async def exercise():
        app = Shell(session=session)
        async with app.run_test(size=(100, 32)) as pilot:
            lines = screen_text(app).splitlines()
            assert "Destinations" not in screen_text(app)
            for section in ("BROWSE", "WIKI", "MANAGE"):
                i = next(i for i, line in enumerate(lines) if section in line)
                assert "──" in lines[i] and not lines[i + 1].strip()
            await pilot.press("end", "up")
            for size in [(80, 22), (48, 14), (80, 24)]:
                await pilot.resize_terminal(*size)
                await pilot.pause()
                assert app.home.highlighted_option.id == "settings"
                assert "Settings" in screen_text(app)
                if size[1] >= 22:
                    assert app.home.virtual_size.height <= app.home.size.height
                    assert "CLI reference" in screen_text(app)
            await pilot.press("f4", *"offline wiki copies")
            assert app.screen.items.highlighted_option.id == "copies"

    asyncio.run(exercise())


@pytest.mark.parametrize("size", [(48, 14), (84, 28)])
def test_navigation_keeps_absolute_label_columns(size):
    async def exercise():
        app = Shell(session=Session())
        async with app.run_test(size=size) as pilot:

            def position(label):
                lines = app.screen._compositor.render_strips()
                return next(line.text.index(label) for line in lines if label in line.text)

            title = position("Home")
            column = position("Gems")
            await pilot.press("f4", *"wiki tools", "enter")
            assert position("Wiki tools") == title
            assert position("Gems") == column
            await pilot.press(*"settings", "enter")
            assert position("Comparison settings") == title
            assert position("Gems") == column
            await pilot.press("enter")
            assert position("Compare gems") == title
            assert position("Live PoE2Wiki") == column

    asyncio.run(exercise())


def test_wiki_control_types_and_resize(tmp_path):
    from PyPoE.tui.choices import LocalPath
    from PyPoE.tui.session import Source

    async def exercise():
        session = Session()
        session.source = Source(2, tmp_path, "1.0.0.2.8", "English")
        app = Shell(session=session)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press("f4", *"wiki", "enter")
            assert "Gems" in screen_text(app)
            await pilot.press(*"settings", "enter", "enter")
            assert "Enter Compare" in screen_text(app)
            await pilot.press("home")
            form = app.screen
            assert "Use live pages" in screen_text(app)
            await pilot.press("down", "space")
            assert app.screen is form and "Enter Choose copy" in screen_text(app)
            await pilot.press("down")
            assert "Enter Cycle discovery" in screen_text(app)
            await pilot.press("down", "down", "down", "down")
            assert "Space Toggle" in screen_text(app)
            assert icon("off") in screen_text(app)
            await pilot.press("space")
            assert form.create and icon("on") in screen_text(app)
            await pilot.resize_terminal(48, 14)
            await pilot.pause()
            assert form.actions.highlighted_option.id == "create"
            assert "Space Toggle" in screen_text(app)
            assert "Include new pages" in screen_text(app)
            await pilot.press("enter", "down")
            assert not form.create and "Enter Edit path" in screen_text(app)
            assert icon("edit") in screen_text(app)
            await pilot.press("enter")
            assert isinstance(app.screen, LocalPath)
            await pilot.press("escape", "end", "space")
            assert app.screen is form and not app.write_task
            assert form.actions.highlighted_option.id == "run"
            assert "Compare gems" in screen_text(app)

    asyncio.run(exercise())
