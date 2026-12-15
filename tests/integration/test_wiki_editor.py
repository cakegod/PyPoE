"""Use the terminal's real offline subprocess and inspect durable results on disk."""

import asyncio
import json
from collections import Counter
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

    def open_editor():
        if game_build not in {"1.0.0.2.8", "1.0.0.4.3"}:
            pytest.skip("Requires a pinned PoE 2 build.")
        session = Session(tmp_path / "profile.ini", offline=True)
        session.source = Source(2, root, game_build)
        return Shell(session=session)

    return open_editor


async def finish(app, pilot):
    await pilot.pause()
    if app.write_task:
        await app.write_task
    await pilot.pause()


@pytest.mark.parametrize("topic", ["module", "data"])
def test_pinned_editor_retains_drafts_diffs_and_reports(editor, tmp_path, topic):
    from textual.widgets import Input

    from PyPoE.tui.choices import LocalPath
    from PyPoE.tui.readout import Readout
    from PyPoE.tui.review import Reports, ReviewScreen
    from PyPoE.tui.wiki_updates import WikiTask, WikiUpdates

    app = editor()
    drafts = tmp_path / "offline drafts"
    saved = tmp_path / "wiki.jsonl"
    saved.write_text(
        json.dumps(
            {"title": "Other", "page_id": 1, "revision": 1, "text": "Text", "server_time": "now"}
        )
    )
    tables = topic == "data"

    async def exercise():
        async with app.run_test(size=(120, 36)) as pilot:
            search = "export game tables" if tables else "export packs"
            await pilot.press(*"wiki", "enter", *search, "enter")
            form = app.screen
            assert isinstance(form, WikiTask) and form.export
            await pilot.press("home", "enter")
            assert isinstance(app.screen, LocalPath)
            app.screen.query_one(Input).value = str(drafts)
            await pilot.press("enter", "end", "enter")
            await finish(app, pilot)
            assert isinstance(app.screen, Readout)
            assert "Drafts saved" in app.screen.data
            if tables:
                await pilot.press("enter")
                assert app.screen.data == drafts / "tables.json"
                await pilot.press("right")
                assert app.screen.index == 1
                await pilot.press("escape")
            await pilot.press("escape", "escape", "escape", "escape")
            search = "preview game tables" if tables else "preview lua"
            app.session.wiki_copy = saved
            app.session.reports = tmp_path / "reviews"
            await pilot.press(*search, "enter")
            assert isinstance(app.screen, WikiTask) and not app.screen.export
            await pilot.press("end", "enter")
            await finish(app, pilot)
            screen = app.screen
            assert isinstance(screen, ReviewScreen) and screen.review.completed
            assert screen.exit_code == 0
            directory = screen.review.directory
            assert screen.review.problems[0].status == "review"
            if tables:
                assert len(screen.review.changes) == 2131 and not screen.selectable
                assert screen.review.changes[-1].title == "Module:PyPoE/catalog"
                assert Counter((row.topic, row.status) for row in screen.entries) == {
                    ("data", "Create"): 2131,
                }
                assert Counter((row.topic, row.status) for row in screen.review.problems) == {
                    ("data", "review"): 18,
                    ("site", "review"): 3,
                }
                assert (drafts / "tables.json").read_bytes() == (
                    directory / "tables.json"
                ).read_bytes()
                assert (drafts / "catalog.lua").read_bytes() == (
                    directory / "catalog.lua"
                ).read_bytes()
            else:
                assert not screen.review.changes
                assert Counter(row.status for row in screen.entries) == {
                    "missing": 13,
                    "review": 40,
                }
                await pilot.press("slash", *"monster packs", "enter")
                assert isinstance(app.screen, Readout)
                await pilot.press("escape", "escape")
            await pilot.press("tab", "end", "enter", *"reports", "enter")
            reports = app.screen
            assert isinstance(reports, Reports)
            if tables:
                assert directory / "tables.json" in reports.paths
            else:
                [pack] = [p for p in reports.paths if "packs_data" in p.name]
                assert pack.read_bytes() == (drafts / "lua_module_monster_packs.lua").read_bytes()
                assert pack.stat().st_size > LIMIT
                assert "ExpeditionSubArea_Kalguur_Act3" in pack.read_text(encoding="utf-8")
                await pilot.press(*"packs_data", "enter")
                assert isinstance(app.screen, Readout) and app.screen.data == pack
                await pilot.press("right")
                assert app.screen.index == 1
                await pilot.press("escape", "escape")
            await pilot.press("escape", "escape")
            assert isinstance(app.screen, WikiTask)
            await pilot.press("escape")
            assert isinstance(app.screen, WikiUpdates)
            assert not app.session.path.exists()

    asyncio.run(exercise())
