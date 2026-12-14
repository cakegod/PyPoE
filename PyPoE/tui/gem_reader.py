"""One read-only helper per active source. Only names, wikitext and asset IDs cross the pipe."""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import sys
from collections import Counter, OrderedDict
from contextlib import redirect_stderr, redirect_stdout, suppress
from pathlib import Path
from typing import NamedTuple

from PyPoE import DIR, __version__
from PyPoE.cli.gem_cache import _stamp, fingerprint
from PyPoE.tui import preview_cache
from PyPoE.tui.runner import _RUNTIME_PATHS, LIMIT, Result, run_cli
from PyPoE.tui.session import Source


class Request(NamedTuple):
    kind: str
    operation: str
    selector: str

    @classmethod
    def for_name(cls, kind: str, name: str) -> Request:
        return cls(
            kind, "names" if not name else "id" if name.startswith("Metadata/") else "name", name
        )


def _serve() -> None:
    from PyPoE.cli.commands.data import context_names
    from PyPoE.cli.commands.export import preview_pages
    from PyPoE.cli.commands.gem_package import build_gem_drafts
    from PyPoE.game.formats.identity import Language
    from PyPoE.game.source.builds import PatchVersion
    from PyPoE.game.source.manifest import pinned_index_sha256
    from PyPoE.support.names import matching_names
    from PyPoE.wiki.game_id import game_id
    from PyPoE.wiki.poe2.batch_jobs import BuilderCommand
    from PyPoE.wiki.poe2.gems.source import gem_variants
    from PyPoE.wiki.poe2.item_infobox import format_item_infobox
    from PyPoE.wiki.poe2.items import ItemsParser
    from PyPoE.wiki.poe2.parser import DataContext

    root, language, build = sys.argv[1:]
    patch = PatchVersion(build)
    context = DataContext(root, Language(language), patch)
    output = sys.stdout
    sources = {}
    checked = False

    def read(request: Request) -> tuple[str, str]:
        nonlocal checked
        kind, operation, name = request
        if kind not in ("gem", "item") or request != Request.for_name(kind, name):
            raise ValueError("Invalid preview request")
        if operation == "names":
            names = context_names(kind + "s", context)
            return "\n".join(matching_names(names, "", kind)) + "\n", ""
        gem = kind == "gem"
        if gem and not checked:
            pinned_index_sha256(Path(root), patch)
            checked = True
        args = argparse.Namespace(
            game=2,
            gem_inventory=gem,
            include_gems=gem,
            exclude_gems=not gem,
            store_images=False,
            english_file_link=not gem,
            format="template",
            quiet=True,
            patch=patch,
            effect=None,
            gem=name if gem else None,
            name=[name],
            id=[name],
            debug=False,
        )
        action = (
            ItemsParser.export
            if gem
            else ItemsParser.by_id
            if operation == "id"
            else ItemsParser.by_name
        )
        command = BuilderCommand(ItemsParser, action)
        if kind not in sources:
            sources[kind] = command.open(".", args, context)
        source = sources[kind]
        if not gem:
            return preview_pages(command.build(source, args), args), ""
        base, rows = build_gem_drafts(command, source, args)
        text = "\n\n".join(format_item_infobox(row).rstrip() for row in rows) + "\n"
        icon = ""
        for variant in gem_variants(source.rr, base):
            effect = variant["GrantedEffect"]
            if game_id(effect) == rows[0].get("skill_id") and effect["ActiveSkill"] is not None:
                icon = effect["ActiveSkill"]["Icon_DDSFile"] or ""
                break
        return text, icon

    for line in sys.stdin:
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            try:
                request = Request(*json.loads(line))
                text, icon = read(request)
                if len(text.encode()) > LIMIT:
                    raise ValueError("Preview exceeds 64 KiB.")
                reply = (0, text, log.getvalue()[:LIMIT], icon)
            except Exception as exc:
                reply = (1, "", str(exc)[:LIMIT], "")
        print(json.dumps(reply, ensure_ascii=False), file=output, flush=True)
        if reply[0] == 0 and request == Request.for_name("gem", "") and not checked:
            with (
                redirect_stdout(io.StringIO()),
                redirect_stderr(io.StringIO()),
                suppress(Exception),
            ):
                for gem in context.rr["SkillGems.dat64"]:
                    base = gem["BaseItemType"]
                    if base and game_id(base).split("/")[-1].startswith("SkillGem"):
                        read(Request.for_name("gem", game_id(base)))
                        break


async def coalesce(flush: asyncio.Event | None) -> None:
    if flush is not None and not flush.is_set():
        with suppress(TimeoutError):
            await asyncio.wait_for(flush.wait(), 0.035)


class GemReader:
    def __init__(self) -> None:
        self.process: asyncio.subprocess.Process | None = None
        self.source: Source | None = None
        self.lock = asyncio.Lock()
        self.pending: asyncio.Task | None = None
        self.version: str | None = None
        self.version_source: Source | None = None
        self.recent: OrderedDict[Request, tuple[Result, str | None]] = OrderedDict()
        self.version_lock = asyncio.Lock()
        self.bundled: str | None = None
        self.generation = 0
        self.writer = preview_cache.Writer()
        self.counts = Counter()

    def invalidate(self) -> None:
        self.generation += 1
        self.version_source = None
        self.bundled = None
        self.version = None
        self.source = None
        self.recent.clear()

    async def close(self) -> None:
        if self.pending:
            self.pending.cancel()
            await asyncio.gather(self.pending, return_exceptions=True)
            self.pending = None
        await self._stop()
        await self.writer.close()

    async def _stop(self) -> None:
        if self.process:
            child, self.process = self.process, None
            with suppress(ProcessLookupError):
                child.kill()
            await child.wait()

    async def _read(self, source: Source, request: Request) -> tuple[Result, str]:
        if self.source != source or not self.process or self.process.returncode is not None:
            await self._stop()
            self.process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-B",
                "-E",
                "-X",
                "utf8",
                "-m",
                "PyPoE.tui.gem_reader",
                str(source.directory()),
                source.language,
                source.build or "",
                env={key: os.environ[key] for key in _RUNTIME_PATHS if key in os.environ},
                cwd=Path(__file__).resolve().parents[2],
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                limit=LIMIT * 12,
            )
            self.source = source
        child = self.process
        if not child.stdin or not child.stdout:
            raise RuntimeError("Gem reader pipes unavailable")
        child.stdin.write((json.dumps(request) + "\n").encode())
        await child.stdin.drain()
        status, text, log, icon = json.loads(await child.stdout.readline())
        return Result(status, text.encode(), log.encode()), icon

    async def _key(self, source: Source, request: Request) -> str | None:
        # Do not let an expensive draft hold up a memory hit or schema search.
        async with self.version_lock:
            if source != self.version_source:
                self.invalidate()
                self.version_source = source
            generation = self.generation
            if request.kind == "unique" or (request.kind == "table" and not request.selector):
                if self.bundled is None:
                    try:
                        stamp = await asyncio.to_thread(_stamp, Path(DIR))
                    except OSError:
                        return None
                    if generation != self.generation:
                        raise asyncio.CancelledError
                    self.bundled = stamp.hex()
                version = self.bundled
                identity = () if request.kind == "unique" else (source.game, source.build)
            elif source.root and source.game == 2 and source.build:
                if self.version is None:
                    version = await asyncio.to_thread(
                        fingerprint, source.directory(), source.build, source.language
                    )
                    if generation != self.generation:
                        raise asyncio.CancelledError
                    self.version = version or ""
                version = self.version
                identity = (str(source.root), source.game, source.build, source.language)
            else:
                return None
            return (
                json.dumps(["local-v3", __version__, version, identity, request])
                if version
                else None
            )

    def _remember(self, request, reply):
        self.recent[request] = reply
        self.recent.move_to_end(request)
        if len(self.recent) > 64:
            self.recent.popitem(last=False)
        return reply

    async def _serial(self, source, request, generation):
        async with self.lock:
            try:
                async with asyncio.timeout(30):
                    if self.pending:
                        await asyncio.shield(self.pending)
                    if generation != self.generation:
                        raise asyncio.CancelledError
                    self.pending = asyncio.create_task(self._read(source, request))
                    return await asyncio.shield(self.pending)
            except (OSError, ValueError, RuntimeError):
                if self.pending:
                    self.pending.cancel()
                    await asyncio.gather(self.pending, return_exceptions=True)
                await self._stop()
                raise
            finally:
                if self.pending and self.pending.done():
                    self.pending = None

    async def read(
        self,
        source: Source,
        name: str = "",
        *,
        kind: str = "gem",
        flush: asyncio.Event | None = None,
    ) -> tuple[Result, str | None]:
        request = Request.for_name(kind, name)
        if self.version_source == source and request in self.recent:
            self.counts["memory hits"] += 1
            self.recent.move_to_end(request)
            return self.recent[request]
        key = await self._key(source, request)
        generation = self.generation
        if key and (data := await asyncio.to_thread(preview_cache.get, key)):
            if generation != self.generation:
                raise asyncio.CancelledError
            with suppress(ValueError, TypeError, RecursionError):
                parts = json.loads(data)
                if isinstance(parts, list) and len(parts) == 3:
                    text, log, icon = parts
                    if (
                        isinstance(text, str)
                        and isinstance(log, str)
                        and (icon is None or isinstance(icon, str))
                        and 0 < len(text.encode()) <= LIMIT
                        and len(log.encode()) <= LIMIT
                    ):
                        return self._remember(
                            request, (Result(0, text.encode(), log.encode()), icon)
                        )
        try:
            await coalesce(flush)
            if generation != self.generation:
                raise asyncio.CancelledError
            if kind in ("unique", "table"):
                argv = source.export(kind, name) if name else source.find(kind)
                result, icon = await run_cli(argv), None
            else:
                result, icon = await self._serial(source, request, generation)
        except asyncio.CancelledError:
            self.counts["discarded"] += 1
            raise
        if generation != self.generation:
            raise asyncio.CancelledError
        if result.returncode or not result.stdout.strip() or len(result.stdout) > LIMIT:
            return result, icon
        if key:
            self.writer.submit(
                key,
                json.dumps(
                    [result.stdout.decode(), result.stderr.decode(errors="replace"), icon]
                ).encode(),
            )
        return self._remember(request, (result, icon))


if __name__ == "__main__":
    _serve()
