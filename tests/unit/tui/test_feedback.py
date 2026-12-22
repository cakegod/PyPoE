"""User-visible feedback, including layout at the terminal's smallest supported size."""

import asyncio
import math
from typing import TYPE_CHECKING, NoReturn, cast

import pytest

pytest.importorskip("textual")

from textual.widgets import OptionList

from pypoe.support.progress import Progress
from pypoe.tui.browser import Browser
from pypoe.tui.calls import write_bytes, write_text
from pypoe.tui.feedback import activity_text
from pypoe.tui.icons import ICONS, icon, icon_slot
from pypoe.tui.manage import Manage
from pypoe.tui.readout import Readout
from pypoe.tui.save import SaveNew
from pypoe.tui.session import Session
from pypoe.tui.shell import Shell
from pypoe.tui.wiki_updates import WikiTask

from . import (
    attr,
    compositor,
    highlighted,
    pick_setting,
    rendered_color,
    screen_of,
    toggle_setting,
    typed_mock,
    wait_workers,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from textual.pilot import Pilot
    from textual.screen import Screen

    from pypoe.tui.runner import Result
    from pypoe.tui.session import ReaderLogin


_MAX_MESSAGE_WIDTH = 96
_NERD_FONT_MIN = 0xF0000
_NERD_FONT_MAX = 0xFFFFD
_UNICODE_ICON_LIMIT = 0xE000
_MIN_TERMINAL_HEIGHT = 22
_SRGB_LINEAR_THRESHOLD = 0.04045
_MIN_CONTRAST_RATIO = 4.5
_QUIT_LOCKED_ROW = 5
_MAX_DIALOG_TOP = 10
_MAX_ACTIONS_WIDTH = 55
_MAX_COLUMN_WIDTH = 36
_MAX_SEARCH_WIDTH = 66
_MAX_ENTER_ROW = 40
_POE2_GAME = 2


def screen_text(app: Shell) -> str:
    return "\n".join(line.text.rstrip() for line in compositor(app.screen).render_strips())


@pytest.mark.shared_native("terminal.activity_text")
@pytest.mark.usefixtures("check_native_calls")
def test_progress_never_guesses_a_total_or_shows_stale_throughput() -> None:
    job = Progress("Downloading", 2048, 4096, "bytes", "index.bin", 1024)
    text = activity_text(job, 66, 0, 80)
    assert "01:06" in text
    assert "50%" in text
    assert "ETA 2s" in text
    assert "index.bin" in text
    stale = activity_text(job, 90, 24, 80)
    assert "No update for 24s" in stale
    assert "ETA" not in stale
    assert "/s" not in stale
    unknown = activity_text(Progress("Checking", 17, unit="pages"), 5, 0, 40)
    assert "17 pages" in unknown
    assert "%" not in unknown


@pytest.mark.parametrize("size", [(102, 30), (110, 31), (120, 36), (140, 38), (120, 40)])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_focus_and_key_pairs(size: tuple[int, int]) -> None:
    app = Shell(session=Session())
    async with app.run_test(size=size) as pilot:
        text = screen_text(app)
        row = next(line for line in text.splitlines() if "Browse" in line)
        assert icon("focus") in row
        assert "Enter Open" in row
        assert text.count("Enter Open") == 1
        assert "Ctrl+Q Quit" in text
        assert app.row_actions.region.height == 0
        await pilot.press("tab")
        assert app.search.has_focus
        text = screen_text(app)
        assert "PyPoE" in text.splitlines()[0]
        assert icon("selected") in text
        assert icon("focus") not in text
        assert app.query_one("#keys").region.bottom <= size[1]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_first_run_palette_and_settings(tmp_path: Path) -> None:
    path = tmp_path / "preferences.toml"
    session = Session(path)

    app = Shell(session=session)
    async with app.run_test(size=(102, 30)) as pilot:
        assert "Choose Game data" in screen_text(app)
        await pilot.press(*"zzz")
        assert "All resources" in screen_text(app)
        assert "Enter Open" in screen_text(app)
        await pilot.press("escape", *"settings", "enter")
        assert screen_of(app.screen, Manage).settings
        await pick_setting(app, pilot, "theme", "contrast")
        assert "Unsaved changes" in screen_text(app)
        assert not path.exists()
        await pilot.press("end", "enter")
        assert not session.changed_preferences()
    restored = Session(path)
    restored.discover()
    assert restored.theme == "contrast"


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_compact_search_scope_and_failed_preview() -> None:
    from pypoe.tui.runner import Result

    async def runner(argv: tuple[str, ...], **kwargs: object) -> Result:
        await asyncio.sleep(0)
        del kwargs
        if "export" in argv:
            return Result(1, b"", b"Test failure")
        return Result(0, b"Alpha\nBeta\n", b"")

    app = Shell(session=Session(), runner=runner)
    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"zzz", "enter")
        await wait_workers(app)
        await pilot.pause()
        text = screen_text(app)
        assert "Unique items and tables only" in text
        assert "Game data" in text
        assert "Enter" not in text
        assert text.count("No matches") == 1
        await pilot.press("enter")
        assert isinstance(app.screen, Browser)
        assert app.screen.search.has_focus
        await pilot.press("escape", "a")
        await wait_workers(app)
        await pilot.pause()
        text = screen_text(app)
        assert "Preview failed" in text
        assert text.count("Test failure") == 1
        assert "Enter Actions" in text
        assert isinstance(app.screen, Browser)
        assert app.screen.details.display
        await pilot.press("enter")
        text = screen_text(app)
        assert "Scroll" not in text
        assert "Retry preview" in text
        assert "Technical details" in text


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_transfer_feedback_is_visible_during_protected_write() -> None:
    from pypoe.tui.runner import Result, progress_listener

    finish = asyncio.Event()

    async def runner(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        del argv
        assert durable
        report = progress_listener.get()
        assert report is not None
        report(Progress("Requesting bundle", 2, 5, "files"))
        report(Progress("Downloading", 2048, 4096, "bytes", "index.bin", 1024))
        assert await finish.wait()
        return Result(1, b"", b"Test interrupted transfer")

    app = Shell(session=Session(), runner=runner)
    async with app.run_test(size=(102, 30)) as pilot:
        try:
            await pilot.press(*"build", "enter", "end", "enter", "enter", "down", "enter")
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
            assert text.count("quit locked") == 1
            assert "Not started" not in text
            assert "quit locked" in next(
                line for line in text.splitlines() if "Downloading file" in line
            )
            await pilot.resize_terminal(250, 48)
            await pilot.pause(0.35)
            assert "[#####-----]" in screen_text(app)
            assert isinstance(app.screen, Manage)
            assert app.screen.message.region.width <= _MAX_MESSAGE_WIDTH
            line = next(
                line for line in screen_text(app).splitlines() if "Downloading file" in line
            )
            assert line.index("quit locked") < _MAX_MESSAGE_WIDTH
        finally:
            finish.set()
            await pilot.pause()
        assert "Test interrupted transfer" in screen_text(app)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_topic_badges_match_home_in_wiki_tools() -> None:
    from rich.cells import cell_len

    from pypoe.tui.chrome import RESOURCE_COLORS

    assert all(cell_len(icon(key)) == 1 for key in ICONS)

    def check(app: Shell, index: int, kind: str, title: str) -> int:
        line = app.screen.query_one("#actions", OptionList).render_line(index)
        column = line.text.index(title)
        assert line.text[column - 3 : column] == icon_slot(kind) + " "
        for text in (title, icon_slot(kind)):
            segment = next(s for s in line if text in s.text)
            assert segment.style is not None
            assert segment.style.color is not None
            assert segment.style.color.get_truecolor().hex == RESOURCE_COLORS[kind]
        return column

    app = Shell(session=Session())
    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press("enter")
        column = check(app, 0, "gem", "Gems")
        assert check(app, 1, "item", "Base items") == column
        await pilot.press("escape")
        await pilot.press(*"wiki tools", "enter", "enter")

        for i, (kind, label) in enumerate(
            [
                ("gem", "Gems"),
                ("item", "Base items"),
                ("mod", "Modifiers"),
                ("mod", "Missing item modifiers"),
                ("passive", "Passive skills"),
                ("area", "Areas"),
                ("ascendancy", "Ascendancies"),
            ]
        ):
            assert check(app, i, kind, label) == column
        await pilot.press("escape", "escape", "up", "enter")
        assert check(app, 0, "gem", "Gems") == column
        await pilot.press("escape", "down", "enter", *"compare gem")
        assert check(app, 0, "gem", "Compare gems") == column


@pytest.mark.parametrize("mono", [False, True])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_nerd_font_default_and_continuous_row(
    monkeypatch: pytest.MonkeyPatch, *, mono: bool
) -> None:
    if mono:
        monkeypatch.setenv("NO_COLOR", "1")
    else:
        monkeypatch.delenv("NO_COLOR", raising=False)

    app = Shell(session=Session())
    async with app.run_test(size=(120, 34)) as pilot:
        app.home.highlighted = app.home.get_option_index("settings")
        await pilot.pause()
        row = next(
            line for line in compositor(app.screen).render_strips() if "Settings" in line.text
        )
        assert icon("settings") in row.text
        assert ord(icon("settings")) >= _NERD_FONT_MIN
        segments = [
            s for s in row.crop(row.text.index(icon("focus"))) if s.text.strip() and s.text != "│"
        ]
        assert len({s.style.bgcolor for s in segments if s.style}) == 1
        focus = segments[0].style
        label = next(s.style for s in segments if "Settings" in s.text)
        hint = segments[-1].style
        assert focus
        assert focus.color
        if mono:
            assert len(set(focus.color.get_truecolor())) == 1
        else:
            assert focus.color.get_truecolor().hex == "#67d8ef"
        assert label
        assert label.bold
        assert hint
        assert not hint.bold


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_home_sections_reclaim_space_before_scrolling() -> None:
    session = Session()
    session.recent = ["unique"]

    app = Shell(session=session)
    async with app.run_test(size=(140, 38)) as pilot:
        assert [o.id for o in app.home.options] == [
            "browse",
            "export",
            "wiki",
            "data",
            "settings",
        ]
        await pilot.press("end")
        for size in [(128, 40), (102, 30), (120, 36)]:
            await pilot.resize_terminal(*size)
            await pilot.pause()
            assert app.home.highlighted_option
            assert app.home.highlighted_option.id == "settings"
            assert "Settings" in screen_text(app)
            if size[1] >= _MIN_TERMINAL_HEIGHT:
                assert app.home.virtual_size.height <= app.home.size.height
                assert "Export" in screen_text(app)
        await pilot.press(*"offline wiki copies")
        assert app.home.highlighted_option
        assert app.home.highlighted_option.id == "copies"


@pytest.mark.parametrize("size", [(102, 30), (120, 34)])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_navigation_keeps_absolute_label_columns(size: tuple[int, int]) -> None:
    app = Shell(session=Session())
    async with app.run_test(size=size) as pilot:

        def position(label: str) -> int:
            lines = compositor(app.screen).render_strips()
            return next(line.text.index(label) for line in lines if label in line.text)

        assert any(
            "Settings" in line.text and "Language, display, account" in line.text
            for line in compositor(app.screen).render_strips()
        )
        title = position("Home")
        column = position("Browse")
        await pilot.press(*"wiki tools", "enter")
        assert position("Wiki") == title
        assert position("Compare pages") == column
        await pilot.press("escape", *"compare gem", "enter")
        assert position("Compare gems") == title
        assert position("Article matching") == column


async def _exercise_wiki_controls_navigation(
    app: Shell, pilot: Pilot[None], form: WikiTask
) -> None:
    await pilot.press("home")
    assert "Enter Change source" in screen_text(app)
    await pilot.press("down")
    assert "Enter Change matching" in screen_text(app)
    await pilot.press("down", "down")
    assert screen_text(app).count("Enter Toggle") == 1
    assert "Space Toggle" not in screen_text(app)
    assert icon("on") in screen_text(app)
    await pilot.press("space")
    assert form.create
    await pilot.press("enter")
    assert not form.create
    assert icon("off") in screen_text(app)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_wiki_control_types_and_resize(tmp_path: Path) -> None:
    from pypoe.tui.choices import LocalPath
    from pypoe.tui.session import Source

    session = Session()
    session.source = Source(2, tmp_path, "1.0.0.2.8", "English")
    app = Shell(session=session)
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.press(*"wiki", "enter")
        assert "Compare pages" in screen_text(app)
        await pilot.press("escape", *"compare gem", "enter")
        form = screen_of(app.screen, WikiTask)
        assert form.create
        text = screen_text(app)
        assert "Compare gems" in text
        context = "English · No wiki edits"
        assert "Live PoE2Wiki · Requires approval" in text
        assert text.splitlines()[form.info.region.y].strip() == context
        assert form.info.region.bottom <= form.actions.region.y
        assert text.count("Live PoE2Wiki") == 1
        assert not form.status.display
        await _exercise_wiki_controls_navigation(app, pilot, form)
        await pilot.resize_terminal(102, 30)
        await pilot.pause()
        assert form.actions.highlighted_option
        assert form.actions.highlighted_option.id == "create"
        assert screen_text(app).count("Enter Toggle") == 1
        assert "Space Toggle" not in screen_text(app)
        assert "Include new pages" in screen_text(app)
        await pilot.press("enter", "down")
        assert form.create
        assert "Enter Edit path" in screen_text(app)
        assert icon("edit") in screen_text(app)
        await pilot.press("enter")
        assert isinstance(app.screen, LocalPath)
        assert str(app.screen.query_one("#keys").content) == (
            "Enter Use path  Esc Cancel  Ctrl+Q Quit"
        )
        await pilot.press("escape", "end", "space")
        assert app.screen is form
        assert not app.write_task
        assert form.actions.highlighted_option
        assert form.actions.highlighted_option.id == "run"
        assert "Compare" in screen_text(app)


@pytest.mark.parametrize("theme", ["wraeclast", "contrast"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_semantic_colors_contrast_and_navigation_without_private_fonts(theme: str) -> None:
    from textual.color import Color

    from pypoe.tui.chrome import semantic_color

    def luminance(code: str) -> float:
        rgb = Color.parse(code).rgb

        def linear(channel: int) -> float:
            value = channel / 255
            return (
                value / 12.92
                if value <= _SRGB_LINEAR_THRESHOLD
                else math.pow((value + 0.055) / 1.055, 2.4)
            )

        return sum(linear(v) * w for v, w in zip(rgb, (0.2126, 0.7152, 0.0722), strict=True))

    session = Session()
    session.theme = theme
    session.icons = "unicode"
    app = Shell(session=session)
    async with app.run_test(size=(102, 30)):
        assert all(ord(icon(k)) < _UNICODE_ICON_LIMIT for k in ICONS)
        assert semantic_color("success") != semantic_color("run")
        assert semantic_color("error") != semantic_color("live")
        assert semantic_color("publish") == semantic_color("warning")
        assert semantic_color("delete") == semantic_color("error")
        assert icon("retry") != icon("action")
        assert semantic_color("warning") == app.current_theme.warning
        for role in ["focus", "secondary", "error", "success", "warning", "new", "changed"]:
            assert (luminance(semantic_color(role)) + 0.05) / (
                luminance("#123952") + 0.05
            ) >= _MIN_CONTRAST_RATIO


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_icons_use_a_fixed_slot_and_settings_restore_or_persist(tmp_path: Path) -> None:
    from rich.cells import cell_len

    for nerd, fallback in ICONS.values():
        assert _NERD_FONT_MIN <= ord(nerd) <= _NERD_FONT_MAX
        assert cell_len(nerd) == cell_len(fallback) == 1
    path = tmp_path / "settings.toml"

    app = Shell(session=Session(path))
    async with app.run_test(size=(102, 30)) as pilot:

        def columns() -> None:
            for i, (kind, label) in enumerate(
                (
                    ("browse", "Browse"),
                    ("export", "Export"),
                    ("wiki", "Wiki"),
                    ("data", "Game data"),
                    ("settings", "Settings"),
                )
            ):
                row = app.home.render_line(i).text
                assert row[2:5] == icon_slot(kind) + " "
                assert row.index(label) == _QUIT_LOCKED_ROW

        columns()
        for save in (False, True):
            await pilot.press(*"settings", "enter")
            menu = screen_of(app.screen, Manage)
            lines = screen_text(app).splitlines()
            positions: set[int] = set()
            for key, label in menu.labels.items():
                value = menu.setting_value(key)
                line = next(line for line in lines if label in line and value in line)
                positions.add(line.index(value))
            assert len(positions) == 1
            assert all(
                icon("open") not in line
                for line in lines
                if any(label in line for label in menu.labels.values())
            )
            await pick_setting(app, pilot, "icons", "unicode")
            assert "Unicode" in screen_text(app)
            assert not any(ord(c) >= _NERD_FONT_MIN for c in screen_text(app))
            if save:
                await pilot.press("end", "enter")
            else:
                await pilot.press("escape")
            assert app.session.icons == ("unicode" if save else "nerd")
            columns()
            assert icon("home") in screen_text(app)
    restored = Session(path)
    restored.discover()
    assert restored.icons == "unicode"


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_source_and_menu_titles_fit_across_resizes(tmp_path: Path) -> None:
    from pypoe.tui.session import Source

    session = Session()
    session.source = Source(2, tmp_path, "1.0.0.2.8")
    app = Shell(session=session)
    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"settings", "enter")
        text = screen_text(app)
        assert text.count("Settings") == 1
        assert session.source.build_label in text.splitlines()[0]
        assert text.count(session.source.language) == 1
        for width in (140, 102, 120):
            await pilot.resize_terminal(width, 30)
            await pilot.pause()
            top = screen_text(app).splitlines()[0]
            assert "Settings" in top
            assert "…" not in top
            assert "PyPoE" in top
            assert session.source.build_label in top
            assert screen_text(app).count(session.source.language) == 1
        await pilot.press("enter")
        text = screen_text(app)
        assert text.count("Language") == 1
        assert icon("language") in text.splitlines()[0]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_confirm_rejects_a_queued_selection_after_the_control_changes() -> None:
    from pypoe.tui.controls import Confirm

    app = Shell(session=Session())
    async with app.run_test(size=(102, 30)) as pilot:
        prompt = Confirm("Review", "Compare selected pages?", "Compare")
        await app.push_screen(prompt)
        actions = prompt.actions
        actions.highlighted = 1
        pending = OptionList.OptionSelected(actions, actions.get_option_at_index(1), 1)
        assert actions.accepts(pending)

        actions.display = False
        assert not actions.accepts(pending)
        actions.display = True
        actions.disabled = True
        assert not actions.accepts(pending)
        actions.disabled = False
        actions.offer("Another action")
        actions.highlighted = 1
        assert prompt.post_message(pending)
        await pilot.pause()
        assert app.screen is prompt
        await pilot.press("enter")
        assert app.screen is not prompt


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_tiny_terminal_preserves_search_and_disarms_invisible_confirmations() -> None:
    from textual.events import Paste

    from pypoe.tui.controls import Confirm

    app = Shell(session=Session())
    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"game")
        await pilot.resize_terminal(101, 30)
        await pilot.pause()
        assert "Resize to 102x30" in screen_text(app)
        assert app.post_message(Paste("settings"))
        await pilot.press("down", "enter", "x")
        assert app.focused is app.search
        assert app.search.value == "game"
        await pilot.resize_terminal(102, 30)
        await pilot.pause()
        assert "Resize" not in screen_text(app)
        decisions: list[bool | None] = []
        dialog = Confirm("Replace", "Existing data", "Replace")
        await app.push_screen(dialog, decisions.append)
        await pilot.press("down")
        assert dialog.actions.highlighted == 1
        row = dialog.actions.render_line(1).text
        assert row.count("Replace") == 1
        assert row.rstrip().endswith("Enter")
        assert "[" not in row
        assert "]" not in row
        assert dialog.actions.region.y < _MAX_DIALOG_TOP
        await pilot.resize_terminal(102, 29)
        await pilot.press("down", "enter")
        assert not decisions
        await pilot.resize_terminal(102, 30)
        await pilot.press("enter")
        assert decisions == [False]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_document_pins_end_through_reflow_until_manual_scroll() -> None:
    from pypoe.tui.readout import Readout

    app = Shell(session=Session())
    async with app.run_test(size=(102, 30)) as pilot:
        await app.push_screen(Readout("Guide", "First " + "Long paragraph " * 600 + "Last"))
        await pilot.press("end")
        for width in (132, 102):
            await pilot.resize_terminal(width, 30)
            await pilot.pause()
            assert "Last" in screen_text(app)
        await pilot.press("home")
        await pilot.pause(0.35)
        await pilot.resize_terminal(120, 34)
        await pilot.pause()
        assert "First" in screen_text(app)
        assert "Last" not in screen_text(app)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_first_run_actions_and_context_help_at_minimum_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.tui import manage
    from pypoe.tui.readout import Readout

    def no_roots(**_kwargs: object) -> tuple[()]:
        return ()

    monkeypatch.setattr(manage, "cached_roots", no_roots)

    session = Session(tmp_path / "empty.conf", offline=True)
    session.source_warning = (
        "No game data found. Open Game data to add a folder or download a build."
    )
    app = Shell(session=session)
    async with app.run_test(size=(102, 30)) as pilot:
        for name in ("game", "settings"):
            await pilot.press(*name, "enter")
            menu = screen_of(app.screen, Manage)
            if name == "game":
                assert "Add game or build folder" in screen_text(app)
            await pilot.press("down")
            selected = menu.actions.highlighted_option
            await pilot.press("f1")
            assert isinstance(app.screen, Readout)
            await pilot.press("escape")
            assert app.screen is menu
            assert menu.actions.highlighted_option is selected
            await pilot.press("escape")


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_saved_login_is_rechecked_before_delete_and_quit_waits_for_writes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import nullcontext
    from threading import Event
    from unittest.mock import Mock

    from pypoe.support import bot_login
    from pypoe.tui.reader_login import ReaderSetup
    from pypoe.tui.session import ReaderLogin

    pending = Event()
    proceed = Event()
    vault = typed_mock(Mock())
    monkeypatch.setattr(bot_login, "_vault", lambda: nullcontext(vault))
    saved = '["Preview@Reader","initial-secret"]'
    vault.get_password.return_value = saved

    def delete(*_args: object) -> None:
        pending.set()
        assert proceed.wait(5)

    vault.delete_password.side_effect = delete

    session = Session()
    session.reader = ReaderLogin("Preview@Reader", "fake", 500)
    app = Shell(session=session)
    async with app.run_test(size=(102, 30)) as pilot:
        setup = ReaderSetup()
        await app.push_screen(setup)
        for stale in (None, '["Replacement@Reader","fake"]', '["Preview@Reader","rotated"]'):
            vault.get_password.return_value = saved
            await pilot.press("end", "enter")
            await wait_workers(app)
            assert "initial-secret" not in screen_text(app)
            vault.get_password.return_value = stale
            await pilot.press("down", "enter")
            await wait_workers(app)
            assert app.screen is setup
            assert session.reader
            assert "Nothing deleted" in str(setup.status.content)
            vault.delete_password.assert_not_called()
        vault.get_password.return_value = saved
        await pilot.press("end", "enter")
        await wait_workers(app)
        try:
            await pilot.press("down", "enter")
            assert await asyncio.to_thread(pending.wait, 1)
            await pilot.press("escape", "ctrl+q")
            assert app.is_running
            assert app.screen is setup
            assert setup.writing
        finally:
            proceed.set()
        await wait_workers(app)
        await pilot.pause()
        assert not session.reader
        vault.delete_password.assert_called_once()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_saved_preference_recovery_keeps_other_warnings_and_explicit_source(
    tmp_path: Path,
) -> None:
    profile = tmp_path / "settings.conf"
    write_text(
        profile,
        "[Terminal]\ngame = 1\nfolder1 = absent\nlanguage = Broken\nicons = unicode\nload_cards = off\n",
    )
    folder = tmp_path / "data"
    (folder / "Data" / "Balance").mkdir(parents=True)
    explicit = Session(profile)
    explicit.discover(2, folder=str(folder), language="French")
    assert explicit.source.language == "French"
    assert explicit.source.root == folder
    assert explicit.icons == "unicode"
    assert not hasattr(explicit, "load_cards")
    explicit.theme = "contrast"
    explicit.persist(only={"theme"})
    saved = profile.read_text()
    assert "language = Broken" in saved
    assert "ggpk_path = absent" in saved
    assert "folder1" not in saved

    session = Session(profile, offline=True)
    session.discover()
    assert session.source.language == "English"
    assert "absent" in session.warning
    assert session.language_warning
    assert session.theme == "contrast"
    app = Shell(session=session)
    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"settings", "enter", "enter", "enter")
        broken = tmp_path / "directory"
        broken.mkdir()
        session.path = broken
        await pilot.press("end", "enter")
        failed = screen_text(app)
        assert "Save failed" in failed
        assert session.language_warning
        assert "F1 Details" in failed
        assert "F1 Help" not in failed
        await pilot.press("f1")
        assert isinstance(app.screen, Readout)
        assert "settings file" in str(app.screen.content_text.content)
        session.path = profile
        await pilot.press("escape", "enter")
        assert not session.language_warning
        assert "absent" in session.warning
        assert "language = English" in profile.read_text()
        assert "Preferences saved." in screen_text(app)
        assert "absent" in str(app.warning.content)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_pasted_path_cannot_submit_old_value_or_occupied_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from textual import events

    from pypoe.tui.save import SaveNew, SaveSpec

    monkeypatch.chdir(tmp_path)
    (tmp_path / "taken").mkdir()
    writes: list[Path] = []

    app = Shell(session=Session())
    async with app.run_test(size=(102, 30)) as pilot:
        dialog = SaveNew(SaveSpec("Draft", "A long source path " * 4, "Save"), writes.append)
        await app.push_screen(dialog)
        await pilot.press(*"old")
        for key in ("terminal", "clipboard"):
            if key == "terminal":
                assert app.post_message(events.Paste("one\ntwo"))
            else:
                app.copy_to_clipboard("one\ntwo")
                await pilot.press("ctrl+v")
            await pilot.press("enter")
            assert dialog.destination.value == "old"
            assert "Paste one" in screen_text(app)
            assert dialog.destination.has_focus
            assert not writes
        await pilot.press("backspace", "d", "enter")
        assert cast("str", attr(dialog, "_phase")) == "review"
        assert not writes
        await pilot.press("escape")
        dialog.destination.value = "taken"
        await pilot.press("enter")
        assert "already exists" in str(dialog.text.content)
        assert not writes
        assert dialog.destination.has_focus
        assert dialog.destination.value == "taken"
        dialog.destination.value = '  "clean.wiki"  '
        await pilot.pause()
        assert not dialog.status.has_class("error")
        await pilot.press("enter")
        assert "clean.wiki" in screen_text(app)
        await pilot.press("down", "enter")
        assert writes == [tmp_path / "clean.wiki"]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_offline_copy_selection_shows_feedback_on_home(tmp_path: Path) -> None:
    from pypoe.tui.wiki_library import WikiCopies

    folder = tmp_path / "bundle"
    folder.mkdir()
    write_text(folder / "report.json", '{"pages":1,"source":"offline"}')
    copy = folder / "pages.jsonl.gz"
    copy.touch()

    session = Session(offline=True)
    session.wiki_cache = tmp_path / "revisions.sqlite"
    app = Shell(session=session)
    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"offline copies", "enter")
        assert isinstance(app.screen, WikiCopies)
        assert not session.wiki_copy
        await pilot.press("enter")
        assert session.wiki_copy == copy
        assert app.screen is app.home.screen
        assert "Offline copy selected." in screen_text(app)
        assert "Choose Game data" in str(app.warning.content)
        await pilot.press(*"settings", "enter")
        assert "Offline copy selected." not in screen_text(app)
        await pilot.press("escape")
        assert not app.notice.display
        assert app.warning.display


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_help_keeps_search_actions_out_of_selected_item() -> None:
    app = Shell(session=Session())
    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.press("tab")
        assert app.search.has_focus
        await pilot.press("f1")
        assert isinstance(app.screen, Readout)
        navigation, global_keys = str(app.screen.data).split("\n\n")[:2]
        assert navigation == "Navigation\nEnter Open\n↓ List\nEsc Back"
        assert "Selected item" not in str(app.screen.data)
        assert global_keys == "Global\nF1 Help\nF2 Settings\nCtrl+Q Quit"


@pytest.mark.parametrize("size", [(102, 30), (120, 36)])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_footer_stays_fixed_and_help_groups_selected_actions(
    tmp_path: Path, size: tuple[int, int]
) -> None:
    from pypoe.tui.readout import Readout
    from pypoe.tui.session import Source

    session = Session()
    session.source = Source(2, tmp_path, "1.0.0.2.8", "English")
    app = Shell(session=session)
    async with app.run_test(size=size) as pilot:
        await pilot.press(*"wiki", "enter")
        await pilot.press(*"compare gem", "enter")
        form = screen_of(app.screen, WikiTask)
        await pilot.press("home")
        footer = str(form.keys.content)
        footer_region = form.keys.region
        action_region = form.row_actions.region
        first = str(form.row_actions.content)
        await pilot.press("down", "down")
        second = str(form.row_actions.content)
        assert first
        assert second
        assert first != second
        assert str(form.keys.content) == footer
        assert form.keys.region == footer_region
        assert form.row_actions.region == action_region
        await pilot.press("up", "up")
        assert str(form.keys.content) == footer
        await pilot.press("f1")
        assert isinstance(app.screen, Readout)
        help_text = str(app.screen.data)
        selected = "\n".join(first.split("  "))
        assert "Navigation\n↑↓ Move\nEsc Back" in help_text
        assert f"Selected item\n{selected}" in help_text
        assert "Global\nF1 Help\nF2 Settings\nCtrl+Q Quit" in help_text


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_corrected_query_and_held_draft_warn_before_save_and_on_completion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from textual import events

    from pypoe.tui.runner import Result

    monkeypatch.chdir(tmp_path)
    draft = b"{{Item\n|name = Mjolner\n}}"

    async def run(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        if "find" in argv:
            return Result(0, "Other Mjölner\nMjölner\n".encode(), b"")
        if durable:
            assert "Mjölner" in argv
            write_bytes(tmp_path / "saved.wiki", draft)
        issue = "Rechecked" if durable else "Unverified"
        return Result(0, b"" if durable else draft, f"Review Mjölner · {issue}".encode())

    app = Shell(session=Session(offline=True), initial="unique", runner=run)
    async with app.run_test(size=(102, 30)) as pilot:
        await wait_workers(app)
        await pilot.press(*"mjolnex")
        for key, char in (("backspace", "\x7f"), ("r", "r"), ("enter", "\r")):
            assert app.post_message(events.Key(key, char))
        await pilot.pause()
        await wait_workers(app)
        await pilot.pause()
        browser = screen_of(app.screen, Browser)
        assert browser.actions.has_focus
        assert browser.current == ("unique", "Mjölner")
        assert "Needs review" in screen_text(app)
        assert "Unverified" in screen_text(app)
        await pilot.press("enter")
        save = screen_of(app.screen, SaveNew)
        save.destination.value = "saved.wiki"
        await pilot.press("enter", "down", "enter")
        assert "Needs review" in screen_text(app)
        assert "Rechecked" in screen_text(app)
        assert (tmp_path / "saved.wiki").read_bytes() == draft


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_settings_theme_change_refreshes_choices_headers(tmp_path: Path) -> None:
    from pypoe.tui.choices import ActionMenu
    from pypoe.tui.chrome import semantic_color
    from pypoe.tui.wiki_updates import WikiUpdates

    async def check(make: Callable[[], Screen[object]], heading: str, kind: str) -> None:
        app = Shell(session=Session(tmp_path / f"{kind}.conf"))
        async with app.run_test(size=(102, 30)) as pilot:
            screen = make()
            await app.push_screen(screen)
            await pilot.pause()
            before = rendered_color(screen, heading, icon_slot(kind))
            await toggle_setting(app, pilot, "theme")
            assert app.screen is screen
            assert app.session.theme == "contrast"
            after = rendered_color(screen, heading, icon_slot(kind))
            assert after == semantic_color(kind)
            assert after != before

    (
        await check(
            lambda: ActionMenu("Choose action", [("save", "Save", "save")]),
            "Choose action",
            "action",
        )
    )
    (await check(lambda: WikiUpdates("compare"), "Compare pages", "compare"))


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_topic_shortcuts_follow_labels_not_terminal_edges() -> None:
    from pypoe.tui.wiki_updates import WikiUpdates

    app = Shell(session=Session())
    async with app.run_test(size=(102, 30)) as pilot:
        screen = WikiUpdates("compare")
        await app.push_screen(screen)
        columns: set[int] = set()
        for size in [(102, 30), (120, 36), (144, 40), (190, 48), (250, 50)]:
            await pilot.resize_terminal(*size)
            await pilot.press("down")
            text = screen_text(app)
            assert text.index("Source: Live PoE2Wiki") < text.index("Choose a topic")
            assert text.count("Enter Configure") == 1
            assert "↑↓ Move  Type to filter" in text.splitlines()[-1]
            assert icon("open") not in text
            row = next(line for line in text.splitlines() if icon("focus") in line)
            columns.add(row.index("Enter Configure"))
            assert screen.actions.region.width <= _MAX_ACTIONS_WIDTH
        assert len(columns) == 1
        assert columns.pop() < _MAX_COLUMN_WIDTH
        await pilot.press("f1")
        help_view = screen_of(app.screen, Readout)
        assert isinstance(help_view.data, str)
        assert "Selected item\nEnter Configure" in help_view.data


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_minimal_icons_keep_state_and_persist_without_decorative_badges(
    tmp_path: Path,
) -> None:
    path = tmp_path / "preferences.toml"

    app = Shell(session=Session(path))
    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press("f2")
        menu = screen_of(app.screen, Manage)
        await pick_setting(app, pilot, "icons", "minimal")
        assert "Minimal" in screen_text(app)
        assert icon("gem") == icon("unrecognized") == " "
        assert icon("on") == "☑"
        assert icon("warning") == "!"
        await pilot.press("end", "enter")
        await pilot.pause()
        assert app.home.render_line(0).text[2:5] == "   "
        assert "Enter Open" in screen_text(app)
        await pilot.press("f2")
        await pilot.pause()
        menu = screen_of(app.screen, Manage)
        menu.actions.restore("icons")
        await pilot.press("enter")
        await pilot.pause()
        assert "Nerd Font" in screen_text(app)
        await pilot.press("escape", "escape")
        assert app.session.icons == "minimal"
    restored = Session(path)
    restored.discover()
    assert restored.icons == "minimal"


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_repeated_icon_change_refreshes_home_notice_glyph(tmp_path: Path) -> None:
    app = Shell(session=Session(tmp_path / "preferences.toml"))
    async with app.run_test(size=(102, 30)) as pilot:

        def notice_line() -> str:
            return next(
                line for line in screen_text(app).splitlines() if "Preferences saved." in line
            )

        await toggle_setting(app, pilot, "icons", presses=2)
        assert app.session.icons == "minimal"
        assert icon_slot("success") in notice_line()
        await toggle_setting(app, pilot, "icons")
        assert app.session.icons == "nerd"
        assert icon_slot("success") in notice_line()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_filtered_command_labels_have_one_effect_and_a_local_key() -> None:
    from pypoe.tui.choices import ActionMenu

    app = Shell(session=Session())
    async with app.run_test(size=(250, 48)) as pilot:
        label = "Save selected articles for a later comparison"
        menu = ActionMenu("Review options", [("save", label, ""), ("retry", "Retry", "")])
        await app.push_screen(menu)
        await pilot.pause()
        row = menu.actions.render_line(0)
        assert row.text.count(label) == 1
        assert row.text.rstrip().endswith("Enter")
        assert "[" not in row.text
        assert "]" not in row.text
        assert row.text.index("Enter") - row.text.index(label) <= len(label) + 5
        assert len({seg.style.bgcolor for seg in row if seg.style}) == 1
        await pilot.press("r", "e", "t", "down")
        assert menu.search.region.width <= _MAX_SEARCH_WIDTH
        assert "Type to filter" not in screen_text(app)
        assert "Enter" not in str(menu.keys.content)
        row = menu.actions.render_line(0).text
        assert row.count("Retry") == 1
        assert row.index("Enter") < _MAX_ENTER_ROW
        await pilot.press("f1")
        help_view = screen_of(app.screen, Readout)
        assert isinstance(help_view.data, str)
        assert "Selected item\nEnter Retry" in help_view.data


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_verification_replaces_sign_in_controls_and_cancellation_ignores_late_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from threading import Event

    from pypoe.support.bot_login import BotLogin
    from pypoe.tui.reader_login import ReaderSetup
    from pypoe.tui.session import ReaderLogin

    started, release = Event(), Event()
    checks: list[str] = []

    def check(user: str, password: str, game: int) -> ReaderLogin:
        assert game == _POE2_GAME
        checks.append(user)
        started.set()
        assert release.wait(5)
        return ReaderLogin(user, password, 500)

    def no_saved(role: BotLogin) -> None:
        del role

    monkeypatch.setattr(BotLogin, "load", no_saved)
    monkeypatch.setattr(ReaderLogin, "connect", staticmethod(check))

    app = Shell(session=Session())
    async with app.run_test(size=(102, 30)) as pilot:
        setup = ReaderSetup()
        await app.push_screen(setup)
        setup.user.value = "Example@Reader"
        setup.password.value = "test-secret"
        try:
            await pilot.press("enter", "enter", "down", "enter")
            assert await asyncio.to_thread(started.wait, 1)
            await pilot.press("enter", "down", "enter")
            text = screen_text(app)
            assert "Signing in to PoE2Wiki" in text
            assert "Example@Reader" in text
            assert "Sign in…" not in text
            assert "Remember login" not in text
            assert "Esc Cancel" in text
            assert not setup.password.value
            assert not setup.actions.display
            assert not setup.user.display
            await pilot.press("escape")
        finally:
            release.set()
        await pilot.pause()
        assert app.screen is app.home.screen
        assert not app.session.reader
        assert checks == ["Example@Reader"]


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_remembered_account_restores_once_without_blocking_navigation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from threading import Event

    from pypoe.support.bot_login import BotLogin
    from pypoe.tui.reader_login import ReaderSetup
    from pypoe.tui.session import ReaderLogin

    started, release = Event(), Event()
    checks: list[str] = []

    def check(user: str, password: str, game: int) -> ReaderLogin:
        assert game == _POE2_GAME
        checks.append(user)
        started.set()
        assert release.wait(8)
        return ReaderLogin(user, password, 500, frozenset({"edit"}))

    def load_example(role: BotLogin) -> tuple[str, str] | None:
        return ("Example@Reader", "test-secret") if role == BotLogin.READER else None

    monkeypatch.setattr(BotLogin, "load", load_example)
    monkeypatch.setattr(ReaderLogin, "connect", staticmethod(check))

    app = Shell(session=Session())
    async with app.run_test(size=(102, 30)) as pilot:
        try:
            assert await asyncio.to_thread(started.wait, 1)
            await pilot.pause()
            assert "Signing in to PoE2Wiki" in screen_text(app)
            await pilot.press(*"login", "enter")
            await pilot.pause()
            menu = screen_of(app.screen, Manage)
            assert menu.settings
            assert highlighted(menu.actions).id == "account"
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(app.screen, ReaderSetup)
            assert "Restoring saved" in screen_text(app)
            assert not app.screen.actions.display
        finally:
            release.set()
        await wait_workers(app)
        await pilot.pause()
        reader = app.session.reader
        assert reader is not None
        assert reader.user == "Example@Reader"
        assert "Edit" in screen_text(app)
        assert "test-secret" not in screen_text(app)
        await pilot.press("down", "down", "enter")
        assert app.session.reader is None
        await pilot.press("enter")
        assert "Saved account" in screen_text(app)
        assert checks == ["Example@Reader"]


@pytest.mark.parametrize("mode", ["offline", "active", "empty", "locked", "failed"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_reader_restore_skips_unavailable_credentials_and_redacts_errors(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    from pypoe.support.bot_login import BotLogin
    from pypoe.tui.session import ReaderLogin

    loads: list[str] = []
    checks: list[str] = []

    def load(role: str) -> tuple[str, str] | None:
        loads.append(role)
        if mode == "locked":
            raise ValueError("test-secret")
        return None if mode == "empty" else ("Example@Reader", "test-secret")

    def check(user: str, password: str, game: int) -> NoReturn:
        assert game == _POE2_GAME
        checks.append(user)
        raise ValueError(password)

    monkeypatch.setattr(BotLogin, "load", load)
    monkeypatch.setattr(ReaderLogin, "connect", staticmethod(check))
    monkeypatch.setenv("PYPOE_BOT_USER", "Other@Bot")
    monkeypatch.setenv("PYPOE_BOT_PASSWORD", "test-secret")

    session = Session(offline=mode == "offline")
    if mode == "active":
        session.reader = ReaderLogin("Active@Reader", "test-secret", 500)
    original = session.reader
    app = Shell(session=session)
    async with app.run_test(size=(102, 30)) as pilot:
        await wait_workers(app)
        await pilot.pause()
        assert loads == ([] if mode in {"offline", "active"} else [BotLogin.READER])
        assert checks == (["Example@Reader"] if mode == "failed" else [])
        assert session.reader is original
        assert not app.restoring_reader
        text = screen_text(app)
        assert "test-secret" not in text
        assert ("Wiki sign-in failed" in text) == (mode == "failed")


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_readout_only_offers_controls_that_apply_and_keeps_utf8_boundaries(
    tmp_path: Path,
) -> None:
    from pypoe.tui.readout import Readout

    app = Shell(session=Session(offline=True))
    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press("f1")
        help_view = screen_of(app.screen, Readout)
        assert "Page" not in screen_text(app)
        assert str(help_view.keys.content) == "Esc Back  Ctrl+Q Quit"
        await pilot.press("escape")
        document = Readout("Test", "Line\n" * 46)
        await app.push_screen(document)
        await pilot.pause()
        assert "↑↓ Scroll" in str(document.keys.content)
        assert "Page" not in str(document.keys.content)
        await pilot.resize_terminal(110, 64)
        await pilot.pause()
        assert "Scroll" not in str(document.keys.content)
        path = tmp_path / "utf8.txt"
        write_text(path, "é" * Readout.SIZE + "雪")
        file = Readout(path.name, path)
        await app.push_screen(file)
        await pilot.pause()
        assert "←→ Page" in str(file.keys.content)
        await pilot.press("right")
        assert str(file.content_text.content) == "雪"
        assert "Scroll" not in str(file.keys.content)
        await pilot.press("left")
        assert str(file.content_text.content) == "é" * Readout.SIZE
        assert "↑↓ Scroll" in str(file.keys.content)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_poe1_reader_restoration_disposes_a_late_login_after_switching_games(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from threading import Event

    from pypoe.support.bot_login import BotLogin
    from pypoe.tui.session import ReaderLogin, Source

    started, release = Event(), Event()
    result = ReaderLogin("One@Read", "one-secret", 500, game=1)

    def check(user: str, password: str, game: int) -> ReaderLogin:
        assert (user, password, game) == (result.user, result.password, result.game)
        started.set()
        assert release.wait(5)
        return result

    def load_one(role: BotLogin) -> tuple[str, str] | None:
        return ("One@Read", "one-secret") if role == BotLogin.READER_ONE else None

    monkeypatch.setattr(BotLogin, "load", load_one)
    monkeypatch.setattr(ReaderLogin, "connect", staticmethod(check))

    session = Session()
    session.source = Source(game=1)
    app = Shell(session=session)
    async with app.run_test(size=(102, 30)) as pilot:
        try:
            assert await asyncio.to_thread(started.wait, 1)
            await pilot.pause()
            assert "Signing in to PoEWiki" in screen_text(app)
            session.source = Source(game=2)
        finally:
            release.set()
        await wait_workers(app)
        assert result.closed
        assert not result.password
        assert session.reader is None
        session.source = Source(game=1)
        assert session.reader is None


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_settings_only_offers_credentials_for_the_active_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pypoe.support.bot_login import BotLogin
    from pypoe.tui.reader_login import ReaderSetup
    from pypoe.tui.session import ReaderLogin, Source

    logins: list[tuple[str, str, int]] = []

    def check(user: str, password: str, game: int) -> ReaderLogin:
        logins.append((user, password, game))
        return ReaderLogin(user, password, 50, game=game)

    monkeypatch.setattr(ReaderLogin, "connect", staticmethod(check))

    def no_saved(role: BotLogin) -> None:
        del role

    monkeypatch.setattr(BotLogin, "load", no_saved)
    for prefix in ("PYPOE", "PYPOE1"):
        monkeypatch.setenv(prefix + "_READ_USER", prefix + "@Read")
        monkeypatch.setenv(prefix + "_READ_PASSWORD", prefix + "-secret")

    session = Session()
    session.source = Source(game=1)
    app = Shell(session=session)
    urls: list[str] = []
    monkeypatch.setattr(app, "confirm_browser", urls.append)
    async with app.run_test(size=(102, 30)) as pilot:
        await wait_workers(app)
        setup = ReaderSetup()
        await app.push_screen(setup)
        await pilot.pause()
        assert setup.keyring == BotLogin.READER_ONE
        setup.action_create_password()
        assert urls == ["https://www.poewiki.net/wiki/Special:BotPasswords"]
        text = screen_text(app)
        assert "PYPOE1@Read" in text
        assert "PYPOE@Read" not in text
        assert "-secret" not in text
        setup.actions.restore("READ")
        assert setup.actions.focus()
        await pilot.press("enter")
        assert "www.poewiki.net" in screen_text(app)
        assert not logins
        await pilot.press("down", "enter")
        await wait_workers(app)
        assert logins == [("PYPOE1@Read", "PYPOE1-secret", 1)]
        assert session.reader
        assert session.reader.game == 1


@pytest.mark.parametrize(
    ("query", "key"),
    [
        ("language", "language"),
        ("high contrast", "theme"),
        ("icons", "icons"),
        ("game bundles", "artwork_bundles"),
        ("wiki account", "account"),
        ("cli reference", "reference"),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_home_setting_shortcuts_uniformly_locate_the_settings_row(
    tmp_path: Path, query: str, key: str
) -> None:
    app = Shell(session=Session(tmp_path / "preferences.conf", offline=True))
    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*query, "enter")
        await pilot.pause()
        menu = screen_of(app.screen, Manage)
        assert menu.settings
        assert highlighted(menu.actions).id == key
        assert menu.actions.has_focus


async def _check_settings_pickers(app: Shell, pilot: Pilot[None], menu: Manage) -> None:
    from pypoe.support.settings import PREFERENCE_KEYS, SETTING_LABELS
    from pypoe.tui.choices import ActionMenu
    from pypoe.tui.chrome import semantic_color

    for key in PREFERENCE_KEYS:
        menu.actions.restore(key)
        await pilot.press("enter")
        await pilot.pause()
        picker = app.screen
        assert isinstance(picker, ActionMenu)
        assert picker.heading == SETTING_LABELS[key]
        assert picker.kind == key
        assert "Enter Select" in str(picker.row_actions.content)
        options = [o.id for o in picker.actions.options if o.id]
        kinds = {picker.choice_kind(option) for option in options}
        assert len({semantic_color(kind) for kind in kinds}) == 1
        assert len({icon(kind) for kind in kinds}) == 1
        await pilot.press("escape")
        await pilot.pause()
        assert app.screen is menu


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_settings_offer_the_same_rows_pickers_and_actions_offline(tmp_path: Path) -> None:
    from pypoe.support.settings import PREFERENCE_KEYS
    from pypoe.tui.chrome import CommandLabel, NavigationLabel

    session = Session(tmp_path / "preferences.conf", offline=True)
    app = Shell(session=session)
    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"settings", "enter")
        await pilot.pause()
        menu = screen_of(app.screen, Manage)
        assert menu.settings
        assert [o.id for o in menu.actions.options if o.id] == [
            "language",
            "theme",
            "icons",
            "artwork_bundles",
            "account",
            "reference",
        ]
        for key in PREFERENCE_KEYS:
            prompt = menu.actions.get_option(key).prompt
            assert isinstance(prompt, NavigationLabel)
            assert not isinstance(prompt, CommandLabel)
        for key in ("account", "reference"):
            assert isinstance(menu.actions.get_option(key).prompt, CommandLabel)
        lines = screen_text(app).splitlines()
        bundles = next(i for i, line in enumerate(lines) if "Game bundles" in line)
        account = next(i for i, line in enumerate(lines) if "Wiki account" in line)
        assert account > bundles
        assert any("───" in line for line in lines[bundles + 1 : account])
        assert "Unavailable offline" in lines[account]
        assert "Commands and examples" in screen_text(app)
        await _check_settings_pickers(app, pilot, menu)
        menu.actions.restore("account")
        await pilot.press("enter")
        await pilot.pause()
        assert app.screen is menu
        assert "unavailable offline" in str(menu.message.content).lower()
        assert not menu.edited_settings()
        await pick_setting(app, pilot, "artwork_bundles", "download")
        assert session.artwork_download
        assert "Unsaved changes" in screen_text(app)
        await pick_setting(app, pilot, "artwork_bundles", "local")
        assert not session.artwork_download
        assert not menu.edited_settings()
        assert "Unsaved changes" not in screen_text(app)
        await pilot.press("f1")
        await pilot.pause()
        help_view = screen_of(app.screen, Readout)
        assert "apply immediately" in str(help_view.data)
        assert "Esc restores the saved values" in str(help_view.data)


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_invalid_saved_preferences_stay_dirty_until_saved_and_are_repaired(
    tmp_path: Path,
) -> None:
    from pypoe.support.settings import PREFERENCE_KEYS, Settings

    profile = tmp_path / "preferences.conf"
    data = tmp_path / "data"
    (data / "Data" / "Balance").mkdir(parents=True)
    write_text(
        profile,
        f"[Config]\nlanguage = Broken\ntheme = broken\nicons = broken\nartwork_bundles = broken\npoe2_data_dir = {data}\n",
        encoding="utf-8",
    )
    session = Session(profile, offline=True)
    session.discover()
    assert session.source.root == data.resolve()
    assert session.source.language == "English"
    assert session.theme == "wraeclast"
    assert session.icons == "nerd"
    assert not session.artwork_download
    assert session.repair_settings == set(PREFERENCE_KEYS)
    assert "Invalid saved language" in session.warning
    assert "High contrast" in session.warning
    assert "Game bundles" in session.warning
    app = Shell(session=session)
    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press("f2")
        await pilot.pause()
        menu = screen_of(app.screen, Manage)
        assert menu.edited_settings() == set(PREFERENCE_KEYS)
        assert "Unsaved changes" in screen_text(app)
        assert "Saved preferences need repair" in screen_text(app)
        await pick_setting(app, pilot, "theme", "contrast")
        assert session.theme == "contrast"
        assert session.repair_settings == set(PREFERENCE_KEYS)
        assert "Saved preferences need repair" in screen_text(app)
        await pick_setting(app, pilot, "theme", "wraeclast")
        assert session.theme == "wraeclast"
        assert session.repair_settings == set(PREFERENCE_KEYS)
        assert menu.edited_settings() == set(PREFERENCE_KEYS)
        await pilot.press("end", "enter")
        await pilot.pause()
        assert app.screen is not menu
        assert not session.repair_settings
        assert not session.warning
    saved = Settings()
    saved.load(profile)
    assert saved.get("language") == "English"
    assert saved.get("theme") == "wraeclast"
    assert saved.get("icons") == "nerd"
    assert saved.get("artwork_bundles") == "local"
    restored = Session(profile, offline=True)
    restored.discover()
    assert not restored.repair_settings
    assert not restored.warning
    assert restored.source.root == data.resolve()


@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_dirty_settings_warn_on_ctrl_q_and_cancel_keeps_changes(tmp_path: Path) -> None:
    from pypoe.tui.controls import Confirm

    path = tmp_path / "preferences.conf"
    app = Shell(session=Session(path))
    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press("f2")
        await pilot.pause()
        menu = screen_of(app.screen, Manage)
        assert "Enter Change" in screen_text(app)
        await pilot.press("down", "down", "down", "down")
        await pilot.pause()
        assert str(menu.row_actions.content) == "Enter Open"
        assert "Enter Open" in screen_text(app)
        await pilot.press("home")
        await pilot.pause()
        await pick_setting(app, pilot, "theme", "contrast")
        assert menu.edited_settings() == {"theme"}
        assert menu.unsaved_marks
        await pilot.press("end")
        await pilot.pause()
        assert str(menu.row_actions.content) == "Enter Save"
        assert "Enter Save" in screen_text(app)
        await pilot.press("home")
        await pilot.pause()
        await pilot.press("ctrl+q")
        await pilot.pause()
        dialog = screen_of(app.screen, Confirm)
        assert dialog.actions.highlighted == 0
        assert "Unsaved preference changes." in dialog.message
        assert "Quit PyPoE?" in screen_text(app)
        await pilot.press("enter")
        await pilot.pause()
        assert app.screen is menu
        assert app.is_running
        assert menu.edited_settings() == {"theme"}
        assert not path.exists()
        await pilot.press("end", "enter")
        await pilot.pause()
        assert app.screen is not menu
        assert path.exists()
