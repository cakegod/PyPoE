"""Run a local PyPoE request without sharing the terminal or app state."""

import asyncio
import os
import sys
from contextlib import suppress
from pathlib import Path
from typing import NamedTuple

from PyPoE.cli.contract import ReleasePublication

# Keep one extra byte as an overflow marker. Never use these previews to save files.
LIMIT = 64 * 1024
REPORT_LIMIT = 4 * 1024 * 1024

# Ordinary previews and exports inherit runtime paths only.
_RUNTIME_PATHS = (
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


class Result(NamedTuple):
    returncode: int
    stdout: bytes
    stderr: bytes


async def _drain(stream: asyncio.StreamReader | None, limit: int = LIMIT) -> bytes:
    if stream is None:
        raise RuntimeError("Missing CLI output pipe.")
    data = bytearray()
    while block := await stream.read(16384):
        if len(data) <= limit:
            data.extend(block[: limit + 1 - len(data)])
    return bytes(data)


async def run_cli(argv: tuple[str, ...], *, durable: bool = False) -> Result:
    """Use the interpreter and package that started the app, not PATH or the user's cwd."""
    return await _run(argv, durable, _RUNTIME_PATHS)


async def run_publication(request: ReleasePublication) -> Result:
    """Only the confirmed release CLI can inherit the two Bot Password settings."""
    argv = request.argv
    if (
        argv[:2] != ("release", "publish")
        or not {"--reviewed", "--reviewed-sha256", "--topic", "--limit", "--no-input"} <= set(argv)
        or {"--install-site", "--all", "--offline", "--wiki-snapshot"}.intersection(argv)
    ):
        raise ValueError("Expected a limited, reviewed article publication.")
    return await _run(argv, True, (*_RUNTIME_PATHS, "PYPOE_BOT_USER", "PYPOE_BOT_PASSWORD"))


async def _run(argv: tuple[str, ...], durable: bool, environment: tuple[str, ...]) -> Result:
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-B",
        "-E",
        "-X",
        "utf8",
        "-m",
        "PyPoE",
        *argv,
        cwd=Path(__file__).resolve().parents[2],
        env={key: os.environ[key] for key in environment if key in os.environ},
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    # Keep both readers alive until the child exits, even on cancellation: waiting
    # for a child while either pipe is full can deadlock.
    limit = REPORT_LIMIT if argv[:2] == ("gem", "inspect") else LIMIT
    done = asyncio.gather(process.wait(), _drain(process.stdout, limit), _drain(process.stderr))
    try:
        async with asyncio.timeout(None if durable else 30):
            status, stdout, stderr = await asyncio.shield(done)
    except (OSError, asyncio.CancelledError):
        # A writer may have an unpublished .part file. Let the CLI finish its
        # atomic write or clean up on failure before reporting cancellation.
        if not durable:
            with suppress(ProcessLookupError):
                process.kill()
        await asyncio.gather(done, process.wait(), return_exceptions=True)
        raise
    return Result(status, stdout, stderr)
