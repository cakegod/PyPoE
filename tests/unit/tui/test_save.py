"""Save a fresh local export only after reviewing one exact destination."""

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from shutil import copytree

import pytest

from PyPoE.cli import contract
from PyPoE.tui.runner import LIMIT, Result, run_cli


@pytest.fixture
def view():
    pytest.importorskip("textual")
    from PyPoE.tui.app import UniqueApp

    return UniqueApp


# A controlled child uses a disposable bundled snapshot and the real CLI
# writer. Compete at publication, after the temporary file has been rendered.
_CHILD = """
import sys
from pathlib import Path
from PyPoE.cli import frontend
snapshot = sys.argv.pop(1)
if snapshot:
    from PyPoE.wiki.poe2 import uniques
    uniques.DATA_FILE = Path(snapshot)
link = Path.hardlink_to
def race(target, temporary):
    if target.name in {"occupied.wiki", "occupied.json"}:
        assert not target.exists() and temporary.stat().st_size > (65536 if snapshot else 16384)
        target.write_bytes(b"manual edits")
    link(target, temporary)
Path.hardlink_to = race
raise SystemExit(frontend.main_cli())
"""


def _compete_at_publication(monkeypatch, tmp_path, snapshot=""):
    spawn = asyncio.create_subprocess_exec

    async def child(*args, **kwargs):
        if not snapshot and str(tmp_path / "occupied.json") not in args:
            return await spawn(*args, **kwargs)
        assert args[4:7] == ("utf8", "-m", "PyPoE")
        return await spawn(*args[:5], "-c", _CHILD, str(snapshot), *args[7:], **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)


def test_real_child_collision_retries_same_source_without_saving_preview(
    view, monkeypatch, tmp_path
):
    monkeypatch.chdir(tmp_path)
    snapshot = tmp_path / "bundled.json"
    name = "Fábio's Bow"
    row = {"name": name, "base_item": "Bow", "class_id": "Bow", "flavour_text": "x" * 70000}

    def refresh():
        snapshot.write_text(json.dumps({"uniques": [row], "aliases": {"Old bow": name}}))

    refresh()
    _compete_at_publication(monkeypatch, tmp_path, snapshot)
    calls = []

    async def run(argv, *, durable=False):
        calls.append((argv, durable))
        return await run_cli(argv, durable=durable)

    app = view(contract, run)
    occupied = tmp_path / "occupied.wiki"
    target = tmp_path / "Fábio's drafts" / "fresh.wiki"

    async def exercise():
        async with app.run_test(size=(50, 16)) as pilot:
            app.search_box.value = "Old bow"
            for _ in range(2):
                await pilot.press("enter")
                await app.workers.wait_for_complete()
                await pilot.pause()
            assert app.details.has_focus and "Actions" in app.export_screenshot()
            preview, replay = app.body.content, app.replay.content
            assert "[Preview truncated]" in str(preview)
            await pilot.press("enter", "enter")
            dialog = app.screen
            dialog.destination.value = occupied.name
            await pilot.press("enter")
            assert str(occupied) in str(dialog.text.content) and name in str(dialog.text.content)
            assert "database" in app.export_screenshot()
            assert len(calls) == 2 and not occupied.exists()
            await pilot.press("down", "enter")
            if app._saving:
                await app._saving
            await pilot.pause()
            assert occupied.read_bytes() == b"manual edits" and not list(tmp_path.rglob("*.part"))
            assert "already exists" in str(dialog.text.content)
            assert dialog.destination.has_focus and dialog.destination.value == occupied.name
            assert app.search_box.value == "Old bow" and app.matches.highlighted == 0
            assert app.body.content == preview and app.replay.content == replay
            dialog.destination.value = str(target.relative_to(tmp_path))
            await pilot.press("enter")
            assert not target.parent.exists()
            row["flavour_text"] += "FreshTail"
            refresh()
            await pilot.press("down", "enter")
            if app._saving:
                await app._saving
            await pilot.pause()
            assert "saved" in app.export_screenshot() and str(target) in str(dialog.text.content)
            await pilot.press("ctrl+s", "enter", "escape")
            assert (
                app.details.has_focus
                and app.body.content == preview
                and app.replay.content == replay
            )
            assert calls == [
                (contract.unique_find("Old bow").argv, False),
                (contract.unique_export(name).argv, False),
                (contract.unique_export(name, output=occupied).argv, True),
                (contract.unique_export(name, output=target).argv, True),
            ]
            await pilot.press("escape")
            assert app.matches.has_focus and app.matches.highlighted == 0

    asyncio.run(exercise())
    direct = subprocess.run(
        [
            sys.executable,
            "-B",
            "-E",
            "-X",
            "utf8",
            "-c",
            _CHILD,
            str(snapshot),
            *contract.unique_export(name).argv,
        ],
        check=True,
        capture_output=True,
        env={},
        timeout=10,
    )
    assert target.read_bytes() == direct.stdout and len(direct.stdout) > LIMIT
    assert b"FreshTail" in direct.stdout and b"Preview truncated" not in direct.stdout
    assert occupied.read_bytes() == b"manual edits" and not list(tmp_path.rglob("*.part"))


def test_confirmation_is_exclusive_and_normal_quit_waits_for_the_result(view, tmp_path):
    completed = asyncio.Event()
    calls = []
    target = tmp_path / "new.wiki"

    async def run(argv, *, durable=False):
        calls.append(argv)
        if durable:
            await completed.wait()
            target.write_bytes(b"fresh export")
            return Result(0, b"", b"Save warning\n" * 100 + b"SavedSentinel")
        return Result(0, b"Another\nOne\n" if len(calls) == 1 else b"preview", b"")

    app = view(contract, run)

    async def exercise():
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press("ctrl+s", "enter", "down", "ctrl+s", "enter", "enter", "enter")
            dialog = app.screen
            assert dialog.destination.has_focus and len(calls) == 2
            dialog.destination.value = str(target)
            await pilot.press("ctrl+s", "enter", "escape")
            assert dialog.destination.has_focus and not target.exists() and len(calls) == 2
            await pilot.press("enter", "ctrl+s", "down", "enter", "escape", "ctrl+q")
            await pilot.resize_terminal(40, 12)
            assert app.screen is dialog and "wait" in app.export_screenshot()
            assert len(calls) == 3 and not target.exists()
            completed.set()
            await app._saving
            await pilot.pause()
            assert "saved" in app.export_screenshot()
            await pilot.press("end")
            await pilot.wait_for_scheduled_animations()
            assert "SavedSentinel" in app.export_screenshot()
            await pilot.press("escape")
            assert app.matches.highlighted == 1 and app.details.has_focus
            assert calls[-1] == contract.unique_export("One", output=target).argv
            await pilot.press("ctrl+q")

    asyncio.run(exercise())


def test_editing_path_or_changing_selection_invalidates_confirmation(view, tmp_path):
    calls = []

    async def run(argv, *, durable=False):
        calls.append(argv)
        assert not durable
        return Result(0, b"One\nTwo\n" if len(calls) == 1 else b"preview", b"")

    app = view(contract, run)

    async def exercise():
        async with app.run_test(size=(50, 16)) as pilot:
            await pilot.press("q", "enter", "enter", "enter", "enter")
            dialog = app.screen
            for value in ("", "-", "https://example.invalid/path", "//host/share", "dir/", "dir/."):
                dialog.destination.value = value
                await pilot.press("enter", "ctrl+s")
                assert dialog.destination.has_focus and not list(tmp_path.iterdir())
            dialog.destination.value = app.search_box.value
            await pilot.press("enter")
            dialog.destination.value = str(tmp_path / "changed")
            await pilot.press("down", "enter")
            assert dialog.destination.has_focus and "destination changed" in str(
                dialog.text.content
            )
            await pilot.press("enter")
            app.matches.highlighted = 1
            await pilot.press("down", "enter")
            assert dialog.destination.has_focus and "selection changed" in str(dialog.text.content)
            assert len(calls) == 2 and not list(tmp_path.iterdir())

    asyncio.run(exercise())


def test_interrupted_or_unverified_save_keeps_an_editable_path(view, tmp_path):
    target = tmp_path / "draft"
    attempts = []

    async def run(argv, *, durable=False):
        if not durable:
            return Result(0, b"One\n", b"")
        attempts.append(argv)
        if len(attempts) == 1:
            raise asyncio.CancelledError
        return Result(0, b"", b"")

    app = view(contract, run)

    async def exercise():
        async with app.run_test(size=(50, 16)) as pilot:
            await pilot.press("enter", "enter", "enter", "enter")
            dialog = app.screen
            dialog.destination.value = str(target)
            for _ in range(2):
                await pilot.press("enter", "down", "enter")
                assert dialog.destination.has_focus and dialog.destination.value == str(target)
                assert dialog.status.has_class("error")
                assert "saved" not in app.export_screenshot()
            assert len(attempts) == 2 and not target.exists()

    asyncio.run(exercise())


def test_teardown_does_not_cancel_an_inflight_save(view, tmp_path):
    target = tmp_path / "draft"
    started = asyncio.Event()
    release = asyncio.Event()

    class TestApp(view):
        async def on_unmount(self):
            release.set()

    async def run(argv, *, durable=False):
        if durable:
            started.set()
            await release.wait()
            target.write_bytes(b"finished")
            return Result(0, b"", b"")
        return Result(0, b"One\n", b"")

    app = TestApp(contract, run)

    async def exercise():
        async with app.run_test() as pilot:
            await pilot.press("enter", "enter", "enter", "enter")
            app.screen.destination.value = str(target)
            await pilot.press("enter", "down", "enter")
            assert started.is_set() and not release.is_set()
        assert target.read_bytes() == b"finished" and app._saving is None

    asyncio.run(asyncio.wait_for(exercise(), timeout=10))


def test_table_save_refuses_source_shadow_and_late_collision_then_exports_fresh_json(
    monkeypatch, tmp_path
):
    pytest.importorskip("textual")
    from PyPoE.tui.save import SaveNew
    from PyPoE.tui.tables import TableApp

    monkeypatch.chdir(tmp_path)
    root = tmp_path / "Local game"
    copytree(Path(__file__).resolve().parents[2] / "fixtures" / "minimal_data", root)
    alias = tmp_path / "alias"
    alias.symlink_to(root, target_is_directory=True)
    other = tmp_path / "Other game"
    copytree(root, other)
    source = root / "Data" / "ItemClasses.datc64"
    original = source.read_bytes()
    localized = root / "Data" / "French" / source.name
    shadow = alias / "Data" / "French" / "ItemClasses.dat" / "nested.json"
    occupied = tmp_path / "occupied.json"
    target = tmp_path / "Fábio's exports" / "fresh table.JSON"
    _compete_at_publication(monkeypatch, tmp_path)
    calls = []

    async def run(argv, *, durable=False):
        calls.append((argv, durable))
        return await run_cli(argv, durable=durable)

    app = TableApp(contract, game=1, data_dir=alias, language="French", runner=run)

    def export(output=None):
        return contract.table_export(
            "ItemClasses.dat", game=1, data_dir=root, language="French", compact=True, output=output
        ).argv

    async def exercise():
        async with app.run_test(size=(80, 24)) as pilot:
            app.search_box.value = "ItemClasses"
            for _ in range(2):
                await pilot.press("enter")
                await app.workers.wait_for_complete()
                await pilot.pause()
            await pilot.press("right", "enter", *"source", "enter")
            details = app.export_screenshot()
            assert "French" in details and "English" in details
            assert "Resolved" in details and "Selected" in details
            await pilot.press("escape", "enter", "enter")
            dialog = app.screen
            assert isinstance(dialog, SaveNew)
            preview = app.body.content, app.replay.content
            assert "ManaFlask" in str(app.body.content)

            # A Unicode long s case-folds to s but is not a JSON extension.
            lookalike = tmp_path / "blocked.j\u017fon"
            dialog.destination.value = lookalike.name
            await pilot.press("enter", "ctrl+s")
            assert dialog.destination.has_focus and ".json file" in str(dialog.text.content)
            assert not lookalike.exists() and len(calls) == 2

            # Changing what the selected symlink means must never silently
            # switch the source. Refreshes within the same root remain allowed.
            wrong = tmp_path / "wrong.json"
            dialog.destination.value = wrong.name
            await pilot.press("enter")
            assert f"Resolved directory: {root}" in str(dialog.text.content)
            assert f"Selected path: {alias}" in str(dialog.text.content)
            alias.unlink()
            alias.symlink_to(other, target_is_directory=True)
            await pilot.press("down", "enter")
            assert "directory changed" in str(dialog.text.content)
            assert dialog.destination.has_focus and dialog.destination.value == wrong.name
            assert not wrong.exists() and len(calls) == 2
            alias.unlink()
            alias.symlink_to(root, target_is_directory=True)

            for path, error in (
                (shadow, "shadow game data"),
                (occupied, "already exists"),
                (target, ""),
            ):
                dialog.destination.value = str(path.relative_to(tmp_path))
                await pilot.press("enter")
                assert not path.exists() and str(path.resolve()) in str(dialog.text.content)
                assert "all rows" in str(dialog.text.content)
                if path == target:
                    # A new translation appeared after preview. Its equal-length replacement
                    # preserves the DAT layout and proves we are exporting again.
                    localized.parent.mkdir()
                    localized.write_bytes(
                        original.replace(
                            "ManaFlask".encode("utf-16-le"), "TestFlask".encode("utf-16-le")
                        )
                    )
                await pilot.press("down", "enter")
                if app._saving:
                    await app._saving
                await pilot.pause()
                assert not list(tmp_path.rglob("*.part")) and source.read_bytes() == original
                assert app.search_box.value == "ItemClasses" and app.matches.highlighted == 0
                assert (app.body.content, app.replay.content) == preview
                if error:
                    assert dialog.destination.has_focus and error in str(dialog.text.content)
                    assert dialog.destination.value == str(path.relative_to(tmp_path))
                    assert not localized.parent.exists()
                else:
                    assert "saved" in app.export_screenshot()
            assert calls == [
                (contract.table_find("ItemClasses", game=1).argv, False),
                (export(), False),
                (export(shadow.resolve()), True),
                (export(occupied), True),
                (export(target), True),
            ]
            assert occupied.read_bytes() == b"manual edits"
            direct = await run_cli(export())
            assert direct.returncode == 0 and b"TestFlask" in direct.stdout
            assert (
                target.read_bytes() == direct.stdout
                and len(json.loads(direct.stdout)[0]["data"]) == 105
            )
            await pilot.press("escape")
            assert app.details.has_focus and "ManaFlask" in app.export_screenshot()
            await pilot.press("ctrl+q")
        assert app._saving is None

    asyncio.run(exercise())
