"""Real, bilingual loose DAT files. No manifest, index or client is needed to search."""

import json
from typing import cast
lazy from pathlib import Path

import pytest

from pypoe.tui.runner import run_cli
from pypoe.tui.session import Source
from tests.conftest import write_text
lazy from tests._native import Native

lazy from ._typing import PoeTables

FRENCH = ("Gemme brute", "Gemme\u00a0brute", "Gemme\u202fbrute")


def _loose_build(poe2_tables: PoeTables) -> tuple[Path, str]:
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


@pytest.mark.shared_native
@pytest.mark.usefixtures("runner_backend")
async def test_bilingual_source_preserves_selectors_and_rejects_build_changes(
    poe2_tables: PoeTables,
) -> None:
    root, patch = _loose_build(poe2_tables)
    source = Source(2, root, patch, "French")

    def snapshot() -> dict[Path, tuple[bytes, int]]:
        return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}

    before = snapshot()
    english = Source(2, root, patch, "English")
    assert (await run_cli(english.find("gem"))).stdout.splitlines() == [
        b"One",
        b"Three",
        b"Two",
    ]
    result = await run_cli(source.find("gem"))
    assert set(result.stdout.decode().splitlines()) == set(FRENCH)
    for name in FRENCH:
        request = source.gem_report(name)
        assert name in request.argv
        result = await run_cli(request.argv)
        assert result.returncode
        assert b"_.index.bin" in result.stderr
    assert snapshot() == before

    write_text(root / "manifest.json", json.dumps({"patch": "0.0.0", "files": {}, "tables": {}}))
    conflict = snapshot()
    result = await run_cli(source.find("gem"))
    assert result.returncode
    assert b"cache contains 0.0.0" in result.stderr
    assert not result.stdout
    assert snapshot() == conflict


@pytest.fixture
def runner_backend(native: Native | None, monkeypatch: pytest.MonkeyPatch) -> None:
    if native is None:
        return
    import sys

    from pypoe.tui.runner import Result

    async def run(argv: tuple[str, ...]) -> Result:
        status, out, err, events = cast("tuple[int,str,str,object]", native("runner.cli", argv))
        del events
        return Result(status, out.encode(), err.encode())

    monkeypatch.setattr(sys.modules[__name__], "run_cli", run)
