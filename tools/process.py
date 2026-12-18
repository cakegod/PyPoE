"""Small typed process runner shared by repository tools."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path


@dataclass(frozen=True, slots=True)
class ProcessResult:
    returncode: int
    stdout: bytes
    stderr: bytes


@dataclass(frozen=True, slots=True)
class TextProcessResult:
    returncode: int
    stdout: str
    stderr: str


class ProcessTimeoutError(TimeoutError):
    """A child process exceeded its time limit."""


class ProcessError(RuntimeError):
    """A child process returned a non-zero status."""


async def _communicate(
    command: Sequence[str],
    *,
    cwd: str | Path | None,
    env: Mapping[str, str] | None,
    input_data: bytes | None,
    limit_seconds: float | None,
) -> tuple[int, bytes, bytes]:
    process = await asyncio.create_subprocess_exec(
        *command,
        cwd=cwd,
        env=env,
        stdin=asyncio.subprocess.PIPE if input_data is not None else None,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(input_data), limit_seconds)
    except TimeoutError as exc:
        process.kill()
        status = await process.wait()
        msg = f"Process timed out after {limit_seconds} seconds (exit {status}): {command!r}"
        raise ProcessTimeoutError(msg) from exc
    returncode = process.returncode if process.returncode is not None else -1
    return returncode, stdout, stderr


def run(
    command: Sequence[str],
    *,
    cwd: str | Path | None = None,
    env: Mapping[str, str] | None = None,
    input_data: bytes | None = None,
    timeout: float | None = None,
) -> ProcessResult:
    returncode, stdout, stderr = asyncio.run(
        _communicate(command, cwd=cwd, env=env, input_data=input_data, limit_seconds=timeout)
    )
    return ProcessResult(returncode, stdout, stderr)


def run_text(
    command: Sequence[str],
    *,
    cwd: str | Path | None = None,
    env: Mapping[str, str] | None = None,
    input_text: str | None = None,
    timeout: float | None = None,
) -> TextProcessResult:
    input_data = input_text.encode("utf-8") if input_text is not None else None
    result = run(command, cwd=cwd, env=env, input_data=input_data, timeout=timeout)
    return TextProcessResult(
        result.returncode,
        result.stdout.decode("utf-8"),
        result.stderr.decode("utf-8"),
    )


def check_output(
    command: Sequence[str],
    *,
    cwd: str | Path | None = None,
    env: Mapping[str, str] | None = None,
    timeout: float | None = None,
) -> bytes:
    result = run(command, cwd=cwd, env=env, timeout=timeout)
    if result.returncode:
        msg = f"Command failed with status {result.returncode}: {command!r}"
        raise ProcessError(msg)
    return result.stdout
