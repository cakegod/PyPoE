"""Use the terminal's real offline subprocess and inspect durable results on disk."""

import asyncio
import json
from pathlib import Path

import pytest

from PyPoE.game.source.manifest import download_needed
from PyPoE.tui.runner import LIMIT
from PyPoE.tui.session import Session, Source

pytestmark = pytest.mark.slow


@pytest.fixture
def editor(poe_path, game_build, tmp_path, monkeypatch):
    pytest.importorskip("textual")
    from PyPoE.tui.shell import Shell

    root = Path(poe_path).resolve()
    if download_needed(root):
        pytest.skip("Requires a complete scoped cache.")
    monkeypatch.chdir(tmp_path)

    def open_editor(game, build):
        if game_build != build:
            pytest.skip(f"Requires PoE {game} {build}.")
        session = Session(tmp_path / "profile.ini", offline=True)
        session.source = Source(game, root, build)
        return Shell(session=session)

    return open_editor


async def run_action(app, pilot, search, folder, *, snapshot=None):
    await pilot.press("f4", *"wiki", "enter", "slash", *search, "enter")
    form = app.screen
    form.output.value = str(folder)
    if snapshot:
        form.snapshot.value = str(snapshot)
        if form.topic == "data":
            await pilot.press("f7")
    await pilot.press("f5")
    if app.write_task:
        await app.write_task
    await pilot.pause()
    assert not form.busy and app.screen is not form, str(form.status.content)
    return form


@pytest.mark.parametrize("topic", ["module", "data"])
def test_pinned_editor_retains_drafts_diffs_and_partial_reports(editor, tmp_path, topic):
    from PyPoE.tui.review import Pages, ReviewScreen

    app = editor(2, "1.0.0.2.8")
    drafts = tmp_path / "offline drafts"
    saved = tmp_path / "wiki.jsonl"
    saved.write_text(
        json.dumps(
            {"title": "Other", "page_id": 1, "revision": 1, "text": "Text", "server_time": "now"}
        )
    )
    tables = topic == "data"

    async def exercise():
        async with app.run_test(size=(80, 22)) as pilot:
            search = "export game tables" if tables else "export packs"
            await run_action(app, pilot, search, drafts)
            assert isinstance(app.screen, Pages)
            assert ("Export incomplete" in app.screen.data) == tables
            if tables:
                await pilot.press("f2")
                assert app.screen.data == drafts / "tables.json"
                await pilot.press("right")
                assert app.screen.index == 1
                await pilot.press("escape")
            await pilot.press("escape", "escape", "escape", "escape")
            search = "preview game tables" if tables else "preview lua"
            form = await run_action(app, pilot, search, tmp_path / "reviews", snapshot=saved)
            screen = app.screen
            assert isinstance(screen, ReviewScreen) and screen.review.completed
            assert screen.exit_code == int(tables)
            directory = screen.review.directory
            assert screen.review.problems[0].status == ("error" if tables else "review")
            await pilot.press("f5")
            if tables:
                assert len(screen.entries) == 1837
                assert screen.entries[-1].title == "Module:PyPoE/catalog"
                assert (drafts / "tables.json").read_bytes() == (
                    directory / "tables.json"
                ).read_bytes()
                assert (drafts / "catalog.lua").read_bytes() == (
                    directory / "catalog.lua"
                ).read_bytes()
            else:
                assert len(screen.entries) == 13 and not screen.review.changes
                await pilot.press("slash", *"monster packs", "enter", "enter")
                assert isinstance(app.screen, Pages) and len(app.screen.data) > LIMIT
                assert "ExpeditionSubArea_Kalguur_Act3" in app.screen.data
                await pilot.press("escape")
            await pilot.press("f2")
            if tables:
                assert directory / "tables.json" in screen.entries
            else:
                [pack] = [
                    p for p in screen.entries if isinstance(p, Path) and "packs_data" in p.name
                ]
                assert pack.read_bytes() == (drafts / "lua_module_monster_packs.lua").read_bytes()
            await pilot.press("escape", "escape")
            assert app.screen is form and form.status.has_class("error") == tables
            assert not app.session.path.exists()

    asyncio.run(exercise())
