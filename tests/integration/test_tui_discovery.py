"""Real, bilingual loose DAT files. No manifest, index or client is needed to search."""

import asyncio
import json
import shlex

import pytest

from PyPoE.cli import contract
from PyPoE.tui.runner import run_cli

FRENCH = ("Gemme brute", "Gemme\u00a0brute", "Gemme\u202fbrute")


def _loose_build(poe2_tables):
    root, table = poe2_tables
    table("ItemClasses", "QQ134x", ("UncutSkillGemStackable", "Uncut Skill Gems"))
    table("SkillGems", "")
    (root / "Data" / "Balance" / "French").mkdir()
    for folder, names in (("", ("One", "Two", "Three")), ("French/", FRENCH)):
        table(
            folder + "BaseItemTypes",
            "QQ8xiiQQiQ8x297x",
            *(
                (
                    f"Metadata/Items/Test/Gem{i}",
                    0,
                    1,
                    1,
                    name,
                    "Metadata/Test",
                    1,
                    0xFEFEFEFEFEFEFEFE,
                )
                for i, name in enumerate(names)
            ),
        )
    return root.rename(root.with_name("L'atelier\u00a0de\u202fCafé")), root.name


def test_public_forms_preserve_french_selectors_and_do_not_attest_a_layout(poe2_tables):
    pytest.importorskip("textual")
    from PyPoE.tui.app import UniqueApp
    from PyPoE.tui.local_discovery import LocalDiscovery

    root, patch = _loose_build(poe2_tables)
    options = {"data_dir": root, "language": "French", "patch": patch}
    find = contract.gem_find("Gemme", **options)
    calls = []

    def snapshot():
        return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}

    async def record(argv, *, durable=False):
        assert not durable and argv[:3] in {
            ("gem", "find", "--offline"),
            ("gem", "inspect", "--offline"),
        }
        calls.append(argv)
        return await run_cli(argv)

    app = UniqueApp(contract, runner=record)

    async def settle(pilot):
        await app.workers.wait_for_complete()
        await pilot.pause()

    async def exercise():
        before = snapshot()
        english = contract.gem_find("", data_dir=root, language="English", patch=patch)
        assert (await run_cli(english.argv)).stdout == b"One\nThree\nTwo\n"
        async with app.run_test(size=(50, 16)) as pilot:
            await pilot.press("tab", "enter", "enter", *"gem", "space", *"find", "enter", "enter")
            form = app.screen
            assert isinstance(form, LocalDiscovery) and form.directory.has_focus
            form.directory.value = str(root)
            form.language.value = "French"
            form.patch.value = patch
            form.term.value = "Gemme"
            await pilot.press("shift+tab", "enter")
            review = str(form.text.content)
            assert "Requested schema: " + patch in review and "Build not verified." in review
            assert shlex.split(review.splitlines()[-1]) == ["pypoe", *find.argv]
            assert not calls
            await pilot.press("enter")
            await settle(pilot)
            assert calls == [find.argv] and form.matches.option_count == 3
            visible = app.export_screenshot().replace("&#160;", " ")
            assert "Build not verified" in visible
            assert all(
                label in visible
                for label in ("Gemme brute", r"Gemme\u00a0brute", r"Gemme\u202fbrute")
            )
            for name in FRENCH[1:]:
                count = len(calls)
                await pilot.press("down", "enter")
                child = app.screen
                assert isinstance(child, LocalDiscovery) and child is not form
                assert child.term.value == name
                await pilot.press("space", "tab", "enter")
                request = contract.gem_inspect(name, **options)
                assert shlex.split(str(child.text.content).splitlines()[-1]) == [
                    "pypoe",
                    *request.argv,
                ]
                assert len(calls) == count
                await pilot.press("enter")
                await settle(pilot)
                # Search can read loose tables; inspection must not fetch a missing index.
                assert calls[count:] == [request.argv]
                assert child.status.has_class("error") and "_.index.bin" in str(child.text.content)
                await pilot.press("escape", "escape")
                assert app.screen is form and form.matches.has_focus
            assert snapshot() == before

            await pilot.press("escape")
            (root / "manifest.json").write_text(
                json.dumps({"patch": "0.0.0", "files": {}, "tables": {}})
            )
            conflict = snapshot()
            await pilot.press("enter", "enter")
            await settle(pilot)
            assert form.status.has_class("error") and "cache contains 0.0.0" in str(
                form.text.content
            )
            assert not form.matches.option_count and calls[-1] == find.argv
            await pilot.press("escape")
            assert form.directory.value == str(root) and form.language.value == "French"
            assert form.patch.value == patch and form.term.value == "Gemme"
            assert snapshot() == conflict

    asyncio.run(exercise())
