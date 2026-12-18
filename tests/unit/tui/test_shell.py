"""Exercise the shared application through its public keyboard controls."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from PyPoE.game.source import discovery
from PyPoE.tui.runner import Result
from PyPoE.tui.session import Session

if TYPE_CHECKING:
    from textual.pilot import Pilot
    from textual.widgets import OptionList

    from PyPoE.game.source.builds import PatchVersion
    from PyPoE.tui.shell import Shell

    UI = tuple[Shell, list[tuple[tuple[str, ...], bool]]]


@pytest.fixture
def session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Session:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.delenv("PYPOE2_DATA_DIR", raising=False)
    monkeypatch.setattr(discovery, "DIR", str(tmp_path / "PyPoE"))
    root = tmp_path / ".cache/pypoe2/1.2.3"
    (root / "Data/Balance").mkdir(parents=True)
    profile = tmp_path / "preferences.conf"
    _ = profile.write_text("[Config]\nlanguage = French\n")
    session = Session(profile)
    session.discover()
    return session


def test_discover_and_persist_without_writing_on_startup(
    session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert session.source.build == "1.2.3"
    assert session.source.language == "French"
    assert session.path is not None
    assert "Terminal" not in session.path.read_text()
    custom = tmp_path / "custom"
    custom.mkdir()
    _ = (custom / "manifest.json").write_text(
        json.dumps({"patch": "1.0.2", "files": {}, "tables": {}})
    )
    session.select(str(custom))
    session.recent = ["item", "gem"]
    session.persist()
    from PyPoE.support.settings import Settings

    shared = Settings()
    shared.load(session.path)
    assert shared.get("poe2_data_dir") == str(custom)
    assert shared.get("language") == "French"
    restored = Session(session.path)
    restored.discover()
    assert restored.source == session.source
    assert restored.source.build == "1.0.2"
    assert restored.recent == session.recent
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path / "absent"))
    restored.discover()
    assert restored.source.root is None
    assert "absent" in restored.warning
    monkeypatch.setenv("PYPOE2_DATA_DIR", str(tmp_path))
    restored.discover()
    assert restored.source.root == tmp_path
    assert restored.source.build is None
    assert "--patch" not in restored.source.find("gem")
    with pytest.raises(ValueError, match="known build"):
        _ = restored.source.export("gem", "Ice Nova")
    restored.select(str(tmp_path), "2.1")
    assert "2.1" in restored.source.export("table", "ItemClasses")


@pytest.fixture
def ui(session: Session) -> UI:
    pytest.importorskip("textual")
    from PyPoE.tui.shell import Shell

    calls: list[tuple[tuple[str, ...], bool]] = []

    async def runner(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        calls.append((argv, durable))
        if argv[1] == "find":
            return Result(0, b"Ice Nova\nIce Wall\nFireball\n", b"")
        if argv[1] == "inspect":
            report = {
                "report_version": 1,
                "language": "French",
                "patch": "1.2.3",
                "source": {
                    "item": {"Id": "Metadata/IceNova"},
                    "tables": {
                        "Skills": [{"text": "Éclair\u202fnoir " + "abc" * 30000 + "\u00a0fin"}]
                    },
                },
                "source_sha256": "a" * 64,
                "bundle_index_sha256": "b" * 64,
            }
            return Result(0, json.dumps(report, ensure_ascii=False, indent=2).encode(), b"")
        if argv[:2] == ("build", "download"):
            (Path(argv[-1]) / argv[argv.index("--patch") + 1]).mkdir(parents=True, exist_ok=True)
        if "--output" in argv:
            _ = Path(argv[argv.index("--output") + 1]).write_text("draft")
            return Result(0, b"", b"")
        return Result(0, b"{{Item\n |name = Ice Nova\n |gem_description = [[Cold]] damage\n}}", b"")

    return Shell(session=session, runner=runner), calls


async def settle(app: Shell, pilot: Pilot[None]) -> None:
    await pilot.pause()
    await app.workers.wait_for_complete()
    await pilot.pause()


@pytest.mark.parametrize("size", [(102, 30), (140, 38)])
async def test_home_search_inspect_export_and_resume(
    ui: UI, size: tuple[int, int], tmp_path: Path
) -> None:
    app, calls = ui

    async with app.run_test(size=size) as p:
        assert not calls
        assert app.home.has_focus
        await p.press("enter", "enter")
        await settle(app, p)
        browser = app.screen
        assert browser.search.has_focus
        await p.press(*"nova", "enter")
        await settle(app, p)
        assert browser.actions.has_focus
        assert browser.details.display
        assert "Cold damage" in str(browser.body.content)
        assert [argv[1] for argv, _ in calls] == ["find", "export"]
        for argv, durable in calls:
            assert not durable
            assert "--offline" in argv
            assert "French" in argv
            assert "1.2.3" in argv
        await p.press(*"json", "enter")
        await settle(app, p)
        assert len(app.screen.data) > 2 * app.screen.SIZE
        source = app.screen.data
        assert source.startswith('{\n  "report_version": 1,\n')
        assert r"Éclair\u202fnoir " + "abc" * 30000 + r"\u00a0fin" in source
        await p.press("right")
        assert app.screen.index == 1
        assert "pypoe gem inspect" not in app.screen.data
        await p.press("escape", "end", "enter")
        assert app.screen.data.count("pypoe gem inspect") == 1
        await p.press("escape", "home", "down", "enter")
        assert "{{Item" in app.screen.data
        await p.press("escape", "home", "enter")
        target = tmp_path / "draft.wiki"
        app.screen.destination.value = str(target)
        await p.press("enter")
        assert not target.exists()
        await p.press("down", "enter")
        assert calls[-1][1]
        assert target.read_text() == "draft"
        await p.press("escape", "escape", "escape")
        assert not browser.search.value
        assert browser.search.has_focus
        await p.press("escape")
        assert app.home.has_focus
        await p.press("enter", "enter")
        await settle(app, p)
        assert not app.screen.search.value
        assert sum(argv[1] == "find" for argv, _ in calls) == 1


async def test_home_global_search_and_language_switch(ui: UI) -> None:
    app, calls = ui

    async with app.run_test(size=(120, 36)) as p:
        await p.press("enter", "end", "enter")
        await settle(app, p)
        assert len(app.screen.filtered) == 12
        await p.press("escape", *"settings", "enter", "enter", *"German", "enter", "escape")
        assert app.session.source.language == "French"
        await p.press(*"settings", "enter", "enter", *"German", "enter", "end", "enter")
        await settle(app, p)
        assert app.session.source.language == "German"
        from PyPoE.support.settings import Settings

        shared = Settings()
        shared.load(app.session.path)
        assert shared.get("language") == "German"
        await p.press(*"base", "enter")
        await settle(app, p)
        assert app.screen.kind == "item"
        app.screen.search.value = "Metadata/Items/Test"
        await settle(app, p)
        assert "--id" in calls[-1][0]
        assert "German" in calls[-1][0]


async def test_verify_is_immediate_download_requires_confirmation(ui: UI) -> None:
    app, calls = ui

    async with app.run_test(size=(120, 36)) as p:
        await p.press(*"build", "enter")
        data = app.screen
        data.actions.highlighted = data.actions.get_option_index("verify")
        await p.press("enter")
        await settle(app, p)
        argv, durable = calls.pop()
        assert not durable
        assert argv[:3] == ("build", "verify", "--offline")
        assert "1.2.3" in argv
        await p.press("escape")
        data.actions.highlighted = data.actions.get_option_index("specific")
        await p.press("enter")
        data.field.value = "1.3.0"
        await p.press("enter")
        assert data.mode == "confirm"
        assert not calls
        await p.press("up", "enter")
        assert data.mode == "menu"
        assert not calls
        data.actions.highlighted = data.actions.get_option_index("specific")
        await p.press("enter")
        data.field.value = "1.3.0"
        await p.press("enter", "down", "enter")
        await settle(app, p)
        argv, durable = calls.pop()
        assert durable
        assert argv[:2] == ("build", "download")
        assert app.session.source.build == "1.3.0"
        await p.press("escape", "escape")
        app.session.offline = True
        await p.press(*"build", "enter")
        assert not {"latest", "specific"}.intersection(o.id for o in app.screen.actions.options)


async def test_version_lookup_does_not_authorize_download(
    ui: UI, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PyPoE.game.source import fetch
    from PyPoE.game.source.builds import PatchVersion

    app, calls = ui
    lookups = []

    def latest(game: int) -> PatchVersion:
        lookups.append(game)
        return PatchVersion("1.3.0")

    monkeypatch.setattr(fetch, "latest_build", latest)

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"build", "enter")
        data = app.screen
        data.actions.highlighted = data.actions.get_option_index("latest")
        await pilot.press("enter", "up", "enter")
        assert app.screen is data
        assert not lookups
        assert not calls
        await pilot.press("enter", "down", "enter")
        await settle(app, pilot)
        assert len(lookups) == 1
        assert not calls
        assert data.mode == "confirm"
        assert data.confirmation.highlighted_option.id == "cancel"
        await pilot.press("enter")
        assert not calls
        assert data.mode == "menu"


async def test_first_run_and_source_change_return_to_search(ui: UI, tmp_path: Path) -> None:
    from PyPoE.tui.session import Source

    app, calls = ui
    app.session.source = Source()
    second = tmp_path / ".cache/pypoe2/1.2.4"
    (second / "Data/Balance").mkdir(parents=True)

    async with app.run_test(size=(120, 36)) as p:
        await p.press(*"gems", "enter")
        assert not calls
        assert app.screen.actions.has_focus
        await p.press("enter")
        await settle(app, p)
        assert app.screen.kind == "gem"
        assert "1.2.4" in calls[-1][0]
        await p.press(
            *"ice", "escape", "escape", *"build", "enter", "down", "enter", *"gems", "enter"
        )
        await settle(app, p)
        assert app.screen.search.value == ""
        assert app.screen.source.build == "1.2.3"
        assert "1.2.3" in calls[-1][0]
        await p.press("enter", *"technical", "enter")
        assert "1.2.3" in app.screen.data


async def test_no_data_bundled_alias_search_works_offline(session: Session) -> None:
    pytest.importorskip("textual")
    from PyPoE.tui.browser import Browser
    from PyPoE.tui.session import Source
    from PyPoE.tui.shell import Shell

    session.source = Source()
    session.offline = True
    app = Shell(session=session)

    async with app.run_test(size=(120, 36)) as p:
        await p.press(*"unique", "enter")
        await settle(app, p)
        browser = app.screen
        assert isinstance(browser, Browser)
        browser.search.value = "Aerisvane's Wings"
        await settle(app, p)
        assert browser.current == ("unique", "Pledge of Absolution")
        assert browser.ready


async def test_bottom_search_from_home_and_browser(ui: UI) -> None:
    app, _ = ui

    async with app.run_test(size=(120, 36)) as p:
        assert app.search.region.y >= app.home.region.bottom
        await p.press(*"wiki", "enter")
        assert app.screen.heading == "Wiki"
        await p.press("escape", "escape")
        await p.press(*"ice")
        assert app.search.has_focus
        assert app.search.value == "ice"
        await p.press("escape")
        assert app.home.has_focus
        assert not app.search.value
        await p.press(*"nova", "enter")
        await settle(app, p)
        browser = app.screen
        assert browser.kind == "all"
        assert browser.search.value == "nova"
        assert browser.search.region.y >= browser.matches.region.bottom
        assert browser.search.region.bottom <= browser.keys.region.y
        await p.resize_terminal(102, 30)
        await p.pause()
        assert browser.search.region.height == 3
        assert browser.matches.region.height >= 5


async def test_gem_names_keep_their_color_in_selected_rows_and_preview(ui: UI) -> None:
    from PyPoE.tui.chrome import RESOURCE_COLORS

    app, calls = ui

    def assert_teal(widget: OptionList, line: int, name: str) -> None:
        segment = next(s for s in widget.render_line(line) if name in s.text)
        assert segment.style.color is not None
        assert segment.style.color.get_truecolor().hex == RESOURCE_COLORS["gem"]

    async with app.run_test(size=(135, 32)) as pilot:
        await pilot.press(*"gems", "enter", *"ice")
        await settle(app, pilot)
        browser = app.screen
        assert_teal(browser.matches, 0, "Ice Nova")
        assert_teal(browser.matches, 1, "Ice Wall")
        assert "Ice Nova" not in str(browser.body.content)
        assert str(browser.status.content) == "Local draft"
        assert str(browser.matches.border_title) == "2 matches"
        before = list(calls)
        await pilot.press("space", "n")
        await settle(app, pilot)
        assert str(browser.matches.border_title) == "1 match"
        await pilot.press("enter")
        assert not browser.matches.display
        assert_teal(browser.status, 0, "Ice Nova")
        assert calls == before


async def test_published_card_and_local_export_are_distinct(
    ui: UI, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io

    from PIL import Image
    from textual.widgets import Static

    from PyPoE.tui import wiki_card

    class Picture(Static):
        image = None

    data = io.BytesIO()
    Image.new("RGB", (32, 32)).save(data, "PNG")
    titles = []
    urls = []

    async def capture(title: str) -> bytes:
        titles.append(title)
        return data.getvalue()

    app, _ = ui
    app.image_widget = Picture
    monkeypatch.setattr(wiki_card, "capture", capture)
    monkeypatch.setattr(app, "open_url", urls.append)

    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.press(*"gems", "enter", *"nova")
        await settle(app, pilot)
        view = app.screen
        assert view.ready
        assert titles == ["Ice Nova"]
        assert not urls
        assert view.picture.display
        assert not view.body.display
        assert "Published card" in str(view.status.content)
        assert view.picture.image.getvalue() == data.getvalue()
        await pilot.press("enter")
        await settle(app, pilot)
        assert view.actions.has_focus
        assert titles == ["Ice Nova"]
        await pilot.press(*"browser", "enter", "enter")
        assert not urls
        await pilot.press(*"browser", "enter", "down", "enter")
        await pilot.press(*"local text", "enter")
        assert urls == ["https://www.poe2wiki.net/wiki/Ice_Nova"]
        assert not view.picture.display
        assert view.body.display
        assert "Local draft" in str(view.status.content)
        await pilot.press("escape", "enter")
        await settle(app, pilot)
        assert app.screen is view
        assert view.body.display
        assert titles == ["Ice Nova"]
        await pilot.press(*"card", "enter")
        await settle(app, pilot)
        assert view.picture.display
        await pilot.press(*"wikitext", "enter")
        assert titles == ["Ice Nova"]
        assert "{{Item" in app.screen.data
        await pilot.press("escape", "escape", "slash", "x")
        assert not view.picture.display
        assert view.picture.image is None


@pytest.mark.parametrize("offline", [False, True])
async def test_unavailable_wiki_does_not_replace_local_preview(
    ui: UI, monkeypatch: pytest.MonkeyPatch, offline: bool
) -> None:
    from textual.widgets import Static

    from PyPoE.tui import wiki_card

    async def capture(title: str) -> bytes:
        assert not offline
        raise ValueError("missing card")

    app, _ = ui
    app.session.offline = offline
    app.image_widget = Static
    monkeypatch.setattr(wiki_card, "capture", capture)

    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.press(*"gems", "enter", *"nova", "enter")
        await settle(app, pilot)
        view = app.screen
        assert view.body.display
        assert view.ready
        assert not view.picture.display
        assert ("missing card" in view.diagnostics) is not offline


async def test_search_keeps_literal_rank_alias_deduplication_and_compact_fallback(ui: UI) -> None:
    app, _ = ui
    names = ["Cracked Mirror", "Pendant", "Pendant", "Mirror", "M-i-r-r-o-r"]
    app.session.names[app.session.source, "unique"] = names
    app.session.aliases = {"Old Mirror": "Pendant", "Mirror II": "Pendant"}

    async with app.run_test(size=(120, 36)) as pilot:
        await pilot.press(*"unique", "enter")
        await settle(app, pilot)
        browser = app.screen
        for query, expected in (
            ("mirror", ["Mirror", "Cracked Mirror", "Pendant"]),
            ("mi_rr-or", ["Cracked Mirror", "Mirror", "M-i-r-r-o-r"]),
            (" ", names),
        ):
            browser.search.value = query
            await settle(app, pilot)
            assert [name for _, name in browser.filtered] == expected


async def test_all_streams_groups_preserving_selection_and_deferred_enter(ui: UI) -> None:
    app, _ = ui
    release = asyncio.Event()
    previews = []

    async def runner(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        _ = durable
        if argv[1] == "find":
            if argv[0] == "gem":
                _ = await release.wait()
            return Result(0, b"Ice Nova\n", b"")
        previews.append(argv[0])
        return Result(0, b"{{Item\n |name = Ice Nova\n}}", b"")

    app.runner = runner
    app.initial = "all"
    async with app.run_test(size=(120, 36)) as pilot:
        view = app.screen
        await pilot.press("i", "c", "e", "enter")
        assert not view.loaded
        assert view.filtered
        assert not previews
        assert "Esc Cancel" in str(view.keys.content)
        await pilot.press("escape")
        assert not view.submitted
        assert view.search.value == "ice"
        await pilot.press("enter")
        release.set()
        await settle(app, pilot)
        assert view.actions.has_focus
        assert view.current == ("gem", "Ice Nova")
        assert previews == ["gem"]
        release.clear()
        app.session.names.clear()
        view.search.value = ""
        view.reload()
        await pilot.pause()
        await pilot.press("down")
        selected = view.current
        assert selected
        assert selected[0] != "gem"
        release.set()
        await settle(app, pilot)
        assert view.current == selected == view.filtered[view.matches.highlighted]


async def test_large_list_keeps_logical_navigation_and_lazy_labels(ui: UI) -> None:
    from PyPoE.tui.browser import _label

    app, _ = ui
    app.session.names[app.session.source, "item"] = [f"Item {i}" for i in range(3000)]
    app.initial = "item"

    _label.cache_clear()
    async with app.run_test(size=(106, 31)) as pilot:
        await pilot.pause()
        view = app.screen
        assert view.matches.option_count == 3000
        assert _label.cache_info().misses < 100
        await pilot.press("down", "end")
        assert view.current == ("item", "Item 2999")
        await pilot.press("home")
        assert view.current == ("item", "Item 0")


async def test_login_search_opens_settings_and_operational_shortcuts_are_inert(
    ui: UI, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PyPoE.support.bot_login import BotLogin
    from PyPoE.tui.manage import Manage
    from PyPoE.tui.reader_login import ReaderSetup

    monkeypatch.setattr(BotLogin, "load", lambda _: None)
    app, calls = ui

    async with app.run_test(size=(102, 30)) as p:
        await p.press("f3", "f4", "ctrl+p")
        assert app.home.has_focus
        await p.press(*"login", "enter")
        await p.pause()
        menu = app.screen
        assert isinstance(menu, Manage)
        assert menu.settings
        assert menu.actions.highlighted_option.id == "account"
        assert not calls
        await p.press("enter")
        await p.pause()
        assert isinstance(app.screen, ReaderSetup)
        await p.press("escape")
        assert app.screen is menu


async def test_cards_autoload_without_a_setting_and_manual_loading_requires_consent(
    ui: UI, monkeypatch: pytest.MonkeyPatch
) -> None:
    from textual.widgets import Static

    from PyPoE.tui import wiki_card
    from PyPoE.tui.controls import Confirm
    from PyPoE.tui.session import Session

    app, _ = ui
    app.image_widget = Static
    attempts = []

    async def capture(title: str) -> bytes:
        attempts.append(title)
        raise ValueError("missing card")

    monkeypatch.setattr(wiki_card, "capture", capture)

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"settings", "enter")
        menu = app.screen
        assert not {"cards", "wiki"} & {o.id for o in menu.actions.options}
        await pilot.press("escape")
        await pilot.press(*"gems", "enter", *"nova", "enter")
        await settle(app, pilot)
        view = app.screen
        assert "Ice Nova" in attempts
        assert view.body.display
        assert not view.picture.display
        await pilot.press(*"card", "enter")
        await settle(app, pilot)
        assert isinstance(app.screen, Confirm)
        await pilot.press("escape")
        assert app.screen is view
        assert not view.picture.display
        restored = Session(app.session.path)
        restored.discover()
        assert not hasattr(restored, "load_cards")


@pytest.mark.parametrize("leave", [True, False])
async def test_delayed_preview_autoloads_card(
    ui: UI, monkeypatch: pytest.MonkeyPatch, leave: bool
) -> None:
    import io

    from PIL import Image
    from textual.widgets import Static

    from PyPoE.tui import wiki_card

    data = io.BytesIO()
    Image.new("RGB", (32, 32)).save(data, "PNG")
    captured = []

    async def capture(title: str) -> bytes:
        captured.append(title)
        return data.getvalue()

    app, _ = ui
    app.image_widget = Static
    monkeypatch.setattr(wiki_card, "capture", capture)
    original = app.runner
    started, release = asyncio.Event(), asyncio.Event()

    async def delayed(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        if argv[1] == "export":
            started.set()
            _ = await release.wait()
        return await original(argv, durable=durable)

    app.runner = delayed

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"gems", "enter", *"nova", "enter")
        _ = await asyncio.wait_for(started.wait(), timeout=3)
        view = app.screen
        assert view.actions.has_focus
        if leave:
            await pilot.press("escape")
        release.set()
        await settle(app, pilot)
        if leave:
            assert app.screen is view
            assert view.matches.has_focus
        assert view.ready
        assert view.picture.display
        assert not view.body.display
        assert captured == ["Ice Nova"]


async def test_quick_input_and_paste_filter_before_selecting(ui: UI) -> None:
    from textual import events

    from PyPoE.tui.wiki_updates import WikiTask, WikiUpdates

    app, calls = ui

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press("down", "enter", "down")
        menu = app.screen
        assert isinstance(menu, WikiUpdates)
        current = menu.actions.highlighted
        _ = app.post_message(events.Paste("no such topic"))
        await pilot.pause()
        assert menu.search.has_focus
        assert menu.search.value == "no such topic"
        assert "Esc Clear" in str(menu.keys.content)
        assert "Enter" not in str(menu.keys.content)
        await pilot.press("enter", "down")
        assert menu.search.has_focus
        assert menu.actions.option_count == 0
        await pilot.press("escape")
        assert menu.actions.has_focus
        assert menu.actions.highlighted == current
        for char in "draft passive":
            _ = app.post_message(events.Key("space" if char == " " else char, char))
        _ = app.post_message(events.Key("enter", "\r"))
        await pilot.pause()
        form = app.screen
        assert isinstance(form, WikiTask)
        assert form.topic == "passive"
        assert form.export
        await pilot.press("escape")
        assert app.screen is menu
        assert menu.search.value == "draft passive"
        await pilot.press("escape")
        assert menu.actions.highlighted == current
        assert not calls


async def test_f2_opens_settings_from_main_screens(ui: UI) -> None:
    from PyPoE.tui.manage import Manage

    app, calls = ui

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press("f2")
        assert isinstance(app.screen, Manage)
        assert app.screen.settings
        [menu] = [s for s in app.screen_stack if isinstance(s, Manage)]
        await pilot.press("f2")
        assert app.screen is menu
        assert app.screen_stack.count(menu) == 1
        await pilot.press("escape")
        await pilot.press(*"gems", "enter")
        await settle(app, pilot)
        browser = app.screen
        await pilot.press("f2")
        assert isinstance(app.screen, Manage)
        assert app.screen.settings
        await pilot.press("escape")
        assert app.screen is browser
        await pilot.press("escape")
        await pilot.press(*"wiki", "enter")
        wiki = app.screen
        before = len(calls)
        await pilot.press("f2")
        assert isinstance(app.screen, Manage)
        assert app.screen.settings
        await pilot.press("escape")
        assert app.screen is wiki
        assert len(calls) == before


async def test_language_picker_starts_on_saved_language_and_clear_restores_it(ui: UI) -> None:
    from PyPoE.tui.choices import ActionMenu

    app, _ = ui

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"settings", "enter", "enter")
        menu = app.screen
        assert isinstance(menu, ActionMenu)
        assert menu.actions.highlighted_option.id == "French"
        assert "F2 Settings" not in str(menu.keys.render())
        await pilot.press("f2")
        assert app.screen is menu
        await pilot.press("slash", "g", "e", "r")
        assert menu.actions.highlighted_option.id == "German"
        await pilot.press("escape")
        assert menu.actions.highlighted_option.id == "French"
        await pilot.press("enter")
        assert app.session.source.language == "French"
        assert not app.session.changed_preferences()


async def test_home_shortcuts_share_their_menu_context_and_never_toggle(ui: UI) -> None:
    from textual import events

    from PyPoE.tui.manage import Manage
    from PyPoE.tui.wiki_updates import WikiTask, WikiUpdates

    app, calls = ui

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press("end")
        _ = app.post_message(events.Paste("draft passive"))
        await pilot.pause()
        assert app.home.highlighted_option.id == "draft:passive"
        await pilot.press("escape")
        assert app.home.highlighted_option.id == "settings"
        _ = app.post_message(events.Paste("draft passive"))
        await pilot.pause()
        await pilot.press("enter")
        form = app.screen
        assert isinstance(form, WikiTask)
        assert form.export
        assert form.topic == "passive"
        await pilot.press("escape")
        wiki = app.screen
        assert isinstance(wiki, WikiUpdates)
        assert wiki.heading == "Export"
        assert wiki.actions.highlighted_option.id == "draft:passive"
        await pilot.press("escape")
        assert app.home.highlighted_option.id == "export"
        previous = app.session.preferences()
        await pilot.press(*"contrast", "enter")
        menu = app.screen
        assert isinstance(menu, Manage)
        assert menu.settings
        assert menu.actions.highlighted_option.id == "theme"
        assert app.session.preferences() == previous
        assert not calls
        await pilot.press("escape")
        assert app.home.highlighted_option.id == "settings"


def test_home_search_only_offers_available_wiki_tasks(session: Session) -> None:
    pytest.importorskip("textual")
    from PyPoE.tui.session import Source
    from PyPoE.tui.shell import destinations

    session.source = Source(game=1)
    session.offline = True
    targets = {key for key, _, _ in destinations(session)}
    assert {
        "draft:mod",
        "draft:item",
        "draft:gem",
        "copies",
        "history",
        "compare:gem",
        "compare:map",
    } <= targets
    assert {
        "setting:language",
        "setting:theme",
        "setting:icons",
        "setting:artwork_bundles",
        "setting:account",
        "setting:reference",
    } <= targets
    assert not {"setting:wiki", "setting:cards", "compare:implicit", "compare:data"} & targets


async def test_pending_preview_tracks_count_without_moving_the_list_or_restarting(ui: UI) -> None:
    from PyPoE.tui.browser import Browser

    app, calls = ui
    release = asyncio.Event()
    app.initial = "gem"
    app.session.names[app.session.source, "gem"] = ["Ice Nova", "Ice Wall"]

    async def delayed(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        _ = durable
        calls.append(argv)
        _ = await release.wait()
        return Result(0, b"{{Item\n |name = Ice Nova\n}}", b"")

    app.runner = delayed

    async with app.run_test(size=(102, 30)) as pilot:
        view = app.screen
        assert isinstance(view, Browser)
        height = view.matches.size.height
        await pilot.press(*"ice")
        assert "2 matches" in str(view.matches.border_title)
        assert view.matches.size.height == height
        original = view.matches.highlighted_option
        await pilot.press("space", "n")
        assert view.matches.highlighted_option is original
        assert "1 match" in str(view.matches.border_title)
        assert not view.ready
        assert view.matches.size.height == height
        release.set()
        await settle(app, pilot)
        assert view.ready
        assert view.matches.size.height == height
        assert len(calls) == 1
        await pilot.press("z")
        assert view.matches.option_count == view.matches.virtual_size.height == 0
        assert not view.ready
        assert not view.current


async def test_identical_names_keep_separate_click_targets(ui: UI) -> None:
    from PyPoE.tui.browser import Browser

    app, _ = ui
    app.initial = "gem"
    app.session.names[app.session.source, "gem"] = ["Ice Nova", "Ice Nova", "Fireball"]

    async with app.run_test(size=(120, 36)) as pilot:
        view = app.screen
        assert isinstance(view, Browser)
        assert view.matches.option_count == 3
        for index in range(3):
            _ = await pilot.click("#matches", offset=(8, index + 1))
            await settle(app, pilot)
            assert view.matches.highlighted == index
            assert view.current == view.filtered[index]
            assert view.matches.has_focus
            assert not view.details.has_focus
            await pilot.press("enter")
            assert view.actions.has_focus
            await pilot.press("escape")


async def test_failed_index_can_retry_and_open_a_draft_without_losing_the_query(ui: UI) -> None:
    from PyPoE.tui.browser import Browser

    app, _ = ui
    app.initial = "gem"
    attempts = 0

    async def flaky(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        _ = durable
        nonlocal attempts
        if argv[1] == "find":
            attempts += 1
            if attempts == 1:
                return Result(1, b"", b"Build not ready")
            return Result(0, b"Ice Nova\n", b"")
        return Result(0, b"{{Item\n |name = Ice Nova\n}}", b"")

    app.runner = flaky

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"ice")
        view = app.screen
        assert isinstance(view, Browser)
        assert view.failures
        assert "Enter Retry loading names" in str(view.keys.render())
        await pilot.press("enter")
        await settle(app, pilot)
        assert app.screen is view
        assert attempts == 2
        assert view.ready
        assert not view.failures
        assert view.search.value == "ice"
        assert "Esc Clear" in str(view.keys.content)
        await pilot.press("enter")
        assert view.actions.has_focus
        assert view.action_filter.display
        await pilot.press("s")
        await pilot.pause()
        assert view.action_filter.has_focus
        assert view.action_filter.value == "s"
        assert "↓ Actions" in str(view.keys.content)
        rendered = str(view.keys.render())
        assert "Enter" in rendered
        assert "Enter Choose" not in rendered
        assert "Save as…" not in rendered
        await pilot.press("escape")
        await pilot.pause()
        assert view.actions.has_focus
        assert not view.action_filter.value
        await pilot.press("escape", "slash")
        assert view.search.has_focus
        assert view.search.value == "ice"


async def test_resource_search_matches_cli_ranking_and_preserves_spelling(ui: UI) -> None:
    from PyPoE.support.names import matching_names

    app, _ = ui
    names = ["Bleed I", "Bleeding Concoction", "Ice Nova", "Old Éclair", "Éclair"]
    app.session.names[app.session.source, "gem"] = names
    app.initial = "gem"

    async with app.run_test(size=(102, 30)) as pilot:
        for query in ("bleedi", "nova ice", "eclair ", "ice", "Bleed I"):
            app.screen.search.value = query
            await settle(app, pilot)
            assert [name for _, name in app.screen.filtered] == matching_names(names, query, "gem")


async def test_save_suggests_unused_file_and_preserves_focus(ui: UI, tmp_path: Path) -> None:
    app, calls = ui
    app.initial = "gem"
    original = tmp_path / "Ice Nova.wiki"
    _ = original.write_text("manual edits")

    async with app.run_test(size=(102, 30)) as pilot:
        await settle(app, pilot)
        browser = app.screen
        await pilot.press(*"nova", "enter")
        await settle(app, pilot)
        await pilot.press("enter")
        dialog = app.screen
        assert dialog.destination.value == "Ice Nova (2).wiki"
        assert "Enter Review" in str(dialog.keys.content)
        await pilot.press("tab")
        assert dialog.messages.has_focus
        assert "Enter Review" not in str(dialog.keys.content)
        await pilot.press("tab", "enter", "tab")
        assert dialog.messages.has_focus
        assert dialog.confirmation.highlighted == 0
        assert "Tab Actions" in str(dialog.keys.content)
        await pilot.press("tab")
        assert dialog.confirmation.has_focus
        assert not any(durable for _, durable in calls)
        await pilot.press("down", "enter")
        await settle(app, pilot)
        assert (tmp_path / "Ice Nova (2).wiki").read_text() == "draft"
        await pilot.press("escape")
        assert browser.actions.has_focus
        assert browser.search.value == "nova"
        await pilot.press("enter", *"custom.wiki")
        assert app.screen.destination.value == "custom.wiki"
        await pilot.press("escape")
        assert browser.actions.has_focus
        assert original.read_text() == "manual edits"


async def test_cli_reference_uses_actual_parser_help_in_one_step_without_dispatch(
    ui: UI, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PyPoE.cli.frontend import _parser
    from PyPoE.tui.manage import Manage
    from PyPoE.tui.reference import CLIReference

    app, calls = ui
    monkeypatch.setattr("PyPoE.cli.frontend.run", lambda *_: pytest.fail("unexpected dispatch"))

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"cli reference", "enter")
        await pilot.pause()
        menu = app.screen
        assert isinstance(menu, Manage)
        assert menu.settings
        assert menu.actions.highlighted_option.id == "reference"
        await pilot.press("enter")
        await pilot.pause()
        reference = app.screen
        assert isinstance(reference, CLIReference)
        assert reference.actions.option_count == len(list(_parser().command_index())) + 1
        await pilot.press(*"wiki publish", "enter")
        assert "Usage: pypoe wiki publish" in app.screen.data
        assert "--sha256" in app.screen.data
        assert not calls
        await pilot.press("escape")
        assert app.screen is reference
        assert reference.search.value == "wiki publish"
        reference.search.value = "pypoe item find --help"
        await pilot.pause()
        assert [row.id for row in reference.actions.options] == ["item find"]
        await pilot.press("escape", "home", "enter")
        assert "--offline" in app.screen.data
        await pilot.press("escape", "escape", "escape")
        assert app.home.highlighted_option.id == "settings"
        await pilot.press("enter", "end", "enter")
        assert isinstance(app.screen, CLIReference)
        assert not calls


async def test_settings_change_reloads_the_search_and_replaces_stale_actions(ui: UI) -> None:
    from PyPoE.tui.browser import Browser

    app, calls = ui

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"gems", "enter")
        await settle(app, pilot)
        browser = app.screen
        assert isinstance(browser, Browser)
        await pilot.press(*"nova", "enter")
        await settle(app, pilot)
        await pilot.press("f2", "enter", *"German", "enter", "end", "enter")
        await settle(app, pilot)
        assert app.screen is browser
        assert browser.source == app.session.source
        assert browser.source.language == "German"
        assert browser.search.has_focus
        assert browser.search.value == "nova"
        assert browser.ready
        assert [argv[1] for argv, _ in calls[-2:]] == ["find", "export"]
        assert all("German" in argv for argv, _ in calls[-2:])
        await pilot.press("enter")
        await settle(app, pilot)
        assert browser.ready
        assert "German" in calls[-1][0]
        await pilot.press("enter")
        assert "German" in str(app.screen.spec)
        assert not any(durable for _, durable in calls)


async def test_settings_change_updates_wiki_draft_and_preserves_folder(
    ui: UI, tmp_path: Path
) -> None:
    app, calls = ui

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"draft gem", "enter")
        form = app.screen
        form.set_folder(tmp_path / "my drafts")
        await pilot.press("f2", "enter", *"German", "enter", "end", "enter")
        assert app.screen is form
        assert form.language == "German"
        assert form.output == tmp_path / "my drafts"
        assert not calls
        assert "German" in form.request().argv


async def test_game_data_prompts_return_to_the_same_action_and_use_the_entered_folder(
    ui: UI, tmp_path: Path
) -> None:
    app, calls = ui
    folder = tmp_path / "another build"
    folder.mkdir()
    _ = (folder / "manifest.json").write_text(
        json.dumps({"patch": "1.0.2", "files": {}, "tables": {}})
    )

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press(*"game data", "enter", "end", "enter")
        menu = app.screen
        assert menu.field.has_focus
        assert "Review download" in str(menu.keys.content)
        await pilot.press("escape")
        assert menu.actions.highlighted_option is menu.actions.get_option("specific")
        menu.actions.restore("folder")
        await pilot.press("enter")
        assert str(menu.field.border_title) == "Game or build folder"
        menu.field.value = f'"{folder}"'
        await pilot.press("enter")
        assert app.screen is app.home.screen
        assert app.session.source.root == folder
        assert not calls
        assert "poe2_data_dir" not in app.session.path.read_text()


async def test_home_and_browse_share_resource_names_aliases_and_search_scope(ui: UI) -> None:
    from PyPoE.cli.resources import RESOURCES
    from PyPoE.tui.shell import browse_rows

    app, _ = ui

    async with app.run_test(size=(102, 30)) as pilot:
        await pilot.press("enter")
        menu = app.screen
        expected = [key for key, _, _ in browse_rows()]
        assert expected == [*RESOURCES, "all"] == [o.id for o in menu.actions.options]
        await pilot.press(*"uniques")
        assert "Unique items" in str(menu.actions.highlighted_option.prompt)
        await pilot.press("escape", "escape", *"uniques")
        assert app.home.highlighted_option is app.home.get_option("unique")
        await pilot.press("escape", *"all resources")
        assert [o.id for o in app.home.options].count("all") == 1
        await pilot.press("enter")
        await settle(app, pilot)
        assert app.screen.kind == "all"
        assert not app.screen.search.value


async def test_home_and_wiki_return_the_same_ranked_tasks_even_when_menu_terms_match(
    ui: UI,
) -> None:
    from PyPoE.tui.wiki_updates import WikiUpdates

    app, calls = ui

    async with app.run_test(size=(102, 30)) as pilot:
        _ = app.search.focus()
        expected = {}
        for query in ("draft", "compare", "draft gem", "compare gems", "wiki item", "artwork"):
            app.search.value = query
            await pilot.pause()
            rows = [
                o.id for o in app.home.options if o.id != "all" and not o.id.startswith("setting:")
            ]
            assert len(rows) == len(set(rows))
            expected[query] = rows
        assert expected["artwork"][0] == "artwork"
        assert expected["draft"][0] == "export"
        assert "draft:gem" in expected["draft"]
        assert expected["compare"][0] == "compare"
        assert "compare:gem" in expected["compare"]
        await pilot.press("escape", "down", "down", "tab", "enter")
        wiki = app.screen
        assert isinstance(wiki, WikiUpdates)
        await pilot.press("slash")
        for query, rows in expected.items():
            wiki.search.value = query
            await pilot.pause()
            assert [o.id for o in wiki.actions.options] == rows
        assert not calls


@pytest.mark.parametrize("size", [(102, 30), (165, 48)])
async def test_browser_panes_stay_fixed_and_actions_keep_the_preview(
    ui: UI, size: tuple[int, int]
) -> None:
    from textual import events

    app, calls = ui
    app.initial = "gem"

    async with app.run_test(size=size) as pilot:
        await settle(app, pilot)
        view = app.screen

        def borders() -> tuple[object, ...]:
            choices = view.actions if view.actions.display else view.matches
            field = view.action_filter if view.actions.display else view.search
            assert view.matches.display != view.actions.display
            assert view.search.display != view.action_filter.display
            return (
                choices.region,
                view.details.region,
                view.status.region,
                field.region,
                view.keys.region,
            )

        def visible() -> str:
            return "\n".join(line.text for line in view._compositor.render_strips())

        initial = borders()
        await pilot.press(*"ice")
        await settle(app, pilot)
        assert visible().count("Ice Nova") == 1
        assert initial == borders()
        selected = view.matches.highlighted_option
        before = list(calls)
        await pilot.press("enter")
        assert view.actions.has_focus
        assert initial == borders()
        assert visible().count("Save as…") == visible().count("Ice Nova") == 1
        assert visible().count("Enter") == 1
        await pilot.press("down", "down")
        _ = app.post_message(events.Paste("not an action"))
        await pilot.pause()
        assert initial == borders()
        assert "Enter" not in visible()
        await pilot.press("escape")
        assert view.actions.highlighted_option.id == "artwork"
        _ = app.post_message(events.Paste("wiki text"))
        await pilot.pause()
        assert visible().count("View wikitext") == 1
        assert initial == borders()
        await pilot.press("enter")
        assert "{{Item" in app.screen.data
        await pilot.press("escape", "escape")
        assert view.matches.has_focus
        assert view.search.value == "ice"
        assert view.matches.highlighted_option is selected
        assert calls == before
        assert borders() == initial
        await pilot.press("slash", "z")
        assert "No matches" in visible()
        assert initial == borders()
        assert not view.actions.display
        assert not view.current


def test_persist_restores_selected_build_without_manifest(session: Session, tmp_path: Path) -> None:
    custom = tmp_path / "buildonly"
    custom.mkdir()
    session.select(str(custom), "1.2.3.4")
    session.persist()
    restored = Session(session.path)
    restored.discover()
    assert restored.source.root == custom
    assert restored.source.build == "1.2.3.4"


def test_search_option_keeps_backslashes() -> None:
    pytest.importorskip("textual")
    from PyPoE.tui.browser import SearchOption, SearchRow

    option = SearchOption(("unique", r"Path\Name"), mixed=False)
    assert isinstance(option.prompt, SearchRow)
    assert option.prompt.label == r"Path\Name"


async def test_settings_theme_toggle_refreshes_header_icon(ui: UI) -> None:
    from PyPoE.tui.chrome import semantic_color
    from PyPoE.tui.icons import icon_slot
    from PyPoE.tui.manage import Manage

    from . import pick_setting, rendered_color

    app, _ = ui
    async with app.run_test(size=(102, 30)) as pilot:
        menu = Manage(settings=True)
        await app.push_screen(menu)
        await pilot.pause()
        before = rendered_color(menu, "Settings", icon_slot("settings"))
        _ = await pick_setting(app, pilot, "theme", "contrast")
        after = rendered_color(menu, "Settings", icon_slot("settings"))
        assert after == semantic_color("settings")
        assert after != before
