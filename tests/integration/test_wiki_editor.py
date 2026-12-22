"""Use the terminal's real offline subprocess and inspect durable results on disk."""

import json
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

import pytest

from pypoe.game.source.manifest import download_needed
from pypoe.tui.runner import LIMIT
from pypoe.tui.session import Session, Source
from tests.conftest import write_text

from ._typing import attr

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from textual.pilot import Pilot

    from pypoe.tui.shell import Shell

pytestmark = pytest.mark.slow
_EXPECTED_CATALOG_CHANGES = 2131


class _Entry(Protocol):
    topic: str
    status: str
    title: str


class _ReviewData(Protocol):
    completed: bool
    directory: Path
    problems: Sequence[_Entry]
    changes: Sequence[_Entry]


class _ReviewScreen(Protocol):
    review: _ReviewData
    entries: Sequence[_Entry]
    exit_code: int


@pytest.fixture
def editor(
    poe_path: str,
    game_build: str | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[[], Shell]:
    pytest.importorskip("textual")
    from pypoe.tui.shell import Shell

    root = Path(poe_path).resolve()
    if download_needed(root):
        pytest.skip("Requires a complete scoped cache.")
    monkeypatch.chdir(tmp_path)

    def open_editor() -> Shell:
        if game_build not in {"1.0.0.2.8", "1.0.0.4.3", "1.0.0.5.2"}:
            pytest.skip("Requires a pinned PoE 2 build.")
        session = Session(tmp_path / "profile.ini", offline=True)
        session.source = Source(2, root, game_build)
        return Shell(session=session)

    return open_editor


async def finish(app: Shell, pilot: Pilot[Shell] | Pilot[None]) -> None:
    await pilot.pause()
    if app.write_task:
        await app.write_task
    await pilot.pause()


async def _check_editor_results(
    app: Shell, pilot: Pilot[Shell] | Pilot[None], drafts: Path, *, tables: bool
) -> None:
    from pypoe.tui.readout import Readout
    from pypoe.tui.review import Reports, ReviewScreen
    from pypoe.tui.wiki_updates import WikiTask, WikiUpdates

    screen = app.screen
    assert isinstance(screen, ReviewScreen)
    typed_screen = cast("_ReviewScreen", cast("object", screen))
    review_data = typed_screen.review
    entries = typed_screen.entries
    assert review_data.completed
    assert typed_screen.exit_code == 0
    directory = review_data.directory
    assert review_data.problems[0].status == "review"
    if tables:
        assert len(review_data.changes) == _EXPECTED_CATALOG_CHANGES
        assert not screen.selectable
        assert review_data.changes[-1].title == "Module:PyPoE/catalog"
        assert Counter((row.topic, row.status) for row in entries) == {
            ("data", "Create"): 2131,
        }
        assert Counter((row.topic, row.status) for row in review_data.problems) == {
            ("data", "review"): 18,
            ("site", "review"): 3,
        }
        assert (drafts / "tables.json").read_bytes() == (directory / "tables.json").read_bytes()
        assert (drafts / "catalog.lua").read_bytes() == (directory / "catalog.lua").read_bytes()
    else:
        assert not review_data.changes
        assert Counter(row.status for row in entries) == {
            "missing": 13,
            "review": 40,
        }
        await pilot.press("slash", *"monster packs", "enter")
        assert isinstance(app.screen, Readout)
        await pilot.press("escape", "escape")
    await pilot.press("tab", "end", "enter")
    reports = app.screen
    assert isinstance(reports, Reports)
    paths = cast("list[Path]", attr(reports, "paths"))
    if tables:
        assert directory / "tables.json" in paths
    else:
        [pack] = [p for p in paths if "packs_data" in p.name]
        assert pack.read_bytes() == (drafts / "lua_module_monster_packs.lua").read_bytes()
        assert pack.stat().st_size > LIMIT
        assert "ExpeditionSubArea_Kalguur_Act3" in pack.read_text(encoding="utf-8")
        await pilot.press(*"packs_data", "enter")
        assert isinstance(app.screen, Readout)
        assert app.screen.data == pack
        await pilot.press("right")
        assert app.screen.index == 1
        await pilot.press("escape", "escape")
    await pilot.press("escape", "escape")
    assert isinstance(app.screen, WikiTask)
    await pilot.press("escape")
    assert isinstance(app.screen, WikiUpdates)


@pytest.mark.parametrize("topic", ["module", "data"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("terminal_session")
async def test_pinned_editor_retains_drafts_diffs_and_reports(
    editor: Callable[[], Shell], tmp_path: Path, topic: str
) -> None:
    from textual.widgets import Input

    from pypoe.tui.choices import LocalPath
    from pypoe.tui.readout import Readout
    from pypoe.tui.wiki_updates import WikiTask

    app = editor()
    drafts = tmp_path / "offline drafts"
    saved = tmp_path / "wiki.jsonl"
    write_text(
        saved,
        json.dumps(
            {"title": "Other", "page_id": 1, "revision": 1, "text": "Text", "server_time": "now"}
        ),
    )
    tables = topic == "data"

    async with app.run_test(size=(120, 36)) as pilot:
        search = "export game tables" if tables else "export packs"
        await pilot.press(*"wiki", "enter", *search, "enter")
        form = app.screen
        assert isinstance(form, WikiTask)
        assert form.export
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
        assert isinstance(app.screen, WikiTask)
        assert not app.screen.export
        await pilot.press("end", "enter")
        await finish(app, pilot)
        await _check_editor_results(app, pilot, drafts, tables=tables)
        profile = app.session.path
        assert profile is not None
        assert not profile.exists()
