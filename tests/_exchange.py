"""Line-framed transport for native tests with simulated I/O.

The child makes requests against the same fake services as the Python tests.
Only named callbacks are available. An assertion in a fake must fail the test,
even if the caller is expecting an application error.
"""

import asyncio
import sys
from collections.abc import Callable, Iterator, Mapping
from typing import TYPE_CHECKING, cast

import msgspec
import pytest

from tests._native import _transport
from tests._process import blocking

if TYPE_CHECKING:
    from tests._native import Native

type Service = Callable[[str, list[object], dict[str, object]], object]


def _answer(message: bytes, serve: Service) -> bytes:
    name, args, kwargs = msgspec.json.decode(
        message, type=tuple[str, list[object], dict[str, object]]
    )
    try:
        value = serve(name, args, kwargs)
        if isinstance(value, Iterator):
            value = list(cast("Iterator[object]", value))
        reply = ["ok", _transport(value)]
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as error:
        reply = [type(error).__name__, str(error), getattr(error, "code", None)]
    return msgspec.json.encode(reply) + b"\n"


async def _exchange(driver: Native, operation: str, values: object, serve: Service) -> object:
    process = await asyncio.create_subprocess_exec(
        driver.program,
        operation,
        "--stream",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        limit=64 * 1024 * 1024,
    )
    reader, writer, err = process.stdout, process.stdin, process.stderr
    assert reader
    assert writer
    assert err
    errors = asyncio.create_task(err.read())
    try:
        async with asyncio.timeout(90):
            writer.write(msgspec.json.encode(_transport(values)) + b"\n")
            await writer.drain()
            line = await reader.readline()
            while line.startswith(b"call\t"):
                writer.write(_answer(line[5:], serve))
                await writer.drain()
                line = await reader.readline()
            writer.close()
            extra = await reader.read()
            code = await process.wait()
            stderr = await errors
            if code or extra or stderr or not line.startswith(b"ok\t"):
                pytest.fail(
                    f"{operation} exited with {code}: {line[:500]!r} {extra[:500]!r} {stderr[:1000]!r}"
                )
            return msgspec.json.decode(line[3:], type=object)
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
        writer.close()
        _ = await errors


def exchange(driver: Native, operation: str, values: object, serve: Service) -> object:
    return blocking(_exchange(driver, operation, values, serve))


def console(driver: Native, operation: str, values: object, serve: Service) -> int:
    result = exchange(driver, operation, values, serve)
    assert isinstance(result, list)
    status, out, err, exception = cast("list[object]", result)
    assert isinstance(status, int)
    assert isinstance(out, str)
    assert isinstance(err, str)
    _ = sys.stdout.write(out)
    _ = sys.stderr.write(err)
    if exception:
        raise SystemExit(str(exception))
    return status


def service(handlers: Mapping[str, Callable[..., object]]) -> Service:
    def serve(name: str, args: list[object], kwargs: dict[str, object]) -> object:
        assert name in handlers, f"Unexpected service request: {name}"
        return handlers[name](*args, **kwargs)

    return serve


class Command:
    """Optional I/O overrides scoped to a single test invocation."""

    def __init__(self) -> None:
        self.prepare: Callable[[], None] | None = None
        self.service: Service | None = None
        self.options: dict[str, object] = {}
        self.intercept: set[str] = set()
        self.events: list[tuple[str, list[object]]] = []

    def run(self, driver: Native, args: list[str], answers: str = "") -> tuple[int, str, str]:
        assert self.service
        result = exchange(driver, "cli.run", [args, answers, self.options], self.service)
        assert isinstance(result, list)
        code, output, errors = cast("list[object]", result)
        assert isinstance(code, int)
        assert isinstance(output, str)
        assert isinstance(errors, str)
        return code, output, errors
