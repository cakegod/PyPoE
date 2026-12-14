"""Local preview reuse and worker request isolation."""

import asyncio
import sqlite3
from contextlib import closing

from PyPoE.tui import gem_reader, preview_cache
from PyPoE.tui.runner import Result
from PyPoE.tui.session import Source


def test_cache_expiry_and_corruption(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    preview_cache.put("key", b"png")
    assert preview_cache.get("key") == b"png"
    assert preview_cache.get("key", days=0) is None
    with closing(sqlite3.connect(preview_cache._path())) as db, db:
        db.execute("UPDATE previews SET value=X'00'")
    assert preview_cache.get("key") is None


def test_new_reader_reuses_only_drafts_with_matching_inputs(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    source = Source(root=tmp_path, build="1.2.3")
    calls = []
    version = "first"
    monkeypatch.setattr(gem_reader, "fingerprint", lambda *args: version)

    async def read(reader, selected, name):
        calls.append(name.selector)
        return Result(0, version.encode(), b""), "icon"

    monkeypatch.setattr(gem_reader.GemReader, "_read", read)

    async def exercise():
        nonlocal version
        reader = gem_reader.GemReader()
        a = await reader.read(source, "Gem")
        await reader.close()
        reader = gem_reader.GemReader()
        b = await reader.read(source, "Gem")
        await reader.close()
        assert a == b and calls == ["Gem"]
        reader = gem_reader.GemReader()
        version = "second"
        c = await reader.read(source, "Gem")
        await reader.close()
        assert c != a and calls == ["Gem", "Gem"]

    asyncio.run(exercise())


def test_cancelled_selection_does_not_leak_into_next_reply(tmp_path, monkeypatch):
    reader = gem_reader.GemReader()
    monkeypatch.setattr(gem_reader, "fingerprint", lambda *args: None)
    source = Source(root=tmp_path, build="1.2.3")

    async def exercise():
        started = asyncio.Event()
        unblock = asyncio.Event()

        async def read(selected, name):
            started.set()
            await unblock.wait()
            return Result(0, name.selector.encode(), b""), name.selector

        monkeypatch.setattr(reader, "_read", read)
        task = asyncio.create_task(reader.read(source, "first"))
        await started.wait()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        unblock.set()
        result, icon = await reader.read(source, "second")
        assert result.stdout == b"second" and icon == "second"
        await reader.close()

    asyncio.run(exercise())


def test_shared_reader_keeps_kind_and_selector_separate(tmp_path, monkeypatch):
    reader = gem_reader.GemReader()
    source = Source(root=tmp_path, build="1.2.3")
    calls = []
    monkeypatch.setattr(gem_reader, "fingerprint", lambda *args: None)

    async def read(selected, request):
        calls.append(request)
        return Result(0, request.kind.encode(), b""), ""

    async def exercise():
        monkeypatch.setattr(reader, "_read", read)
        for kind in ("gem", "item", "gem"):
            for name in ("", "Shared", "Metadata/Items/X"):
                result, _ = await reader.read(source, name, kind=kind)
                assert result.stdout == kind.encode()
        assert len(calls) == 6
        assert [r.operation for r in calls] == ["names", "name", "id"] * 2
        await reader.close()

    asyncio.run(exercise())


def test_memory_hits_bypass_inflight_read_and_invalidation(tmp_path, monkeypatch):
    source = Source(root=tmp_path, build="1.2.3")
    reader = gem_reader.GemReader()
    monkeypatch.setattr(gem_reader, "fingerprint", lambda *args: None)

    async def exercise():
        started = asyncio.Event()
        unblock = asyncio.Event()
        calls = []

        async def read(selected, request):
            calls.append(request.selector)
            if request.selector == "B":
                started.set()
                await unblock.wait()
            return Result(0, request.selector.encode(), b""), ""

        monkeypatch.setattr(reader, "_read", read)
        a = await reader.read(source, "A")
        slow = asyncio.create_task(reader.read(source, "B"))
        await started.wait()
        slow.cancel()
        await asyncio.gather(slow, return_exceptions=True)
        stale = asyncio.create_task(reader.read(source, "C"))
        await asyncio.sleep(0)
        stale.cancel()
        await asyncio.gather(stale, return_exceptions=True)
        assert await asyncio.wait_for(reader.read(source, "A"), 1) == a
        reader.invalidate()
        unblock.set()
        assert await reader.read(source, "A") == a
        assert calls == ["A", "B", "A"]
        await reader.close()

    asyncio.run(exercise())


def test_async_writer_bounds_and_coalesces(monkeypatch):
    writes = {}
    monkeypatch.setattr(preview_cache, "put", writes.__setitem__)

    async def exercise():
        writer = preview_cache.Writer()
        for i in range(32):
            writer.submit(str(i), b"old")
        writer.submit("31", b"new")
        await writer.close()
        assert len(writes) == 16 and writes["31"] == b"new" and "0" not in writes

    asyncio.run(exercise())
