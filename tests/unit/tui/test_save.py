"""Save a fresh local export only after reviewing one exact destination."""

import asyncio
import json
from pathlib import Path
from shutil import copytree
from typing import TypedDict, Unpack, cast

import pytest

lazy from tests._native import Native

pytest.importorskip("textual")

from pypoe.tui.calls import write_bytes, write_text
from pypoe.tui.preview import save_result
from pypoe.tui.runner import LIMIT, Result, run_cli
from pypoe.tui.session import Source

_EXPECTED_ROWS = 105


class _SpawnKwargs(TypedDict, total=False):
    cwd: Path
    env: dict[str, str]
    stdin: int
    stdout: int
    stderr: int


# A controlled child uses a disposable bundled snapshot and the real CLI
# writer. Compete at publication, after the temporary file has been rendered.
_CHILD = """
import sys
from pathlib import Path
from pypoe.cli import frontend
snapshot = sys.argv.pop(1)
if snapshot:
    from pypoe import resources
    resources.UNIQUE_SNAPSHOT = Path(snapshot)
link = Path.hardlink_to
def race(target, temporary):
    if target.name in {"occupied.wiki", "occupied.json"}:
        assert not target.exists() and temporary.stat().st_size > (65536 if snapshot else 16384)
        target.write_bytes(b"manual edits")
    link(target, temporary)
Path.hardlink_to = race
raise SystemExit(frontend.main_cli())
"""


def _compete_at_publication(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, snapshot: Path | str = ""
) -> None:
    spawn = asyncio.create_subprocess_exec

    async def child(*args: str, **kwargs: Unpack[_SpawnKwargs]) -> asyncio.subprocess.Process:
        if not snapshot and str(tmp_path / "occupied.json") not in args:
            return await spawn(*args, **kwargs)
        assert args[4:7] == ("utf8", "-m", "pypoe")
        return await spawn(*args[:5], "-c", _CHILD, str(snapshot), *args[7:], **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", child)


@pytest.mark.parametrize("kind", ["unique", "table"])
@pytest.mark.shared_native
async def test_real_child_keeps_manual_edits_and_retries_with_fresh_source(
    native: Native | None, kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if kind == "unique":
        await _unique_child_scenario(tmp_path, monkeypatch)
    else:
        await _table_child_scenario(tmp_path, monkeypatch)
    assert not _partial_files(tmp_path)
    if native is not None:
        from tests._exchange import exchange, service

        other = tmp_path / "native"
        other.mkdir()
        occupied = other / ("occupied.wiki" if kind == "unique" else "occupied.json")
        fresh = next((tmp_path / "drafts").iterdir())

        def compete(path: str) -> None:
            assert Path(path) == occupied
            write_bytes(occupied, b"manual edits")

        assert exchange(
            native,
            "runner.retry",
            [kind, str(tmp_path), str(occupied), str(other / fresh.name)],
            service({"publish": compete}),
        ) == ["already exists", True]
        assert occupied.read_bytes() == b"manual edits"
        assert (other / fresh.name).read_bytes() == fresh.read_bytes()
        assert not _partial_files(other)


async def _unique_child_scenario(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    snapshot = tmp_path / "bundled.json"
    name = "Fábio's Bow"
    row: dict[str, object] = {
        "name": name,
        "base_item": "Bow",
        "class_id": "Bow",
        "flavour_text": "x" * 70000,
    }

    def refresh() -> None:
        write_text(
            snapshot,
            json.dumps({"uniques": [row], "aliases": {"Old bow": name}}),
            encoding="utf-8",
        )

    refresh()
    _compete_at_publication(monkeypatch, tmp_path, snapshot)
    source = Source()
    suffix = ".wiki"

    async def save(target: Path) -> tuple[str, str]:
        await asyncio.sleep(0)
        return await save_result(run_cli, target, source.export("unique", name, target))

    occupied = tmp_path / ("occupied" + suffix)
    error, _ = await save(occupied)
    assert "already exists" in error
    assert occupied.read_bytes() == b"manual edits"
    target = tmp_path / "drafts" / ("Fábio's export" + suffix)
    row["flavour_text"] = "new text" + str(row["flavour_text"])
    refresh()
    assert not (await save(target))[0]
    assert b"new text" in target.read_bytes()
    assert target.stat().st_size > LIMIT


def _localize_table(root: Path) -> bytes:
    dat = root / "Data" / "ItemClasses.datc64"
    original = dat.read_bytes()
    localized = dat.parent / "French" / dat.name
    localized.parent.mkdir()
    write_bytes(
        localized,
        original.replace("ManaFlask".encode("utf-16-le"), "TestFlask".encode("utf-16-le")),
    )
    return original


def _assert_localized_table(root: Path, target: Path, original: bytes) -> None:
    dat = root / "Data" / "ItemClasses.datc64"
    payload = cast("list[object]", json.loads(target.read_bytes()))
    first = cast("dict[str, object]", payload[0])
    data = first["data"]
    assert isinstance(data, list)
    assert len(cast("list[object]", data)) == _EXPECTED_ROWS
    assert dat.read_bytes() == original


async def _table_child_scenario(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "game"
    alias = tmp_path / "selected"
    assert copytree(_MINIMAL_DATA, root)
    alias.symlink_to(root, target_is_directory=True)
    source = Source(1, root, None, "French", alias)
    name = "ItemClasses.dat"
    _compete_at_publication(monkeypatch, tmp_path)

    async def save(target: Path) -> tuple[str, str]:
        await asyncio.sleep(0)
        return await save_result(run_cli, target, source.export("table", name, target))

    occupied = tmp_path / "occupied.json"
    error, _ = await save(occupied)
    assert "already exists" in error
    assert occupied.read_bytes() == b"manual edits"
    target = tmp_path / "drafts" / "Fábio's export.json"
    shadow = alias / "Data" / "French" / "ItemClasses.dat" / "nested.json"
    assert "shadow game data" in (await save(shadow.resolve()))[0]
    original = _localize_table(root)
    assert not (await save(target))[0]
    assert b"TestFlask" in target.read_bytes()
    _assert_localized_table(root, target, original)
    alias.unlink()
    alias.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match="folder changed"):
        assert source.export("table", name, target)


@pytest.mark.shared_native
async def test_interrupted_or_unverified_save_is_an_error(
    native: Native | None, tmp_path: Path
) -> None:
    target = tmp_path / "example"
    write_bytes(target, b"")

    async def run(argv: tuple[str, ...], *, durable: bool = False) -> Result:
        assert durable
        if argv:
            raise asyncio.CancelledError
        await asyncio.sleep(0)
        return Result(0, b"", b"")

    assert "interrupted" in (await save_result(run, target, ("save",)))[0]
    assert "verified" in (await save_result(run, target, ()))[0]
    if native is not None:
        assert "interrupted" in native.reject("runner.save", str(target), "cancelled")
        assert "verified" in native.reject("runner.save", str(target), 0)


_MINIMAL_DATA = Path(__file__).resolve().parents[2] / "fixtures" / "minimal_data"


def _partial_files(root: Path) -> list[Path]:
    return list(root.rglob("*.part"))
