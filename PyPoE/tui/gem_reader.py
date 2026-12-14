"""One read-only helper per active source. Only names, wikitext and asset IDs cross the pipe."""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import sys
from contextlib import redirect_stderr, redirect_stdout, suppress
from pathlib import Path
from typing import NamedTuple

from PyPoE.cli.gem_cache import fingerprint
from PyPoE.tui import preview_cache
from PyPoE.tui.runner import _RUNTIME_PATHS, LIMIT, Result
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


class GemReader:
    def __init__(self) -> None:
        self.process: asyncio.subprocess.Process | None = None
        self.source: Source | None = None
        self.lock = asyncio.Lock()
        self.pending: asyncio.Task | None = None
        self.version: str | None = None
        self.version_source: Source | None = None
        self.recent: dict[Request, tuple[Result, str]] = {}

    def invalidate(self) -> None:
        self.version_source = None
        self.source = None
        self.recent.clear()

    async def close(self) -> None:
        if self.pending:
            self.pending.cancel()
            await asyncio.gather(self.pending, return_exceptions=True)
            self.pending = None
        await self._stop()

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

    async def read(
        self, source: Source, name: str = "", *, kind: str = "gem"
    ) -> tuple[Result, str]:
        request = Request.for_name(kind, name)
        async with self.lock:
            if source != self.version_source:
                self.recent.clear()
                self.version = await asyncio.to_thread(
                    fingerprint, source.directory(), source.build or "", source.language
                )
                self.version_source = source
            if request in self.recent:
                return self.recent[request]
            key = f"v2:{self.version}:{request}"
            if self.version and (data := await asyncio.to_thread(preview_cache.get, key)):
                with suppress(ValueError, TypeError):
                    text, log, icon = json.loads(data)
                    if all(isinstance(part, str) for part in (text, log, icon)):
                        result = Result(0, text.encode(), log.encode())
                        return result, icon
            # Drain a cancelled selection before sending the next one, without
            # discarding the worker's decoded tables or consuming a stale reply.
            try:
                async with asyncio.timeout(30):
                    if self.pending:
                        await asyncio.shield(self.pending)
                    self.pending = asyncio.create_task(self._read(source, request))
                    result, icon = await asyncio.shield(self.pending)
                    if not result.returncode:
                        if len(self.recent) >= 32:
                            del self.recent[next(iter(self.recent))]
                        self.recent[request] = (result, icon)
                        if self.version:
                            data = json.dumps(
                                [result.stdout.decode(), result.stderr.decode(), icon]
                            ).encode()
                            await asyncio.to_thread(preview_cache.put, key, data)
                    return result, icon
            except (OSError, ValueError, RuntimeError):
                await self.close()
                raise
            finally:
                if self.pending and self.pending.done():
                    self.pending = None


if __name__ == "__main__":
    _serve()
