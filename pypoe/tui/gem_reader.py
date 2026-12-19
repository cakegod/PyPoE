"""One read-only helper per active source. Only bounded preview results cross the pipe."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import sys
from collections import OrderedDict
from collections.abc import Mapping
from contextlib import redirect_stderr, redirect_stdout, suppress
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, TypeGuard, cast, final

import msgspec

from pypoe import DIR, __version__
from pypoe.game.formats.dat import DatRecord
from pypoe.tui import preview_cache
from pypoe.tui.calls import gather_tasks, wait_process
from pypoe.tui.runner import LIMIT, RUNTIME_PATHS, Result
from pypoe.wiki.poe2.gems.cache import fingerprint

_PACKAGE_ROOT = Path(__file__).resolve().parents[2]

if TYPE_CHECKING:
    from pypoe.export.catalog import BuilderCommand
    from pypoe.export.context import DataContext
    from pypoe.export.options import BuilderOptions
    from pypoe.export.render import ExporterResult
    from pypoe.game.source.builds import PatchVersion
    from pypoe.tui.session import Source
    from pypoe.wiki.parser_base import WikiParser
    from pypoe.wiki.poe2.items import ItemsParser
    from pypoe.wiki.poe2.uniques import UniquesParser


_REQUEST_FIELDS = 3
_RESPONSE_FIELDS = 4
_RECENT_LIMIT = 64
_PREVIEW_FAILURES = (OSError, ValueError, TypeError, KeyError, RuntimeError, IndexError)


class Request(NamedTuple):
    kind: str
    operation: str
    selector: str

    @classmethod
    def for_name(cls, kind: str, name: str) -> Request:
        return cls(
            kind, "names" if not name else "id" if name.startswith("Metadata/") else "name", name
        )


_POE2 = 2


def _bundled_names(source: Source, kind: str) -> tuple[Result, dict[str, str]]:
    """Independent of the reader pipe, even while the game is opening.

    Returns:
        The computed value.
    """
    from pypoe.support.names import matching_names

    aliases = {}
    if kind == "unique":
        from pypoe.wiki.poe2.uniques import UniquesParser

        snapshot = UniquesParser(None)
        names = snapshot.search("")
        aliases = snapshot.aliases
    else:
        from pypoe.table_export.plan import search_schema

        names = matching_names(search_schema(source.game, source.build), "", "table")
    return Result(0, ("\n".join(names) + "\n").encode(), b""), aliases


def _table_preview(context: DataContext, name: str, game: int = 2) -> str:
    from pypoe.game.formats.identity import Language
    from pypoe.table_export.json import preview_table
    from pypoe.table_export.plan import ExportPlan, iter_dat_files, table_language

    root = Path(context.base_path)
    language = Language(table_language(root, game, context.language))
    plan = ExportPlan.select(context.specification, [name], language)
    # Wiki rows contain dereferenced records, not the raw IDs the table view
    # requires. Share the sparse filesystem and layout, never the resolved rows.
    (table,) = iter_dat_files(plan, root, file_system=context.file_system, defer_cells=True)
    try:
        return preview_table(table, limit=LIMIT - 1) + "\n"
    finally:
        table.reader.release_rows()


def _is_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _package_stamp(folder: Path) -> bytes:
    """Hash one exporter package directory and reject linked inputs.

    Returns:
        The SHA-256 digest of the package contents.

    Raises:
        OSError: Raised when an input is linked.
    """
    with os.scandir(folder) as files:
        entries = sorted(files, key=lambda entry: entry.name)
    digest = hashlib.sha256()
    for entry in entries:
        if entry.name == "__pycache__":
            continue
        if entry.is_symlink():
            raise OSError("Cannot fingerprint linked inputs")
        if entry.is_dir(follow_symlinks=False):
            digest.update(_package_stamp(Path(entry.path)))
        elif entry.is_file():
            st = entry.stat()
            digest.update(repr((entry.path, st.st_size, st.st_mtime_ns, st.st_ctime_ns)).encode())
    return digest.digest()


def _field(row: object, key: str) -> object:
    if isinstance(row, DatRecord):
        return row.get(key)
    if isinstance(row, Mapping):
        return cast("Mapping[str, object]", row).get(key)
    return None


def _preview_reply(result: tuple[str, str | None], log: str) -> tuple[int, str, str, str | None]:
    text, icon = result
    if len(text.encode()) > LIMIT:
        msg = "Preview exceeds 64 KiB."
        raise ValueError(msg)
    return 0, text, log[:LIMIT], icon


def _parse_request(line: str) -> Request:
    raw_request = msgspec.json.decode(line, type=object)
    if not _is_list(raw_request) or len(raw_request) != _REQUEST_FIELDS:
        msg = "Invalid preview request"
        raise ValueError(msg)
    request_parts = raw_request
    if not all(isinstance(part, str) for part in request_parts):
        msg = "Invalid preview request"
        raise ValueError(msg)
    return Request(str(request_parts[0]), str(request_parts[1]), str(request_parts[2]))


def _preview_result(pages: ExporterResult, options: BuilderOptions) -> tuple[str, str]:
    from pypoe.export.jobs import check_pages, page_text

    if check_pages(pages, options) < 0:
        return "", "Invalid page check result."
    return "\n\n".join(page_text(pages)) + "\n", ""


@final
class _PreviewWorker:
    """Child-process preview state shared by one request loop."""

    root: str
    game: int
    context: DataContext
    patch: PatchVersion | None
    sources: dict[str, WikiParser | UniquesParser]
    checked: bool

    def __init__(self, root: str, language: str, build: str, game: int) -> None:
        from pypoe.export.context import DataContext
        from pypoe.game.formats.identity import Language
        from pypoe.game.source.builds import PatchVersion

        self.root = root
        self.game = game
        self.patch = PatchVersion(build) if build else None
        self.context = DataContext(root, Language(language), self.patch, game=game)
        self.sources = {}
        self.checked = False

    def read(self, request: Request) -> tuple[str, str]:
        kind, operation, name = request
        if request != Request.for_name(kind, name):
            raise ValueError("Invalid preview request")
        if kind == "unique" and name:
            return self._read_unique(name)
        if self.root and kind == "table" and name:
            return _table_preview(self.context, name, self.game), ""
        if not self.root or not self.patch:
            raise ValueError("Choose a known local build first.")
        if kind not in {"gem", "item"}:
            raise ValueError("Invalid preview request")
        if operation == "names":
            return self._named_items(kind)
        return self._read_generated(kind, operation, name)

    def _named_items(self, kind: str) -> tuple[str, str]:
        from pypoe.support.names import matching_names
        from pypoe.wiki.poe2.items import context_names

        names = context_names(kind + "s", self.context)
        return "\n".join(matching_names(names, "", kind)) + "\n", ""

    def _read_unique(self, name: str) -> tuple[str, str]:
        from pypoe.export.options import BuilderOptions
        from pypoe.wiki.poe2.uniques import UniquesParser

        if "unique" not in self.sources:
            self.sources["unique"] = UniquesParser(None)
        args = BuilderOptions(name=(name,))
        unique_source = self.sources["unique"]
        if not isinstance(unique_source, UniquesParser):
            raise TypeError("Unexpected unique preview source")
        return _preview_result(unique_source.all(args), args)

    def _read_generated(self, kind: str, operation: str, name: str) -> tuple[str, str]:
        from pypoe.export.options import BuilderOptions

        patch = self.patch
        if not self.root or patch is None:
            raise ValueError("Choose a known local build first.")
        gem = kind == "gem"
        if gem and not self.checked:
            from pypoe.game.source.manifest import pinned_index_sha256

            if not pinned_index_sha256(Path(self.root), patch):
                return "", "Missing pinned index digest."
            self.checked = True
        args = BuilderOptions(
            item_scope="gems" if gem else "items",
            english_file_link=not gem,
            patch=patch,
            gem=name if gem else "",
            name=(name,) if operation == "name" else (),
            id=(name,) if operation == "id" else (),
        )
        command, source = self._open_items(kind, operation, args, gem=gem)
        if not gem:
            from pypoe.export.jobs import select_pages

            return _preview_result(select_pages(command, source, args, kind), args)
        return self._gem_preview(command, source, args)

    def _open_items(
        self,
        kind: str,
        operation: str,
        args: BuilderOptions,
        *,
        gem: bool,
    ) -> tuple[BuilderCommand, ItemsParser]:
        from pypoe.export.catalog import BuilderCommand
        from pypoe.wiki.poe2.items import ItemsParser

        action = (
            ItemsParser.export
            if gem
            else ItemsParser.by_id
            if operation == "id"
            else ItemsParser.by_name
        )
        command = BuilderCommand(ItemsParser, action)
        if kind not in self.sources:
            opened = command.open(".", args, self.context)
            if not isinstance(opened, ItemsParser):
                raise TypeError("Unexpected item preview source")
            opened.tc.read_options["defer_descriptions"] = True
            self.sources[kind] = opened
        source = self.sources[kind]
        if not isinstance(source, ItemsParser):
            raise TypeError("Unexpected item preview source")
        return command, source

    @staticmethod
    def _gem_preview(
        command: BuilderCommand, source: ItemsParser, args: BuilderOptions
    ) -> tuple[str, str]:
        from pypoe.support.diagnostics import review
        from pypoe.wiki.game_id import game_id
        from pypoe.wiki.poe2.gem_projection import build_gem_drafts
        from pypoe.wiki.poe2.gems.source import gem_variants

        base, rows = build_gem_drafts(command, source, args, on_review=review)
        text = "\n\n".join(row.text.rstrip() for row in rows) + "\n"
        icon = ""
        for variant in gem_variants(source.rr, base):
            effect = _field(variant, "GrantedEffect")
            active = _field(effect, "ActiveSkill")
            if game_id(effect) == (rows[0].fields or {}).get("skill_id") and isinstance(
                active, (DatRecord, Mapping)
            ):
                icon_value = _field(cast("Mapping[str, object]", active), "Icon_DDSFile")
                if isinstance(icon_value, str):
                    icon = icon_value
                break
        return text, icon


def _serve() -> None:
    root, language, build, game = sys.argv[1:]
    worker = _PreviewWorker(root, language, build, int(game))
    output = sys.stdout
    for line in sys.stdin:
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            try:
                request = _parse_request(line)
                reply = _preview_reply(worker.read(request), log.getvalue())
            except _PREVIEW_FAILURES as exc:
                reply = (1, "", str(exc)[:LIMIT], "")
        print(json.dumps(reply, ensure_ascii=False), file=output, flush=True)


async def coalesce(flush: asyncio.Event | None) -> None:
    if flush is not None and not flush.is_set():
        with suppress(TimeoutError):
            if await asyncio.wait_for(flush.wait(), 0.035):
                return


@final
class GemReader:
    def __init__(self) -> None:
        self.process: asyncio.subprocess.Process | None = None
        self.source: Source | None = None
        self.lock = asyncio.Lock()
        self.pending: asyncio.Task[tuple[Result, str | None]] | None = None
        self.pending_key: tuple[int, Request] | None = None
        self.version: str | None = None
        self.version_source: Source | None = None
        self.recent: OrderedDict[Request, tuple[Result, str | None]] = OrderedDict()
        self.version_lock = asyncio.Lock()
        self.bundled: str | None = None
        self.generation = 0
        self.writer = preview_cache.Writer()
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
            pending = self.pending
            if pending.cancel() or pending.done():
                await gather_tasks(pending)
            self.pending = None
        if self.process and self.process.stdin:
            self.process.stdin.close()
            with suppress(TimeoutError):
                await asyncio.wait_for(wait_process(self.process), 0.5)
        await self._stop()
        await self.writer.close()

    async def _stop(self) -> None:
        if self.process:
            child, self.process = self.process, None
            with suppress(ProcessLookupError):
                child.kill()
            await wait_process(child)

    async def _read(self, source: Source, request: Request) -> tuple[Result, str | None]:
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
                "pypoe.tui.gem_reader",
                str(source.root or ""),
                source.language,
                source.build or "",
                str(source.game),
                env={key: os.environ[key] for key in RUNTIME_PATHS if key in os.environ},
                cwd=_PACKAGE_ROOT,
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
        raw = msgspec.json.decode(await child.stdout.readline(), type=object)
        if not _is_list(raw) or len(raw) != _RESPONSE_FIELDS:
            raise ValueError("Invalid preview reader response")
        items = raw
        status, text, log, icon = items
        if (
            type(status) is not int
            or not isinstance(text, str)
            or not isinstance(log, str)
            or (icon is not None and not isinstance(icon, str))
        ):
            raise ValueError("Invalid preview reader response")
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
                        stamp = await asyncio.to_thread(_package_stamp, Path(DIR))
                    except OSError:
                        return None
                    if generation != self.generation:
                        raise asyncio.CancelledError
                    self.bundled = stamp.hex()
                version = self.bundled
                identity = () if request.kind == "unique" else (source.game, source.build)
            elif source.root and source.game == _POE2 and source.build:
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
                json.dumps(["local-v4", __version__, version, identity, request])
                if version
                else None
            )

    def _remember(
        self, request: Request, reply: tuple[Result, str | None]
    ) -> tuple[Result, str | None]:
        self.recent[request] = reply
        self.recent.move_to_end(request)
        if len(self.recent) > _RECENT_LIMIT:
            del self.recent[next(iter(self.recent))]
        return reply

    def cached(self, source: Source, kind: str, name: str) -> tuple[Result, str | None] | None:
        request = Request.for_name(kind, name)
        if self.version_source != source or request not in self.recent:
            return None
        self.recent.move_to_end(request)
        return self.recent[request]

    async def _serial_locked(
        self, source: Source, request: Request, generation: int
    ) -> tuple[Result, str | None]:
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

    async def _serial(
        self, source: Source, request: Request, generation: int
    ) -> tuple[Result, str | None]:
        async with self.lock:
            try:
                return await self._serial_locked(source, request, generation)
            except (OSError, ValueError, RuntimeError):
                if self.pending:
                    pending = self.pending
                    if pending.cancel() or pending.done():
                        await gather_tasks(pending)
                await self._stop()
                raise
            finally:
                if self.pending and self.pending.done():
                    self.pending = None

    async def _cached_result(
        self,
        request: Request,
        key: str,
        *,
        unique_names: bool,
        generation: int,
    ) -> tuple[Result, str | None] | None:
        data = await asyncio.to_thread(preview_cache.get, key)
        if not data:
            return None
        if generation != self.generation:
            raise asyncio.CancelledError
        with suppress(ValueError, TypeError, RecursionError):
            decoded = msgspec.json.decode(data, type=object)
            if not (_is_list(decoded) and len(decoded) == (4 if unique_names else 3)):
                return None
            text, log, icon = decoded[:3]
            if not (
                isinstance(text, str)
                and isinstance(log, str)
                and (icon is None or isinstance(icon, str))
                and 0 < len(text.encode()) <= LIMIT
                and len(log.encode()) <= LIMIT
            ):
                return None
            if unique_names:
                aliases = decoded[3]
                canonical = set(text.splitlines())
                if not _is_dict(aliases) or not all(
                    isinstance(v, str) and v in canonical for v in aliases.values()
                ):
                    raise ValueError("Invalid cached aliases")
                self.aliases = {
                    name: value for name, value in aliases.items() if isinstance(value, str)
                }
            return self._remember(request, (Result(0, text.encode(), log.encode()), icon))
        return None

    async def _fetch(
        self,
        source: Source,
        request: Request,
        generation: int,
        *,
        unique_names: bool,
    ) -> tuple[Result, str | None]:
        if request.kind in {"unique", "table"} and not request.selector:
            result, aliases = await asyncio.to_thread(_bundled_names, source, request.kind)
            if generation != self.generation:
                raise asyncio.CancelledError
            if unique_names:
                self.aliases = aliases
            return result, None
        return await self._serial(source, request, generation)

    def _store(
        self,
        key: str,
        result: Result,
        icon: str | None,
        *,
        unique_names: bool,
    ) -> None:
        parts: list[object] = [
            result.stdout.decode(),
            result.stderr.decode(errors="replace"),
            icon,
        ]
        if unique_names and self.aliases is not None:
            parts.append(self.aliases)
        self.writer.submit(key, json.dumps(parts).encode())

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
        cached = self.cached(source, kind, name)
        if cached is not None:
            return cached
        key = await self._key(source, request)
        generation = self.generation
        if key:
            cached = await self._cached_result(
                request, key, unique_names=unique_names, generation=generation
            )
            if cached is not None:
                return cached
        await coalesce(flush)
        if generation != self.generation:
            raise asyncio.CancelledError
        result, icon = await self._fetch(source, request, generation, unique_names=unique_names)
        if generation != self.generation:
            raise asyncio.CancelledError
        if result.returncode or not result.stdout.strip() or len(result.stdout) > LIMIT:
            return result, icon
        if key:
            self._store(key, result, icon, unique_names=unique_names)
        return self._remember(request, (result, icon))


if __name__ == "__main__":
    _serve()
