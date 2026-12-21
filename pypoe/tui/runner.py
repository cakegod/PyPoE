"""Run a local PyPoE request without sharing the terminal or app state."""

from __future__ import annotations

import asyncio
import json
import math
import os
import secrets
import signal
import sys
from contextlib import suppress
from contextvars import ContextVar
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, Protocol, cast

import msgspec

from pypoe.support.progress import CHANNEL, Progress
from pypoe.tui.calls import gather_tasks, require_scheduled
from pypoe.tui.wiki_channel import WikiChannel

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from pypoe.tui.session import PublisherLogin, ReaderLogin
    from pypoe.wiki.contract import ReleasePublication

_PACKAGE_ROOT = Path(__file__).resolve().parents[2]

progress_listener: ContextVar[Callable[[Progress], None] | None] = ContextVar(
    "progress_listener", default=None
)

# Keep one extra byte as an overflow marker. Never use these previews to save files.
LIMIT = 64 * 1024
REPORT_LIMIT = 4 * 1024 * 1024

# Ordinary previews and exports inherit runtime paths only.
RUNTIME_PATHS = (
    "SYSTEMROOT",
    "WINDIR",
    "PATH",
    "LD_LIBRARY_PATH",
    "DYLD_LIBRARY_PATH",
    "DYLD_FALLBACK_LIBRARY_PATH",
    "TMP",
    "TEMP",
    "TMPDIR",
)


_READ_CHUNK = 4096


def plain_text(text: str) -> str:
    """Escape nonprinting code points without changing accents or JSON string values.

    Returns:
        The computed value.
    """
    if type(text) is str:
        if text.isprintable():
            return text
        # Bound the fallback's per-character list without clipping the report.
        if len(text) > LIMIT:
            return "".join(plain_text(text[i : i + LIMIT]) for i in range(0, len(text), LIMIT))
        # The only nonprinting characters allowed in local names are French spaces.
        shown = text.replace("\u00a0", r"\u00a0").replace("\u202f", r"\u202f")
        if shown.replace("\n", "").replace("\t", "").isprintable():
            return shown
    return "".join(c if c.isprintable() or c in "\n\t" else json.dumps(c)[1:-1] for c in text)


class Result(NamedTuple):
    returncode: int
    stdout: bytes
    stderr: bytes


class Runner(Protocol):
    def __call__(self, argv: tuple[str, ...], /, *, durable: bool = False) -> Awaitable[Result]: ...


async def _drain(stream: asyncio.StreamReader | None, limit: int = LIMIT) -> bytes:
    if stream is None:
        raise RuntimeError("Missing CLI output pipe.")
    data = bytearray()
    while bool(block := await stream.read(16384)):
        if len(data) <= limit:
            data.extend(block[: limit + 1 - len(data)])
    return bytes(data)


def _progress_event(payload: bytes) -> Progress | None:
    """Decode and validate one progress record from the child channel.

    Returns:
        The decoded progress record, or None for invalid records.
    """
    try:
        raw = msgspec.json.decode(payload, type=object)
    except msgspec.DecodeError:
        return None
    if not isinstance(raw, dict):
        return None
    fields = cast("dict[str, object]", raw)
    phase = fields.get("phase")
    done = fields.get("done")
    total = fields.get("total")
    unit = fields.get("unit", "")
    detail = fields.get("detail", "")
    rate = fields.get("rate", 0)
    if not (
        type(phase) is str
        and phase.isprintable()
        and type(unit) is str
        and unit.isprintable()
        and type(detail) is str
        and detail.isprintable()
    ):
        return None
    if not (type(done) is int and 0 <= done < 2**63 and type(total) is int and 0 <= total < 2**63):
        return None
    if not (
        isinstance(rate, (int, float))
        and not isinstance(rate, bool)
        and math.isfinite(rate)
        and rate >= 0
    ):
        return None
    return Progress(phase, done, total, unit, detail, float(rate))


async def _diagnostics(stream: asyncio.StreamReader | None, limit: int, tag: str) -> bytes:
    """Strip only this run's frames, even after diagnostic capture fills up.

    Returns:
        The computed value.
    """
    listener = progress_listener.get()
    if not bool(listener) or stream is None:
        return await _drain(stream, limit)
    marker = b"\x1e" + tag.encode() + b":"
    data = bytearray()
    pending = b""
    while bool(chunk := await stream.read(16384)):
        pending += chunk
        while bool(pending):
            index = pending.find(b"\x1e")
            if index != 0:
                count = len(pending) if index < 0 else index
                data.extend(pending[: min(count, limit + 1 - len(data))])
                pending = pending[count:]
                continue
            end = pending.find(b"\n")
            if (
                end < 0
                and len(pending) < _READ_CHUNK
                and (pending.startswith(marker) or marker.startswith(pending))
            ):
                break
            if 0 < end < _READ_CHUNK and pending.startswith(marker):
                event = _progress_event(pending[len(marker) : end])
                if event is not None:
                    listener(event)
                    pending = pending[end + 1 :]
                    continue
            if len(data) <= limit:
                data.append(30)
            pending = pending[1:]
    return bytes(data) + pending[: limit + 1 - len(data)]


# An explicit stop of a resumable job differs from incidental cancellation
# (e.g. shutting down the app), which must still wait for durable writes.
_STOP = object()


def stop_progress(task: asyncio.Task[None]) -> None:
    def stop() -> None:
        if bool(task.done() or task.cancelling()):
            return
        if task.cancel(_STOP) or task.done():
            return

    # Let even a just-created task enter its try/finally before cancelling it.
    require_scheduled(asyncio.get_running_loop().call_soon(stop), "stop callback")


async def run_cli(
    argv: tuple[str, ...], *, durable: bool = False, reader: ReaderLogin | None = None
) -> Result:
    """Use the interpreter and package that started the app, not PATH or the user's cwd.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input.
    """
    environment = RUNTIME_PATHS
    if (
        (
            argv[:3] in {("wiki", "compare", "--live"), ("wiki", "audit", "--live")}
            or argv[:2] == ("wiki", "verify")
        )
        and "--login-reader" in argv
        and not bool({"--offline", "--wiki-snapshot"}.intersection(argv))
    ):
        if reader is not None:
            return await _run(
                argv, durable=durable, environment=environment, channel=WikiChannel(reader)
            )
        raise ValueError("Select a verified account under Settings → Wiki account.")
    return await _run(argv, durable=durable, environment=environment)


async def run_publication(request: ReleasePublication, publisher: PublisherLogin) -> Result:
    """Only the confirmed release CLI can request reviewed edits.

    Returns:
        The computed value.
    """
    channel = await asyncio.to_thread(WikiChannel.reviewed, publisher.reader, request)
    return await _run(request.argv, durable=True, environment=RUNTIME_PATHS, channel=channel)


async def _run(
    argv: tuple[str, ...],
    *,
    durable: bool,
    environment: tuple[str, ...],
    channel: WikiChannel | None = None,
) -> Result:
    env = {key: os.environ[key] for key in environment if key in os.environ}
    tag = secrets.token_hex(16)
    if bool(progress_listener.get()):
        env[CHANNEL] = tag
    command = (
        sys.executable,
        "-B",
        "-E",
        "-X",
        "utf8",
        "-m",
        "pypoe",
        *argv,
    )
    if channel is not None:
        process, service = await channel.spawn(
            *command,
            cwd=_PACKAGE_ROOT,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    else:
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=_PACKAGE_ROOT,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        service = None
    # Keep both readers alive until the child exits, even on cancellation: waiting
    # for a child while either pipe is full can deadlock.
    limit = REPORT_LIMIT if argv[:2] == ("gem", "inspect") else LIMIT
    done = asyncio.gather(
        process.wait(), _drain(process.stdout, limit), _diagnostics(process.stderr, LIMIT, tag)
    )
    try:
        async with asyncio.timeout(None if durable else 30):
            status, stdout, stderr = await asyncio.shield(done)
    except (OSError, asyncio.CancelledError) as exc:
        if isinstance(exc, asyncio.CancelledError) and exc.args == (_STOP,):
            # Give the CLI time to close reports, roll back SQLite transactions
            # and clean up staged files. Never wait indefinitely on a stuck read.
            if os.name == "posix":
                with suppress(ProcessLookupError):
                    process.send_signal(signal.SIGINT)
                _, pending_after_stop = await asyncio.wait([done], timeout=2)
                if bool(pending_after_stop) and process.returncode is None:
                    with suppress(ProcessLookupError):
                        process.kill()
            if process.returncode is None:
                with suppress(ProcessLookupError):
                    process.kill()
        elif not durable:
            with suppress(ProcessLookupError):
                process.kill()
        await gather_tasks(done, process.wait())
        raise
    finally:
        if service is not None and (service.cancel() or service.done()):
            await gather_tasks(service)
    return Result(status, stdout, stderr)
