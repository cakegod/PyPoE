import pytest

lazy from tests._native import Native

"""Local preview reuse and worker request isolation."""

import asyncio
import sqlite3
from contextlib import closing
from typing import TYPE_CHECKING, NoReturn, cast

from pypoe.tui import gem_reader, preview_cache
from pypoe.tui.calls import write_text
from pypoe.tui.runner import Result
from pypoe.tui.session import Source

from .helpers import attr

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from pathlib import Path


_EXPECTED_READS = 6
_EXPECTED_WRITES = 16


@pytest.mark.shared_native
def test_cache_expiry_and_corruption(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    preview_cache.put("key", b"png")
    assert preview_cache.get("key") == b"png"
    assert preview_cache.get("key", days=0) is None
    cache_path = cast("Callable[[], Path]", attr(preview_cache, "_path"))
    with closing(sqlite3.connect(cache_path())) as db, db:
        assert db.execute("UPDATE previews SET value=X'00'")
    assert preview_cache.get("key") is None
    if native is not None:
        assert native(
            "preview.cache",
            str(tmp_path / "native.db"),
            "key",
            b"png",
            [["read", 7], ["read", 0], ["corrupt", b"\0"], ["read", 7]],
        ) == ["png", None, None]


@pytest.mark.shared_native
async def test_new_reader_reuses_only_drafts_with_matching_inputs(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    source = Source(root=tmp_path, build="1.2.3")
    calls: list[str] = []
    version = "first"

    def fingerprint(*_args: object) -> str:
        return version

    monkeypatch.setattr(gem_reader, "fingerprint", fingerprint)

    async def read(
        _reader: gem_reader.GemReader, _selected: Source, name: gem_reader.Request
    ) -> tuple[Result, str]:
        await asyncio.sleep(0)
        calls.append(name.selector)
        return Result(0, version.encode(), b""), "icon"

    monkeypatch.setattr(gem_reader.GemReader, "_read", read)

    reader = gem_reader.GemReader()
    a = await reader.read(source, "Gem")
    await reader.close()
    reader = gem_reader.GemReader()
    b = await reader.read(source, "Gem")
    await reader.close()
    assert a == b
    assert calls == ["Gem"]
    reader = gem_reader.GemReader()
    version = "second"
    c = await reader.read(source, "Gem")
    await reader.close()
    assert c != a
    assert calls == ["Gem", "Gem"]
    if native is not None:
        assert native(
            "preview.reads",
            [
                ["read", "Gem", "first"],
                ["restart"],
                ["read", "Gem", "first"],
                ["restart"],
                ["read", "Gem", "second"],
            ],
        ) == [calls, [a[0].stdout.decode(), b[0].stdout.decode(), c[0].stdout.decode()]]


@pytest.mark.shared_native
async def test_cancelled_selection_does_not_leak_into_next_reply(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = gem_reader.GemReader()

    def fingerprint(*_args: object) -> None:
        return None

    monkeypatch.setattr(gem_reader, "fingerprint", fingerprint)
    source = Source(root=tmp_path, build="1.2.3")

    started = asyncio.Event()
    unblock = asyncio.Event()

    async def read(_selected: Source, name: gem_reader.Request) -> tuple[Result, str]:
        started.set()
        assert await unblock.wait()
        return Result(0, name.selector.encode(), b""), name.selector

    monkeypatch.setattr(reader, "_read", read)
    task = asyncio.create_task(reader.read(source, "first"))
    assert await started.wait()
    assert task.cancel()
    assert isinstance(
        (await asyncio.gather(task, return_exceptions=True))[0], asyncio.CancelledError
    )
    unblock.set()
    result, icon = await reader.read(source, "second")
    assert result.stdout == b"second"
    assert icon == "second"
    await reader.close()
    if native is not None:
        assert native(
            "preview.reads",
            [
                ["start", "first"],
                ["cancel", "first"],
                ["start", "second"],
                ["reply", "first", "first"],
                ["reply", "second", "second"],
            ],
        ) == [["first", "second"], ["second"]]


@pytest.mark.shared_native
async def test_shared_reader_keeps_kind_and_selector_separate(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = gem_reader.GemReader()
    source = Source(root=tmp_path, build="1.2.3")
    calls: list[gem_reader.Request] = []

    def fingerprint(*_args: object) -> None:
        return None

    monkeypatch.setattr(gem_reader, "fingerprint", fingerprint)

    async def read(_selected: Source, request: gem_reader.Request) -> tuple[Result, str]:
        await asyncio.sleep(0)
        calls.append(request)
        return Result(0, request.kind.encode(), b""), ""

    monkeypatch.setattr(reader, "_read", read)
    for kind in ("gem", "item", "gem"):
        for name in ("", "Shared", "Metadata/Items/X"):
            result, _ = await reader.read(source, name, kind=kind)
            assert result.stdout == kind.encode()
    assert len(calls) == _EXPECTED_READS
    assert [r.operation for r in calls] == ["names", "name", "id"] * 2
    await reader.close()
    if native is not None:
        assert native(
            "preview.requests",
            [
                [kind, name]
                for kind in ("gem", "item", "gem")
                for name in ("", "Shared", "Metadata/Items/X")
            ],
        ) == [[r.kind, r.operation, r.selector] for r in calls]


@pytest.mark.shared_native
async def test_memory_hits_bypass_inflight_read_and_invalidation(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = Source(root=tmp_path, build="1.2.3")
    reader = gem_reader.GemReader()

    def fingerprint(*_args: object) -> None:
        return None

    monkeypatch.setattr(gem_reader, "fingerprint", fingerprint)

    started = asyncio.Event()
    unblock = asyncio.Event()
    calls: list[str] = []

    async def read(_selected: Source, request: gem_reader.Request) -> tuple[Result, str]:
        calls.append(request.selector)
        if request.selector == "B":
            started.set()
            assert await unblock.wait()
        return Result(0, request.selector.encode(), b""), ""

    monkeypatch.setattr(reader, "_read", read)
    a = await reader.read(source, "A")
    slow = asyncio.create_task(reader.read(source, "B"))
    assert await started.wait()
    assert slow.cancel()
    assert isinstance(
        (await asyncio.gather(slow, return_exceptions=True))[0], asyncio.CancelledError
    )
    stale = asyncio.create_task(reader.read(source, "C"))
    await asyncio.sleep(0)
    assert stale.cancel()
    assert isinstance(
        (await asyncio.gather(stale, return_exceptions=True))[0], asyncio.CancelledError
    )
    assert await asyncio.wait_for(reader.read(source, "A"), 1) == a
    reader.invalidate()
    unblock.set()
    assert await reader.read(source, "A") == a
    assert calls == ["A", "B", "A"]
    await reader.close()
    if native is not None:
        assert native(
            "preview.reads",
            [
                ["read", "A"],
                ["start", "B"],
                ["cancel", "B"],
                ["start", "C"],
                ["cancel", "C"],
                ["read", "A"],
                ["invalidate"],
                ["reply", "B", "B"],
                ["read", "A"],
            ],
        ) == [calls, ["A", "A", "A"]]


@pytest.mark.shared_native
async def test_async_writer_bounds_and_coalesces(
    native: Native | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    writes: dict[str, bytes] = {}
    monkeypatch.setattr(preview_cache, "put", writes.__setitem__)

    writer = preview_cache.Writer()
    for i in range(32):
        writer.submit(str(i), b"old")
    writer.submit("31", b"new")
    await writer.close()
    assert len(writes) == _EXPECTED_WRITES
    assert writes["31"] == b"new"
    assert "0" not in writes
    if native is not None:
        from tests._native import _transport

        assert native(
            "preview.writes", [[str(i), b"old"] for i in range(32)] + [["31", b"new"]]
        ) == _transport(writes)


@pytest.mark.shared_native
async def test_bundled_preview_key_tracks_package_and_rejects_links(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_dir = tmp_path / "pkg"
    source_dir.mkdir()
    monkeypatch.setattr(gem_reader, "DIR", str(source_dir))
    source = Source()
    request = gem_reader.Request("unique", "names", "")

    async def key() -> str | None:
        reader = gem_reader.GemReader()
        try:
            key = cast(
                "Callable[[Source, gem_reader.Request], Awaitable[str | None]]",
                attr(reader, "_key"),
            )
            result = await key(source, request)
            if native is not None:
                assert native("preview.key", str(source_dir), request) == result
            return result
        finally:
            await reader.close()

    initial = await key()
    assert initial is not None
    unrelated = source_dir / "wiki/unrelated.py"
    unrelated.parent.mkdir(parents=True)
    write_text(unrelated, "unrelated", encoding="utf-8")
    assert await key() == initial
    dependency = source_dir / "wiki/poe2/uniques.py"
    dependency.parent.mkdir(parents=True)
    write_text(dependency, "first", encoding="utf-8")
    changed = await key()
    assert changed is not None
    assert changed != initial
    critical = source_dir / "resources/poe2/poe2db_uniques.json"
    critical.parent.mkdir(parents=True, exist_ok=True)
    write_text(critical, "first", encoding="utf-8")
    updated = await key()
    assert updated is not None
    assert updated != changed
    critical.unlink()
    critical.symlink_to(tmp_path / "outside.py")
    assert await key() is None


@pytest.mark.shared_native
async def test_bundled_names_and_aliases_survive_restart_without_game_data(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    source = Source()

    first = gem_reader.GemReader()
    names, _ = await first.read(source, kind="unique")
    assert first.aliases
    assert first.process is None
    alias, target = next(iter(first.aliases.items()))
    assert target in names.stdout.decode().splitlines()
    await first.close()

    def unexpected(*args: object) -> NoReturn:
        del args
        raise AssertionError("bundled index should be cached")

    monkeypatch.setattr(gem_reader, "_bundled_names", unexpected)
    second = gem_reader.GemReader()
    assert (await second.read(source, kind="unique"))[0] == names
    assert second.aliases == first.aliases
    draft, _ = await second.read(source, alias, kind="unique")
    assert not draft.returncode
    assert target in draft.stdout.decode()
    child = second.process
    assert child
    child.kill()
    assert (await child.wait()) < 0
    assert (await second.read(source, target, kind="unique"))[0].stdout == draft.stdout
    assert second.process is not child
    await second.close()
    assert second.process is None
    if native is not None:
        assert native("preview.unique", str(tmp_path / "native.db"), alias, target) == [
            names.stdout.decode(),
            first.aliases,
            draft.stdout.decode(),
            draft.stdout.decode(),
        ]


@pytest.mark.shared_native
async def test_cache_rejects_bad_payload_and_separates_language(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))

    def fingerprint(*_args: object) -> str:
        return "same"

    monkeypatch.setattr(gem_reader, "fingerprint", fingerprint)
    source = Source(root=tmp_path, build="1.0.0.1")
    other = Source(root=tmp_path, build="1.0.0.1", language="French")
    calls: list[str] = []

    async def read(selected: Source, _request: gem_reader.Request) -> tuple[Result, str]:
        await asyncio.sleep(0)
        calls.append(selected.language)
        return Result(0, selected.language.encode(), b""), ""

    reader = gem_reader.GemReader()
    monkeypatch.setattr(reader, "_read", read)
    get_key = cast(
        "Callable[[Source, gem_reader.Request], Awaitable[str | None]]",
        attr(reader, "_key"),
    )
    key = await get_key(source, gem_reader.Request.for_name("gem", "Ice"))
    assert key is not None
    preview_cache.put(key, b'[42, "", ""]')
    assert (await reader.read(source, "Ice"))[0].returncode == 0
    await reader.writer.close()
    assert (await reader.read(other, "Ice"))[0].returncode == 0
    await reader.close()
    assert calls == ["English", "French"]
    if native is not None:
        assert native(
            "preview.localized", "1.0.0.1", "same", "Ice", ["English", "French"], [42, "", ""]
        ) == [calls, [0, 0]]


@pytest.mark.shared_native
async def test_backtrack_to_pending_read_consumes_one_reply(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = Source(root=tmp_path, build="1.2.3")
    reader = gem_reader.GemReader()

    def fingerprint(*_args: object) -> None:
        return None

    monkeypatch.setattr(gem_reader, "fingerprint", fingerprint)

    calls: list[str] = []
    started = asyncio.Event()
    unblock = asyncio.Event()

    async def read(_selected: Source, request: gem_reader.Request) -> tuple[Result, str]:
        calls.append(request.selector)
        started.set()
        assert await unblock.wait()
        return Result(0, b"draft", b""), ""

    monkeypatch.setattr(reader, "_read", read)
    first = asyncio.create_task(reader.read(source, "A"))
    assert await started.wait()
    assert first.cancel()
    assert isinstance(
        (await asyncio.gather(first, return_exceptions=True))[0], asyncio.CancelledError
    )
    returning = asyncio.create_task(reader.read(source, "A"))
    await asyncio.sleep(0)
    unblock.set()
    assert (await returning)[0].stdout == b"draft"
    assert calls == ["A"]
    await reader.close()
    if native is not None:
        assert native(
            "preview.reads",
            [["start", "A"], ["cancel", "A"], ["start", "A"], ["reply", "A", "draft"]],
        ) == [calls, ["draft"]]
