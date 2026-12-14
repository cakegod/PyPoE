"""One read-only helper per active source. Only bounded preview results cross the pipe."""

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


def _bundled_names(source: Source, kind: str) -> tuple[Result, dict[str, str]]:
    """Independent of the reader pipe, even while the game is opening."""
    from PyPoE.support.names import matching_names

    aliases = {}
    if kind == "unique":
        from PyPoE.wiki.poe2.uniques import UniquesParser

        snapshot = UniquesParser(None)
        names = snapshot.search("")
        aliases = snapshot.aliases
    else:
        from PyPoE.cli.commands.tables import search_schema

        names = matching_names(search_schema(source.game, source.build), "", "table")
    return Result(0, ("\n".join(names) + "\n").encode(), b""), aliases


def _table_preview(context, name: str) -> str:
    from PyPoE.cli.commands.tables import table_language
    from PyPoE.game.formats.identity import Language
    from PyPoE.table_export.json import JsonOptions, write_tables
    from PyPoE.table_export.plan import ExportPlan, iter_dat_files

    root = Path(context.base_path)
    language = Language(table_language(root, 2, context.language))
    plan = ExportPlan.select(context.specification, [name], language)
    # Wiki rows contain dereferenced records, not the raw IDs the table view
    # requires. Share the sparse filesystem and layout, never the resolved rows.
    tables = iter_dat_files(plan, root, file_system=context.file_system)
    output = io.BytesIO()

    def write(chunk: str) -> None:
        encoded = chunk.encode()
        if output.tell() + len(encoded) >= LIMIT:
            raise ValueError("Over 64 KiB. No partial rows shown. F2 for the export command.")
        output.write(encoded)

    write_tables(write, tables, JsonOptions(compact=True))
    return output.getvalue().decode() + "\n"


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

    class PreviewItems(ItemsParser):
        def _index_for(self, table_name, column):
            if table_name in (
                "GrantedEffectsPerLevel.dat64",
                "GrantedEffectStatSetsPerLevel.dat64",
            ):
                self.rr[table_name].ensure_readonly_relation_index(column)
            return super()._index_for(table_name, column)

    root, language, build = sys.argv[1:]
    patch = PatchVersion(build) if build else None
    context = DataContext(root, Language(language), patch)
    output = sys.stdout
    sources = {}
    checked = False

    def read(request: Request) -> tuple[str, str]:
        nonlocal checked
        kind, operation, name = request
        if request != Request.for_name(kind, name):
            raise ValueError("Invalid preview request")
        if kind == "unique" and name:
            from PyPoE.wiki.poe2.uniques import UniquesParser

            if kind not in sources:
                sources[kind] = UniquesParser(None)
            args = argparse.Namespace(name=[name], format="template", game=2, exclude_gems=False)
            return preview_pages(sources[kind].all(args), args), ""
        if not root or not patch:
            raise ValueError("Choose a known local build first.")
        if kind == "table" and name:
            return _table_preview(context, name), ""
        if kind not in ("gem", "item"):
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
        command = BuilderCommand(PreviewItems, action)
        if kind not in sources:
            sources[kind] = command.open(".", args, context)
            sources[kind].tc.read_options["defer_descriptions"] = True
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
        self.pending_key: tuple[int, Request] | None = None
        self.version: str | None = None
        self.version_source: Source | None = None
        self.recent: OrderedDict[Request, tuple[Result, str | None]] = OrderedDict()
        self.version_lock = asyncio.Lock()
        self.bundled: str | None = None
        self.generation = 0
        self.writer = preview_cache.Writer()
        self.counts = Counter()
        self.aliases: dict[str, str] | None = None

    def invalidate(self) -> None:
        self.generation += 1
        self.version_source = None
        self.bundled = None
        self.version = None
        self.source = None
        self.recent.clear()
        self.aliases = None

    async def close(self) -> None:
        if self.pending:
            self.pending.cancel()
            await asyncio.gather(self.pending, return_exceptions=True)
            self.pending = None
        if self.process and self.process.stdin:
            self.process.stdin.close()
            with suppress(TimeoutError):
                await asyncio.wait_for(self.process.wait(), 0.5)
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
            generation = self.generation
            await self._stop()
            self.process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-B",
                "-E",
                "-X",
                "utf8",
                "-m",
                "PyPoE.tui.gem_reader",
                str(source.root or ""),
                source.language,
                source.build or "",
                env={key: os.environ[key] for key in _RUNTIME_PATHS if key in os.environ},
                cwd=Path(__file__).resolve().parents[2],
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                limit=LIMIT * 12,
            )
            if generation != self.generation:
                await self._stop()
                raise RuntimeError("Source changed during startup")
            self.source = source
        child = self.process
        if not child.stdin or not child.stdout:
            raise RuntimeError("Gem reader pipes unavailable")
        child.stdin.write((json.dumps(request) + "\n").encode())
        await child.stdin.drain()
        reply = json.loads(await child.stdout.readline())
        if (
            not isinstance(reply, list)
            or len(reply) != 4
            or type(reply[0]) is not int
            or not all(isinstance(part, str) for part in reply[1:])
        ):
            raise ValueError("Invalid preview reader response")
        status, text, log, icon = reply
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

    def cached(self, source: Source, kind: str, name: str) -> tuple[Result, str | None] | None:
        request = Request.for_name(kind, name)
        if self.version_source != source or request not in self.recent:
            return None
        self.counts["memory hits"] += 1
        self.recent.move_to_end(request)
        return self.recent[request]

    async def _serial(self, source, request, generation):
        async with self.lock:
            try:
                async with asyncio.timeout(30):
                    if self.pending:
                        previous = await asyncio.shield(self.pending)
                        if self.pending_key == (generation, request):
                            return previous
                    if generation != self.generation:
                        raise asyncio.CancelledError
                    self.pending_key = (generation, request)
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
        unique_names = kind == "unique" and not name
        if cached := self.cached(source, kind, name):
            return cached
        key = await self._key(source, request)
        generation = self.generation
        if key and (data := await asyncio.to_thread(preview_cache.get, key)):
            if generation != self.generation:
                raise asyncio.CancelledError
            with suppress(ValueError, TypeError, RecursionError):
                parts = json.loads(data)
                if isinstance(parts, list) and len(parts) == (4 if unique_names else 3):
                    text, log, icon = parts[:3]
                    if (
                        isinstance(text, str)
                        and isinstance(log, str)
                        and (icon is None or isinstance(icon, str))
                        and 0 < len(text.encode()) <= LIMIT
                        and len(log.encode()) <= LIMIT
                    ):
                        if unique_names:
                            aliases = parts[3]
                            canonical = set(text.splitlines())
                            if not isinstance(aliases, dict) or not all(
                                isinstance(v, str) and v in canonical for v in aliases.values()
                            ):
                                raise ValueError("Invalid cached aliases")
                            self.aliases = aliases
                        return self._remember(
                            request, (Result(0, text.encode(), log.encode()), icon)
                        )
        try:
            await coalesce(flush)
            if generation != self.generation:
                raise asyncio.CancelledError
            if kind in ("unique", "table") and not name:
                result, aliases = await asyncio.to_thread(_bundled_names, source, kind)
                if generation != self.generation:
                    raise asyncio.CancelledError
                if unique_names:
                    self.aliases = aliases
                icon = None
            elif kind == "table" and (source.game != 2 or not source.build):
                result, icon = await run_cli(source.export(kind, name)), None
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
            parts = [result.stdout.decode(), result.stderr.decode(errors="replace"), icon]
            if unique_names:
                parts.append(self.aliases)
            self.writer.submit(key, json.dumps(parts).encode())
        return self._remember(request, (result, icon))


if __name__ == "__main__":
    _serve()
