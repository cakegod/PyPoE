"""Exercise live asset navigation with a simulated account and local PNGs only."""

import asyncio
import hashlib
import json
import shutil
from unittest.mock import Mock

import pytest
from PIL import Image

from PyPoE.game.source.builds import DEFAULT_BUILD
from PyPoE.wiki.poe2.publishing.update_api import API_URL, WikiAPI

from . import action_label, highlighted, rendered_color, toggle_setting

pytest.importorskip("textual")


@pytest.fixture
def editor(tmp_path, monkeypatch):
    from PyPoE.tui.session import ReaderLogin, Session, Source
    from PyPoE.tui.shell import Shell

    monkeypatch.chdir(tmp_path)
    session = Session(tmp_path / "prefs.ini")
    session.source = Source(2, tmp_path, DEFAULT_BUILD.value)
    api = Mock(spec=WikiAPI)
    api.image_for_sha1.return_value = None
    api.session = Mock()
    api.reader_name = "Editor"
    session.reader = ReaderLogin("Editor@test", "secret", 50, frozenset({"edit", "upload"}), api)
    return Shell(session=session), api


@pytest.fixture
def folder(tmp_path):
    output = tmp_path / "art"
    images = output / "images"
    images.mkdir(parents=True)
    rows = []
    for name, state in [("Key.png", "missing"), ("Orb.png", "missing"), ("Gem.png", "different")]:
        path = images / name
        Image.new("RGBA", (10, 8), {"Orb.png": "blue", "Gem.png": "red"}.get(name, "green")).save(
            path
        )
        rows.append(
            {
                "name": name,
                "status": state,
                "sources": [["Art/Icon.dds", "inventory_icon"]],
                "owners": ["Example"],
                "remote_sha1": None if state == "missing" else "b" * 40,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "sha1": hashlib.sha1(path.read_bytes(), usedforsecurity=False).hexdigest(),
            }
        )
    (output / "plan.json").write_text(
        json.dumps(
            {
                "format": 1,
                "wiki": API_URL,
                "build": DEFAULT_BUILD.value,
                "files": rows,
                "issues": [],
                "revisions": {},
            }
        )
    )
    return output


def test_offline_preview_filter_and_mark_only_missing(editor, folder):
    from PyPoE.tui.asset_review import AssetReview

    app, api = editor
    app.session.offline = True

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            review = AssetReview(folder)
            await app.push_screen(review)
            await pilot.pause(0.2)
            assert review.picture.display and "10 x 8" in str(review.details.border_title)
            await pilot.press("tab", "enter")
            assert review.marked == {"Key.png", "Orb.png"}
            assert "No uploads" in str(review.header.context.content)
            assert all(action.id != "upload" for action in review.actions.options)
            await pilot.press("g", "e", "m", "down", "space")
            assert review.current["name"] == "Gem.png" and "Gem.png" not in review.marked
            await pilot.press("escape", "tab", "enter")
            assert not review.marked
            api.upload_png.assert_not_called()

    asyncio.run(exercise())


def test_confirm_only_marked_files_and_verify(editor, folder):
    from PyPoE.tui.asset_review import AssetReview
    from PyPoE.tui.controls import Confirm

    app, api = editor
    api.snapshots.return_value = {}

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            review = AssetReview(folder)
            await app.push_screen(review)
            api.file_states.side_effect = [{"Key.png": None}, {"Key.png": review.rows[0]["sha1"]}]
            await pilot.press("space", "tab", "enter")
            assert isinstance(app.screen, Confirm)
            assert "Key.png" in app.screen.message and "Orb.png" not in app.screen.message
            await pilot.press("enter")
            api.enable_edits.assert_not_called()
            await pilot.press("enter", "down", "enter")
            await pilot.pause()
            assert not app.write_task and review.verified == {"Key.png"} and not review.marked
            api.upload_png.assert_called_once_with(
                "Key.png", (folder / "images/Key.png").read_bytes(), DEFAULT_BUILD.value
            )
            api.save.assert_not_called()

    asyncio.run(exercise())


def test_partial_failure_retains_only_unverified_marks(editor, folder):
    from PyPoE.tui.asset_review import AssetReview

    app, api = editor
    api.snapshots.return_value = {}

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            review = AssetReview(folder)
            await app.push_screen(review)
            api.file_states.side_effect = [
                {"Key.png": None, "Orb.png": None},
                {"Key.png": review.rows[0]["sha1"], "Orb.png": None},
            ]
            await pilot.press("tab", "enter", "up", "enter", "down", "enter")
            await pilot.pause()
            assert review.verified == {"Key.png"} and review.marked == {"Orb.png"}
            assert "Cannot verify" in str(review.status.content)
            assert api.upload_png.call_count == 2

    asyncio.run(exercise())


def test_wiki_artwork_saved_offline(editor, folder):
    from PyPoE.tui.artwork import Artwork
    from PyPoE.tui.asset_review import AssetReview
    from PyPoE.tui.shell import destinations

    app, api = editor
    app.session.offline = True

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            app.navigate("wiki")
            await pilot.pause()
            assert ("artwork", "Open saved artwork") in [
                (k, label) for k, label, _ in destinations(app.session)
            ]
            await pilot.press("slash", *"saved artwork")
            assert app.screen.actions.highlighted_option.id == "artwork"
            await pilot.press("enter")
            assert isinstance(app.screen, Artwork)
            form = app.screen
            form.output.value = str(folder)
            await pilot.press("ctrl+r")
            assert "Offline" in str(form.status.content)
            assert not form.controls.display
            await pilot.press("enter")
            assert isinstance(app.screen, AssetReview)
            api.snapshots.assert_not_called()
            api.file_states.assert_not_called()

    asyncio.run(exercise())


def test_one_step_live_check_uses_active_login_and_no_upload(editor, folder, monkeypatch):
    from PyPoE.tui import artwork
    from PyPoE.tui.asset_review import AssetReview

    app, api = editor
    api.snapshots.return_value = {"Key": Mock(missing=False)}

    def stage(api, root, patch, output, pages, **kwargs):
        shutil.copytree(folder, output)

    preview = Mock(side_effect=stage)
    monkeypatch.setattr(artwork, "stage_assets", preview)

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            await pilot.press(*"artwork", "enter")
            form = app.screen
            assert isinstance(form, artwork.Artwork)
            form.titles.value = "Key | Key"
            await pilot.press("enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            assert isinstance(app.screen, AssetReview)
            api.snapshots.assert_called_once_with(["Key"], images=set())
            assert preview.call_args.kwargs["links"] == set()
            assert preview.call_args.args[0] is api
            assert not preview.call_args.kwargs["allow_download"]
            assert preview.call_args.kwargs["keep_identical"]
            await pilot.press("escape")
            assert app.screen is form and form.titles.has_focus
            api.enable_edits.assert_not_called()
            api.upload_png.assert_not_called()

    asyncio.run(exercise())


def test_review_artwork_only_for_checked_proposals(editor, tmp_path, folder, monkeypatch):
    from PyPoE.tui import artwork
    from PyPoE.tui.asset_review import AssetReview
    from PyPoE.tui.review import ReviewScreen
    from PyPoE.wiki.poe2.publishing.release.review import Decision, Review

    app, api = editor
    preview = Mock(
        side_effect=lambda api, root, patch, output, pages, **kwargs: shutil.copytree(
            folder, output
        )
    )
    monkeypatch.setattr(artwork, "stage_assets", preview)
    path = tmp_path / "plan.jsonl"
    review = Review(
        tmp_path,
        report={
            "build": DEFAULT_BUILD.value,
            "topics": ["gems"],
            "mode": "preview",
            "completed": True,
        },
    )
    with path.open("wb") as file:
        for name in ["Ice", "Fire"]:
            line = (
                json.dumps({"title": name, "after": "new " + name, "before": "old"}) + "\n"
            ).encode()
            review.changes.append(
                Decision(name, "update", path, file.tell(), "gems", hashlib.sha256(line).digest())
            )
            file.write(line)

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            screen = ReviewScreen(review, 0, history=True, marked={review.changes[1]})
            await app.push_screen(screen)
            await pilot.pause()
            actions = screen.batch_actions
            await pilot.press("tab", "down", "down", "enter")
            assert len(screen.chosen) == 2 and action_label(actions) == "Unmark all"
            await pilot.press("enter")
            assert not screen.chosen and action_label(actions) == "Mark all"
            await pilot.press("up", *"unmatched")
            assert "artwork" not in {o.id for o in actions.options}
            await pilot.press("tab")
            assert actions.has_focus and not highlighted(actions).disabled
            await pilot.press("up")
            assert screen.search.has_focus
            await pilot.press("escape", "tab", *"ice upda")
            assert screen.search.has_focus and screen.entries == [review.changes[0]]
            await pilot.press("escape", "down", "space", *"Ice")
            assert action_label(actions, "show") == "Show 1 hidden mark"
            assert action_label(actions, "artwork").endswith("all marks")
            await pilot.press("tab", "end", "up")
            assert actions.has_focus and highlighted(actions).id == "artwork"
            assert "Local bundles only" in str(actions.get_option("artwork").prompt)
            await pilot.press("f2")
            app.screen.actions.restore("artwork_bundles")
            await pilot.press("enter", "end", "enter")
            assert app.screen is screen and actions.highlighted_option is actions.get_option(
                "artwork"
            )
            assert "Download missing bundles" in str(actions.get_option("artwork").prompt)
            await pilot.press("enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            assert isinstance(app.screen, AssetReview)
            assert preview.call_args.kwargs["allow_download"]
            assert preview.call_args.kwargs["proposals"] == [("Fire", "new Fire")]
            await pilot.press("escape")
            assert app.screen is screen and actions.has_focus
            assert screen.search.value == "Ice" and actions.highlighted_option.id == "artwork"
            original = path.read_bytes()
            path.write_text("changed")
            await pilot.press("enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            assert isinstance(app.screen, artwork.Artwork)
            assert "changed" in str(app.screen.status.content)
            preview.assert_called_once()
            assert app.screen.controls.has_focus
            assert (
                app.screen.controls.highlighted_option.prompt.label == "Retry artwork check online"
            )
            path.write_bytes(original)
            await pilot.press("enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            assert isinstance(app.screen, AssetReview)
            assert preview.call_count == 2
            await pilot.press("escape")
            assert app.screen is screen and actions.highlighted_option.id == "artwork"
            api.upload_png.assert_not_called()
            api.snapshots.assert_not_called()

    asyncio.run(exercise())


def test_shared_png_select_one_name_and_reuse_after_upload(editor, folder):
    from PyPoE.tui.asset_review import AssetReview

    app, api = editor
    path = folder / "plan.json"
    plan = json.loads(path.read_text())
    key, orb, _ = plan["files"]
    key["owners"] = ["First", "Second"]
    orb.update(sha1=key["sha1"], sha256=key["sha256"])
    (folder / "images" / orb["name"]).write_bytes((folder / "images" / key["name"]).read_bytes())
    path.write_text(json.dumps(plan))
    api.snapshots.return_value = {}
    api.file_states.side_effect = [{"Key.png": None}, {"Key.png": key["sha1"]}]

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            review = AssetReview(folder)
            await app.push_screen(review)
            assert not review.actions.visible and not review.actions.can_focus and not review.marked
            assert "Space Use name" in str(review.hint.content)
            details = review.description(review.current)
            assert "2 references" in details and "Same PNG: Orb.png" in details
            assert "1 distinct PNG" in str(review.info.content)
            await pilot.press("space", "down")
            assert "Selected: Key.png" in review.description(orb)
            assert "Space Switch name" in str(review.hint.content)
            assert all(o.id != "toggle" for o in review.actions.options)
            assert "(*) Shared 1" in str(review.matches.get_option("Key.png").prompt)
            assert "( ) Shared 1" in str(review.matches.get_option("Orb.png").prompt)
            await pilot.press("space")
            assert review.marked == {"Orb.png"}
            await pilot.press("space")
            assert not review.marked
            await pilot.press("space", *"key", "down")
            assert review.hidden == {"Orb.png"}
            await pilot.press("space", "escape")
            assert review.marked == {"Key.png"} and not review.hidden
            await pilot.press("down")
            await pilot.press("tab", "enter", "down", "enter")
            await pilot.pause()
            assert review.verified == {"Key.png"}
            assert "Reuse existing File:Key.png" in review.description(orb)
            await pilot.press("space")
            assert not review.marked and api.upload_png.call_count == 1

    asyncio.run(exercise())


def test_upload_actions_toggle_all_reveal_hidden_and_guard_unsent_marks(editor, folder):
    from PyPoE.tui.asset_review import AssetReview
    from PyPoE.tui.controls import Confirm

    app, api = editor

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            screen = AssetReview(folder)
            await app.push_screen(screen)
            await pilot.pause()
            actions = screen.actions

            def borders():
                return (
                    screen.matches.region,
                    screen.details.region,
                    actions.region,
                    screen.keys.region,
                )

            layout = borders()
            assert "Space Mark" in str(screen.hint.content)
            await pilot.press("space")
            assert borders() == layout
            assert "Space Unmark" in str(screen.hint.content)
            await pilot.press("tab")
            assert actions.has_focus and screen.marked == {"Key.png"}
            assert [o.id for o in actions.options] == ["upload", "toggle"]
            await pilot.press("down", "space")
            assert screen.marked == {"Key.png"}
            await pilot.press("enter")
            assert screen.marked == {"Key.png", "Orb.png"}
            assert action_label(actions) == "Unmark all"
            await pilot.press("enter")
            assert not screen.marked and action_label(actions) == "Mark all"
            assert borders() == layout
            await pilot.press("shift+tab", "space", "o", "r", "b", "down")
            assert screen.hidden == {"Key.png"}
            assert [o.id for o in actions.options] == ["show"]
            await pilot.press("tab", "enter")
            assert app.screen is screen and not screen.hidden and not screen.search.value
            await pilot.press("tab", "enter")
            assert isinstance(app.screen, Confirm) and "Key.png" in app.screen.message
            await pilot.press("escape", "escape")
            assert isinstance(app.screen, Confirm) and "unmarked" in app.screen.message
            await pilot.press("escape")
            assert screen.marked == {"Key.png"}
            api.upload_png.assert_not_called()

    asyncio.run(exercise())


@pytest.mark.parametrize("status", ["pixel_match", "pixel_mismatch"])
def test_wiki_presence_never_offers_existing_file_as_missing(editor, folder, status):
    from PyPoE.tui.asset_review import AssetReview

    app, _ = editor
    path = folder / "plan.json"
    data = json.loads(path.read_text())
    for row, state in zip(data["files"], (status, "unavailable", "different"), strict=True):
        row.update(status=state, remote_sha1="a" * 40)
    path.write_text(json.dumps(data))

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            screen = AssetReview(folder)
            await app.push_screen(screen)
            assert "All files on wiki · No replacements" in str(screen.info.content)
            assert all(screen.file_label(r).startswith("On wiki") for r in screen.rows)
            if status == "pixel_match":
                assert "Same pixels" in screen.description(screen.rows[0])
                assert "!" not in str(screen.info.content)
            else:
                assert "1 with different pixels" in str(screen.info.content)
                assert screen.file_label(screen.rows[0]) == "On wiki !"
                assert "will not be overwritten" in screen.description(screen.rows[0])
            assert "Pixels not checked" in screen.description(screen.rows[-1])
            assert not screen.actions.display and not screen.actions.option_count
            await pilot.press("space")
            assert not screen.marked

    asyncio.run(exercise())


def test_proposed_draft_never_requires_an_existing_wiki_page(editor, folder, monkeypatch):

    from PyPoE.tui import artwork
    from PyPoE.tui.asset_review import AssetReview

    app, api = editor

    def stage(api, root, patch, output, pages, **kwargs):
        assert not pages
        assert kwargs["proposals"] == [("New item", "{{Item}}")]
        shutil.copytree(folder, output)

    monkeypatch.setattr(artwork, "stage_assets", stage)

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            folders = set()
            home = app.screen
            for _ in range(2):
                await app.push_screen(artwork.Artwork(title="New item", draft="{{Item}}"))
                await pilot.pause()
                if app.write_task:
                    await app.write_task
                await pilot.pause()
                assert isinstance(app.screen, AssetReview)
                folders.add(app.screen.folder)
                await pilot.press("escape")
                assert app.screen is home
            assert len(folders) == 2 and all(path.parent == app.session.reports for path in folders)
            api.snapshots.assert_not_called()
            api.upload_png.assert_not_called()

    asyncio.run(exercise())


def test_click_name_previews_click_box_toggles_only_that_file(editor, folder):
    from PyPoE.tui.asset_review import AssetReview

    app, api = editor

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            screen = AssetReview(folder)
            await app.push_screen(screen)
            await pilot.pause()
            rows = screen._compositor.render_strips()
            y, line = next((y, row.text) for y, row in enumerate(rows) if "Orb.png" in row.text)
            await pilot.click(offset=(line.index("Orb.png"), y))
            assert app.screen is screen and not screen.marked
            assert screen.current["name"] == "Orb.png"
            for i, expected in enumerate([{"Orb.png"}, set()]):
                await pilot.click(offset=(line.index("[ ]") + i, y))
                assert screen.marked == expected
            api.upload_png.assert_not_called()

    asyncio.run(exercise())


def test_mouse_can_toggle_multiple_files_from_action_list(editor, folder):
    from PyPoE.tui.asset_review import AssetReview

    app, api = editor

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            screen = AssetReview(folder)
            await app.push_screen(screen)
            await pilot.pause()
            for label, marks in [("Mark all", {"Key.png", "Orb.png"}), ("Unmark all", set())]:
                lines = screen._compositor.render_strips()
                y, line = next(
                    (y, row.text)
                    for y, row in enumerate(lines)
                    if label in row.text and "Space" not in row.text
                )
                await pilot.click(offset=(line.index(label), y))
                assert screen.marked == marks
            api.upload_png.assert_not_called()

    asyncio.run(exercise())


def test_bundle_switch_persists_without_saving_unrelated_changes(editor):
    from PyPoE.tui.artwork import Artwork
    from PyPoE.tui.session import Session

    app, api = editor
    session = app.session
    session.path.write_text("[Config]\nlanguage = French\n[Terminal]\nicons = minimal\n")

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            session.theme = "contrast"  # Pre-existing session change outside Settings
            form = Artwork()
            await app.push_screen(form)
            await pilot.pause()
            assert [o.id for o in form.controls.options] == ["check", "open"]
            for previous in [False, True]:
                assert session.artwork_download is previous
                assert session.artwork_bundle_label in str(form.controls.get_option("check").prompt)
                await pilot.press("f2")
                settings = app.screen
                settings.actions.restore("artwork_bundles")
                await pilot.press("enter", "escape")
                assert session.artwork_download is previous
                assert app.screen is form
                await pilot.press("f2")
                settings = app.screen
                settings.actions.restore("artwork_bundles")
                await pilot.press("enter")
                assert session.artwork_bundle_label in str(
                    settings.actions.highlighted_option.prompt
                )
                await pilot.press("end", "enter")
                assert app.screen is form and form.titles.has_focus
                assert session.artwork_bundle_label in str(form.controls.get_option("check").prompt)
                restored = Session(session.path)
                restored.discover()
                assert restored.artwork_download is not previous
                assert restored.icons == "minimal" and restored.source.language == "French"
                assert restored.theme == "wraeclast" and "theme" in session.changed_preferences()
                assert "poe2_data_dir" not in session.path.read_text()
            api.snapshots.assert_not_called()

    asyncio.run(exercise())


def test_settings_theme_change_refreshes_browser_header_and_actions(editor):
    from PyPoE.tui.browser import Browser
    from PyPoE.tui.chrome import semantic_color
    from PyPoE.tui.icons import icon_slot
    from PyPoE.tui.runner import Result

    app, api = editor
    session = app.session

    async def run(argv, **kwargs):
        return Result(0, b"{{Item\n|name = Ice Nova\n}}\n", b"")

    app.runner = run
    app.gems = None
    for kind in ("gem", "item", "unique", "table"):
        session.names[(session.source, kind)] = ["Ice Nova", "Ice Crash"] if kind == "gem" else []
    screen = Browser("all")

    async def exercise():
        async with app.run_test(size=(120, 36)) as pilot:
            await app.push_screen(screen)
            await app.workers.wait_for_complete()
            await pilot.pause()
            await pilot.press("i", "c", "e")
            await app.workers.wait_for_complete()
            await pilot.pause()
            await pilot.press("down", "down")
            await pilot.pause()
            selected = screen.filtered.index(("gem", "Ice Crash"))
            assert screen.matches.highlighted == selected
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert screen.search.value == "ice"
            assert screen.current == ("gem", "Ice Crash")

            def colors():
                return (
                    rendered_color(screen, "All resources", icon_slot("all")),
                    rendered_color(screen, "Save as…", "Save as…"),
                )

            before = colors()
            assert before == (semantic_color("all"), semantic_color("save"))
            await toggle_setting(app, pilot, "theme")
            assert app.screen is screen and session.theme == "contrast"
            assert screen.search.value == "ice"
            assert screen.current == ("gem", "Ice Crash")
            assert screen.matches.highlighted == selected
            after = colors()
            assert after == (semantic_color("all"), semantic_color("save"))
            assert after != before
            await pilot.press("escape")
            await pilot.pause()
            assert screen.matches.display and screen.search.display
            assert screen.search.value == "ice"
            assert screen.matches.highlighted == selected
            row = next(
                line for line in screen._compositor.render_strips() if "Ice Crash" in line.text
            )
            badge = next(item for item in row if icon_slot("gem") in item.text)
            assert badge.style is not None and badge.style.color is not None
            assert badge.style.color.get_truecolor().hex == semantic_color("gem")

    asyncio.run(exercise())
    api.snapshots.assert_not_called()


def test_settings_theme_change_refreshes_artwork_and_asset_review(editor, folder):
    from PyPoE.tui.artwork import Artwork
    from PyPoE.tui.asset_review import AssetReview
    from PyPoE.tui.chrome import semantic_color
    from PyPoE.tui.icons import icon_slot

    app, _ = editor
    app.session.offline = True

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            artwork = Artwork()
            await app.push_screen(artwork)
            await pilot.pause()
            before = rendered_color(artwork, "Open saved artwork", icon_slot("wiki"))
            await toggle_setting(app, pilot, "theme")
            assert app.screen is artwork and app.session.theme == "contrast"
            after = rendered_color(artwork, "Open saved artwork", icon_slot("wiki"))
            assert after == semantic_color("wiki") and after != before
            await pilot.press("escape")
            await pilot.pause()
            assert app.screen is not artwork
            assets = AssetReview(folder)
            await app.push_screen(assets)
            await pilot.pause()
            before = rendered_color(assets, "Wiki artwork", icon_slot("wiki"))
            await toggle_setting(app, pilot, "theme")
            assert app.screen is assets and app.session.theme == "wraeclast"
            after = rendered_color(assets, "Wiki artwork", icon_slot("wiki"))
            assert after == semantic_color("wiki") and after != before

    asyncio.run(exercise())


def test_theme_and_icon_change_refresh_proposed_artwork_retry(editor):
    from PyPoE.tui.artwork import Artwork
    from PyPoE.tui.chrome import semantic_color
    from PyPoE.tui.icons import icon_slot

    app, _ = editor

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            artwork = Artwork(title="New item", draft="{{Item}}", build="other")
            await app.push_screen(artwork)
            await pilot.pause()
            assert artwork.controls.display
            assert action_label(artwork.controls) == "Retry artwork check online"
            before = rendered_color(
                artwork, "Retry artwork check online", "Retry artwork check online"
            )
            old_icon = icon_slot("run")
            await toggle_setting(app, pilot, "theme")
            assert app.screen is artwork and app.session.theme == "contrast"
            after = rendered_color(
                artwork, "Retry artwork check online", "Retry artwork check online"
            )
            assert after == semantic_color("run") and after != before
            await toggle_setting(app, pilot, "icons", presses=2)
            assert app.screen is artwork and app.session.icons == "minimal"
            line = next(
                line
                for line in artwork._compositor.render_strips()
                if "Retry artwork check online" in line.text
            )
            assert old_icon not in line.text

    asyncio.run(exercise())


def test_proposed_artwork_check_runs_after_returning_from_settings(editor):
    from PyPoE.tui.artwork import Artwork

    app, _ = editor

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            artwork = Artwork(title="New item", draft="{{Item}}", build="other")
            await app.push_screen(artwork)
            await pilot.press("f2")
            assert app.screen is not artwork
            await pilot.pause()
            await pilot.press("escape")
            await pilot.pause()
            assert app.screen is artwork
            assert artwork.controls.display
            assert action_label(artwork.controls) == "Retry artwork check online"
            assert "matching PoE 2 build" in str(artwork.status.content)

    asyncio.run(exercise())


def test_only_settings_changes_artwork_policy_and_action_keeps_focus(editor):
    from PyPoE.tui.browser import Browser
    from PyPoE.tui.runner import Result
    from PyPoE.tui.shell import destinations

    app, api = editor

    async def run(argv, **kwargs):
        return Result(0, b"{{Item\n|name = Ice Nova\n}}", b"")

    app.runner = run
    app.gems = None
    app.session.names[app.session.source, "gem"] = ["Ice Nova"]

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            menu = Browser("gem")
            await app.push_screen(menu)
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            await pilot.press("down", "down", "f2")
            settings = app.screen
            ids = [row.id for row in settings.actions.options if row.id not in {"cancel", "save"}]
            indexed = [key for key, _, _ in destinations(app.session) if key.startswith("setting:")]
            assert indexed == [f"setting:{key}" for key in ids]
            settings.actions.restore("artwork_bundles")
            await pilot.press("enter", "end", "enter")
            assert app.screen is menu and menu.actions.highlighted_option.id == "artwork"
            assert app.session.artwork_download and "Download missing" in str(
                menu.actions.highlighted_option.prompt
            )
            app.session.offline = True
            assert not any(
                key in {"setting:account", "setting:artwork_bundles"}
                for key, _, _ in destinations(app.session)
            )
            api.file_states.assert_not_called()
            api.snapshots.assert_not_called()

    asyncio.run(exercise())


def test_quit_warns_once_for_all_nested_reviews_and_cancel_preserves_both(editor, folder):
    from PyPoE.tui.asset_review import AssetReview
    from PyPoE.tui.controls import Confirm
    from PyPoE.tui.review import ReviewScreen
    from PyPoE.wiki.poe2.publishing.release.review import Review

    app, api = editor

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            articles = ReviewScreen(Review(folder), 0)
            await app.push_screen(articles)
            articles.chosen.add(Mock())
            art = AssetReview(folder)
            await app.push_screen(art)
            await pilot.press("space", "ctrl+q")
            dialog = app.screen
            assert isinstance(dialog, Confirm) and dialog.actions.highlighted == 0
            assert (
                "article marks" in dialog.message
                and "1 artwork file will be unmarked" in dialog.message
            )
            await pilot.press("ctrl+q")
            assert app.screen is dialog
            await pilot.press("enter")
            assert app.screen is art and art.marked == {"Key.png"} and articles.chosen
            await pilot.press("escape")
            assert "article marks" not in app.screen.message
            await pilot.press("down", "enter")
            assert app.screen is articles and articles.chosen
            api.upload_png.assert_not_called()

    asyncio.run(exercise())


@pytest.mark.parametrize("offline", [True, False])
def test_open_saved_artwork_is_separate_from_online_check(editor, folder, offline):
    from PyPoE.tui.artwork import Artwork
    from PyPoE.tui.asset_review import AssetReview
    from PyPoE.tui.choices import LocalPath
    from PyPoE.tui.controls import SingleInput

    app, api = editor
    app.session.offline = offline

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            form = Artwork()
            await app.push_screen(form)
            await pilot.pause()
            if offline:
                assert list(form.query(SingleInput)) == [form.output]
                assert form.output.has_focus and not form.output.value
                assert "Enter Open saved" in str(form.hint.content)
                await pilot.press("enter")
                assert form.status.has_class("error") and "Choose a local" in str(
                    form.status.content
                )
            else:
                assert form.titles.has_focus and "Enter Check artwork online" in str(
                    form.hint.content
                )
                form.titles.value = "Do not check this page"
                await pilot.press("shift+tab", "down")
                assert form.controls.highlighted_option is form.controls.get_option("open")
                await pilot.press("enter")
                assert isinstance(app.screen, LocalPath)
            app.focused.value = f'"{folder / "plan.json"}"'
            await pilot.press("enter")
            assert isinstance(app.screen, AssetReview) and app.screen.folder == folder
            await pilot.pause()
            header = next(
                row.text
                for row in app.screen._compositor.render_strips()
                if "Wiki artwork" in row.text
            )
            assert "Saved preview · Not refreshed" in header and DEFAULT_BUILD.value in header
            assert ("No uploads" in header) is offline
            assert ("Review upload" in app.screen.help_text) is not offline
            api.snapshots.assert_not_called()
            api.file_states.assert_not_called()

    asyncio.run(exercise())


def test_artwork_filter_navigation_matches_article_review(editor, folder):
    from PyPoE.tui.asset_review import AssetReview
    from PyPoE.tui.readout import Readout

    app, _ = editor

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            screen = AssetReview(folder)
            await app.push_screen(screen)
            await pilot.press("down", "space", "slash", "escape")
            assert app.screen is screen and not screen.search.display
            await pilot.press("tab", *"key miss", "enter")
            assert isinstance(app.screen, Readout) and "Key.png" in app.screen.data
            await pilot.press("escape", "escape")
            assert screen.current["name"] == "Orb.png" and screen.matches.has_focus
            await pilot.press(*"nothing", "enter")
            assert screen.search.has_focus and not screen.current
            assert "Tab Actions" in str(screen.keys.content)
            assert any("0 of 3 files" in line.text for line in screen._compositor.render_strips())
            await pilot.press("tab")
            assert screen.actions.has_focus and screen.actions.highlighted_option.id == "show"
            assert action_label(screen.actions) == "Show 1 hidden mark"
            await pilot.press("enter")
            assert not screen.search.display and screen.matches.has_focus
            assert screen.current["name"] == "Orb.png"

    asyncio.run(exercise())


def test_verified_does_not_claim_an_upload_if_file_appeared_in_the_meantime(editor, folder):
    from PyPoE.tui.asset_review import AssetReview

    app, api = editor
    api.snapshots.return_value = {}

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            screen = AssetReview(folder)
            await app.push_screen(screen)
            api.file_states.return_value = {"Key.png": screen.current["sha1"]}
            await pilot.press("space", "tab", "enter")
            assert app.screen.label == "Upload 1 file"
            await pilot.press("down", "enter")
            if app.write_task:
                await app.write_task
            await pilot.pause()
            assert screen.file_label(screen.current) == "Verified"
            assert "Verified 1 file on" in str(screen.status.content)
            await pilot.press("enter")
            assert f"Wiki SHA-1: {screen.current['sha1']}" in app.screen.data
            api.upload_png.assert_not_called()
            api.enable_edits.assert_not_called()

    asyncio.run(exercise())


def test_source_notes_can_be_read_even_without_any_file_rows(editor, folder):
    from PyPoE.tui.asset_review import AssetReview
    from PyPoE.tui.readout import Readout

    app, _ = editor
    path = folder / "plan.json"
    data = json.loads(path.read_text())
    data.update(files=[], issues=[["Example", "No source for this page"]])
    path.write_text(json.dumps(data))

    async def exercise():
        async with app.run_test(size=(102, 30)) as pilot:
            screen = AssetReview(folder)
            await app.push_screen(screen)
            await pilot.pause()
            assert screen.actions.has_focus and highlighted(screen.actions).id == "notes"
            await pilot.press("enter")
            assert isinstance(app.screen, Readout) and "Example: No source" in app.screen.data

    asyncio.run(exercise())
