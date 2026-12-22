"""Bridge native MediaWiki calls to the test's mocked server and clock."""

import functools
import time
from base64 import b64decode
from collections.abc import Iterator
from typing import TYPE_CHECKING, cast
from unittest.mock import Mock

import msgspec
import requests

from pypoe.wiki import api
from pypoe.wiki.api import Snapshot, WikiAPI, WikiRefusalError
from tests._exchange import exchange

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest

    from tests._native import Native

_STATE = (
    "title_limit",
    "list_limit",
    "account",
    "csrf",
    "_reader",
    "write_intervals",
    "next_query",
    "next_write",
    "request_stats",
)


def _call(wiki: WikiAPI, name: str, args: list[object], kwargs: dict[str, object]) -> object:
    if name == "monotonic":
        return time.monotonic()
    if name == "clock":
        return time.perf_counter()
    if name == "progress":
        return cast("Callable[...,object]", api.report_progress)(*args, **kwargs)
    if name == "wait":
        return cast("Callable[...,object]", vars(api)["_wait"])(*args)
    if name == "http":
        assert isinstance(wiki.session.request, Mock), "No real HTTP requests in unit tests"
        kwargs["timeout"] = tuple(cast("list[int]", kwargs["timeout"]))
        files = kwargs.get("files")
        if files is not None:
            filename, content, mime = cast("dict[str,list[str]]", files)["file"]
            kwargs["files"] = {"file": (filename, b64decode(content, validate=True), mime)}
        result = cast("requests.Response", wiki.session.request(*args, **kwargs))
        return [result.status_code, dict(result.headers), result.text]
    assert name in {"_request", "_send", "file_states"}
    assert name in vars(wiki), "Only injected transports may be called"
    if (name != "_request" or len(args) > 1) and len(args) > 1 and isinstance(args[1], str):
        args[1] = b64decode(args[1], validate=True)
    return cast("Callable[...,object]", vars(wiki)[name])(*args, **kwargs)


def _invoke(driver: Native, name: str, wiki: WikiAPI, *args: object, **kwargs: object) -> object:
    inputs = [
        list(cast("Iterator[object]", value)) if isinstance(value, Iterator) else value
        for value in args
    ]
    state = {key: getattr(wiki, key) for key in _STATE}
    mocks = [key for key in ("_request", "_send", "file_states") if key in vars(wiki)]
    result = exchange(
        driver, "wiki.call", [name, state, mocks, inputs, kwargs], functools.partial(_call, wiki)
    )
    assert isinstance(result, dict)
    output = cast("dict[str,object]", result)
    for key, value in cast("dict[str,object]", output["state"]).items():
        assert key in _STATE
        setattr(wiki, key, value)
    for key, data in cast("dict[str,object]", output["extras"]).items():
        target = kwargs[key]
        if isinstance(target, dict):
            cast("dict[str,str]", target).update(cast("dict[str,str]", data))
        elif isinstance(target, set):
            for item in cast("list[object]", data):
                cast("set[object]", target).add(
                    tuple(cast("list[str]", item)) if isinstance(item, list) else item
                )
        else:
            raise AssertionError(f"Unexpected result argument: {key}")
    if error := output.get("error"):
        if error == "Timeout":
            raise requests.Timeout
        if code := output.get("code"):
            raise WikiRefusalError(str(code), str(error))
        raise ValueError(str(error))
    value = output["value"]
    if name in {"snapshots", "recheck_pages"}:
        return msgspec.convert(value, type=dict[str, Snapshot | None])
    if name == "snapshot":
        return msgspec.convert(value, type=Snapshot)
    if name == "login_reader":
        return frozenset(cast("list[str]", value))
    if name in {"listings", "page_queries"}:
        return iter(cast("list[object]", value))
    return value


def install(driver: Native, patch: pytest.MonkeyPatch) -> Iterator[None]:
    calls: list[str] = []

    def method(name: str) -> Callable[..., object]:
        def invoke(wiki: WikiAPI, *args: object, **kwargs: object) -> object:
            calls.append(name)
            return _invoke(driver, name, wiki, *args, **kwargs)

        return invoke

    for name in (
        "request",
        "snapshots",
        "snapshot",
        "listings",
        "file_states",
        "image_index",
        "image_for_sha1",
        "upload_png",
        "replace_png",
        "login",
        "login_reader",
        "enable_edits",
        "save",
    ):
        patch.setattr(WikiAPI, name, method(name))
    for name in ("page_queries", "recheck_pages"):
        patch.setattr(api, name, method(name))
    yield
    assert calls, "No native API request"
