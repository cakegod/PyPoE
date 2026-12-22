"""Small test driver for library APIs without a public command.

Each request is independent. A rejected input and a crashed or unavailable
implementation must never satisfy the same assertion.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast, final

import msgspec
import pytest

from pypoe.wiki.contract import ReleasePreview, ReleasePublication
from tests._process import run_process

if TYPE_CHECKING:
    from collections.abc import Callable


@final
@dataclass(frozen=True, slots=True)
class Native:
    program: Path

    def _invoke(self, operation: str, values: tuple[object, ...], raw: bytes | None) -> str:
        data = msgspec.json.encode(values, enc_hook=_path) if raw is None else raw
        result = run_process(
            [self.program, operation],
            input_data=data,
            capture_output=True,
            encoding="utf-8",
            timeout=60,
        )
        if result.returncode or result.stderr:
            pytest.fail(f"{operation} exited with {result.returncode}: {result.stderr[:1000]}")
        return result.stdout

    def __call__(self, operation: str, *values: object, raw: bytes | None = None) -> object:
        result = self._invoke(operation, values, raw)
        if not result.startswith("ok\t"):
            pytest.fail(f"{operation} did not return a value: {result[:500]}")
        return msgspec.json.decode(result[3:], type=object)

    def reject(self, operation: str, *values: object, raw: bytes | None = None) -> str:
        result = self._invoke(operation, values, raw)
        if not result.startswith("error\t") or not result[6:].strip():
            pytest.fail(f"{operation} should have rejected the input: {result[:500]}")
        return result[6:].removesuffix("\n")


def _path(value: object) -> str:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, SimpleNamespace):
        if callable(only := vars(value).get("only")):
            return only()
        return {key: v for key, v in vars(value).items() if not callable(v)}
    if isinstance(value, Mapping):
        return dict(cast("Mapping[object,object]", value))
    raise TypeError(f"Unsupported test input: {type(value)}")


def _transport(value: object) -> object:
    return msgspec.json.decode(msgspec.json.encode(value, enc_hook=_path), type=object)


def _observe(
    driver: Native,
    operation: str,
    original: Callable[..., object],
    called: list[str],
) -> Callable[..., object]:
    """Compare every call in a parameterized test including those inside lambdas."""

    def check(*args: object, **kwargs: object) -> object:
        # Capture before invocation so Python cannot mutate the native inputs.
        from tests.unit.wiki._builders import _copy

        data = [args, kwargs]
        payload = _transport(
            _copy(data, {})
            if operation in {"skills.gem_names", "skills.select_gem", "skills.effect_properties"}
            else data
        )
        context: dict[str, object] = {}
        if operation == "cache.gem_cache.fingerprint":
            context["package"] = original.__globals__["DIR"]
        if operation == "cache.client_index.client_key":
            context["package"] = str(Path(original.__globals__["__file__"]).parents[2])
        if operation.startswith("contract."):
            context["tuples"] = [name for name, value in kwargs.items() if isinstance(value, tuple)]
        called.append(operation)
        try:
            expected = original(*args, **kwargs)
            streaming = isinstance(expected, Iterator)
            if streaming:
                expected = list(cast("Iterator[object]", expected))
        except (ValueError, TypeError, KeyError, OSError) as error:
            assert driver.reject(operation, payload, context) == str(error)
            raise
        if isinstance(expected, (ReleasePreview, ReleasePublication)):
            # Use the same nonce for both builders. No path, argv or other
            # expected output is supplied to the native implementation.
            context["nonce"] = expected.directory.name
        actual = driver(operation, payload, context)
        if isinstance(expected, (set, frozenset)):
            assert actual == _transport(sorted(cast("set[object]", expected), key=str))
        elif hasattr(expected, "argv"):
            assert actual == _transport([expected, expected.argv])
        else:
            assert actual == _transport(expected)
        return iter(cast("list[object]", expected)) if streaming else expected

    return check


def compare_calls(
    request: pytest.FixtureRequest, patch: pytest.MonkeyPatch, driver: Native
) -> Iterator[None]:
    mark = request.node.get_closest_marker("shared_native")
    if mark is None or not mark.args:
        pytest.fail("Specify a native call to compare")
    module = request.module
    called: list[str] = []
    for operation in mark.args:
        assert isinstance(operation, str)
        _, *path, name = operation.split(".")
        owner = module
        for parent in path:
            owner = getattr(owner, parent)
        original = cast("Callable[...,object]", getattr(owner, name))
        patch.setattr(owner, name, _observe(driver, operation, original, called))
    yield
    assert called, f"No native call exercised for {request.node.nodeid}"
