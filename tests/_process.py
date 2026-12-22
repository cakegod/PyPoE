"""Async subprocess helpers for tests that exercise interpreter boundaries."""

import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import TYPE_CHECKING, TypedDict, Unpack, final

if TYPE_CHECKING:
    from collections.abc import Coroutine, Mapping, Sequence


def blocking[T](coroutine: Coroutine[object, object, T]) -> T:
    """Run a separate process loop when a Textual test already owns this thread."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coroutine).result()


_spawn = asyncio.create_subprocess_exec
DEVNULL = asyncio.subprocess.DEVNULL
PIPE = asyncio.subprocess.PIPE


@final
class ProcessError(Exception):
    """A child process returned a non-zero status when check was requested."""

    result: ProcessResult

    def __init__(self, result: ProcessResult) -> None:
        super().__init__(f"Process exited with status {result.returncode}")
        self.result = result


@final
class ProcessTimeoutError(TimeoutError):
    """A child process did not finish within the requested timeout."""

    timeout: float
    returncode: int

    def __init__(self, timeout: float, returncode: int) -> None:
        super().__init__(f"Process timed out after {timeout} seconds")
        self.timeout = timeout
        self.returncode = returncode


@dataclass(frozen=True, slots=True)
class ProcessResult:
    """Completed process status and decoded streams."""

    returncode: int
    stdout: str
    stderr: str

    def check_returncode(self) -> None:
        """Raise ProcessError when the exit status is non-zero.

        Raises:
            ProcessError: The child process failed.
        """
        if self.returncode:
            raise ProcessError(self)


class RunOptions(TypedDict, total=False):
    """Keyword options for run_process."""

    input_data: bytes

    cwd: str | os.PathLike[str] | None
    env: Mapping[str, str] | None
    stdin: int | None
    capture_output: bool
    text: bool
    encoding: str | None
    timeout: float | None
    check: bool


class ProcessOptions(TypedDict, total=False):
    """Keyword options for Process."""

    cwd: str | os.PathLike[str] | None
    env: Mapping[str, str] | None
    stdin: int | None
    stdout: int | None
    stderr: int | None


@dataclass(frozen=True, slots=True)
class _RunSpec:
    input_data: bytes | None
    cwd: str | None
    env: Mapping[str, str] | None
    stdin: int | None
    capture_output: bool
    encoding: str | None
    timeout: float | None


def _arguments(args: Sequence[str | os.PathLike[str]]) -> list[str]:
    return [os.fspath(arg) for arg in args]


def _decode(stream: bytes | None, encoding: str | None) -> str:
    if stream is None:
        return ""
    return stream.decode(encoding or "utf-8")


async def _run_async(argv: list[str], spec: _RunSpec) -> ProcessResult:
    process = await _spawn(
        *argv,
        cwd=spec.cwd,
        env=None if spec.env is None else dict(spec.env),
        stdin=PIPE if spec.input_data is not None else spec.stdin,
        stdout=PIPE if spec.capture_output else None,
        stderr=PIPE if spec.capture_output else None,
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(spec.input_data), spec.timeout)
    except TimeoutError:
        process.kill()
        returncode = await process.wait()
        if spec.timeout is None:
            raise
        raise ProcessTimeoutError(spec.timeout, returncode) from None
    return ProcessResult(
        process.returncode if process.returncode is not None else -1,
        _decode(stdout, spec.encoding),
        _decode(stderr, spec.encoding),
    )


def run_process(
    args: Sequence[str | os.PathLike[str]], **options: Unpack[RunOptions]
) -> ProcessResult:
    """Run a child process without importing subprocess.

    Returns:
        The completed process result.
    """
    cwd = options.get("cwd")
    spec = _RunSpec(
        input_data=options.get("input_data"),
        cwd=None if cwd is None else os.fspath(cwd),
        env=options.get("env"),
        stdin=options.get("stdin"),
        capture_output=options.get("capture_output", False),
        encoding=options.get("encoding"),
        timeout=options.get("timeout"),
    )
    result = blocking(_run_async(_arguments(args), spec))
    if options.get("check"):
        result.check_returncode()
    return result


@final
class Process:
    """Long-lived child process with a poll/wait/kill interface for TTY tests."""

    _loop: asyncio.AbstractEventLoop
    _process: asyncio.subprocess.Process

    def __init__(
        self, args: Sequence[str | os.PathLike[str]], **options: Unpack[ProcessOptions]
    ) -> None:
        cwd = options.get("cwd")
        env = options.get("env")
        self._loop = asyncio.new_event_loop()
        self._process = self._loop.run_until_complete(
            asyncio.create_subprocess_exec(
                *_arguments(args),
                cwd=None if cwd is None else os.fspath(cwd),
                env=None if env is None else dict(env),
                stdin=options.get("stdin"),
                stdout=options.get("stdout"),
                stderr=options.get("stderr"),
            )
        )

    def poll(self) -> int | None:
        """Return the exit status if the process has finished.

        Returns:
            The exit status, or None while the process runs.
        """
        self._loop.run_until_complete(asyncio.sleep(0))
        return self._process.returncode

    def wait(self, timeout: float | None = None) -> int:
        """Wait for the process to finish.

        Returns:
            The process exit status.
        """

        async def wait_for_exit() -> int:
            if timeout is None:
                return await self._process.wait()
            try:
                return await asyncio.wait_for(self._process.wait(), timeout)
            except TimeoutError as exc:
                raise ProcessTimeoutError(timeout, -1) from exc

        return self._loop.run_until_complete(wait_for_exit())

    def kill(self) -> None:
        """Terminate the child process immediately."""
        self._process.kill()

    def close(self) -> None:
        """Close the private event loop after the child process is finished."""
        self._loop.close()
