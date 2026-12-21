"""One TUI account owns the session across otherwise isolated Wiki jobs."""

from typing import TYPE_CHECKING, cast
from unittest.mock import Mock

import pytest

from pypoe.tui.session import ReaderLogin, Session, Source
from pypoe.wiki.api import WikiAPI, WikiRefusalError
from pypoe.wiki.sites import POE1, POE2

from . import MockObject, attr, set_attr, typed_mock

if TYPE_CHECKING:
    from pathlib import Path

    from requests import Session as RequestsSession

    from pypoe.support.progress import Progress


_EXPECTED_LOGIN_ATTEMPTS = 2
_EXPECTED_QUERY_LIMIT = 5000
_EXPECTED_READ_BATCH = 500
_MIN_READS = 3


def _api(reader: ReaderLogin) -> MockObject:
    api = reader.api
    assert isinstance(api, Mock)
    return typed_mock(api)


def _request(api: MockObject) -> Mock:
    return cast("Mock", attr(api, "_request"))


@pytest.fixture
def reader(monkeypatch: pytest.MonkeyPatch) -> ReaderLogin:
    api = typed_mock(Mock(reader_name="Alice", title_limit=500, list_limit=5000, site=POE2))
    api.login_reader.return_value = frozenset({"edit", "apihighlimits"})

    def make_api(game: int) -> MockObject:
        del game
        return api

    monkeypatch.setattr("pypoe.tui.session.WikiAPI", make_api)
    return ReaderLogin.connect("Alice@Wiki", "fake-test-password")


def test_session_reused_and_closed_on_switch_and_sign_out(reader: ReaderLogin) -> None:
    app = Session()
    app.reader = reader
    api = _api(reader)
    for _ in range(3):
        assert bool(reader.request("GET", {"action": "query"}, publishing=False))
    api.login_reader.assert_called_once()
    api.session.close.assert_not_called()
    app.reader = ReaderLogin("Bob@Wiki", "other", 50)
    api.session.close.assert_called_once()
    with pytest.raises(ValueError, match="ended"):
        assert bool(reader.request("GET", {"action": "query"}, publishing=False))
    other = app.reader
    app.reader = None
    assert other is not None
    assert other.closed
    assert not bool(other.password)


@pytest.mark.parametrize("outcome", ["ok", "rejected", "changed", "failed", "twice"])
def test_renew_only_rejected_read_once(reader: ReaderLogin, outcome: str) -> None:
    api = _api(reader)
    expired = WikiRefusalError("assertuserfailed", "expired")
    _request(api).side_effect = [expired, expired if outcome == "twice" else {"ok": True}]
    if outcome == "changed":
        api.login_reader.return_value = frozenset()
    elif outcome == "failed":
        api.login_reader.side_effect = ValueError("sensitive")
    elif outcome == "rejected":

        def change_user(*_args: object) -> frozenset[str]:
            api.reader_name = "Bob"
            return reader.rights

        api.login_reader.side_effect = change_user
    if outcome == "ok":
        assert reader.request("GET", {}, publishing=False) == {"ok": True}
        assert not reader.closed
    else:
        with pytest.raises(ValueError, match="expired"):
            assert bool(reader.request("GET", {}, publishing=False))
        assert reader.closed
        api.session.close.assert_called_once()
    assert api.login_reader.call_count == _EXPECTED_LOGIN_ATTEMPTS
    assert _request(api).call_count == (2 if outcome in {"ok", "twice"} else 1)


@pytest.mark.parametrize(
    ("method", "publishing", "code"),
    [
        ("POST", True, "assertuserfailed"),
        ("GET", True, "assertuserfailed"),
        ("GET", False, "permissiondenied"),
    ],
)
def test_no_replay_of_publication_or_unrelated_refusal(
    reader: ReaderLogin, method: str, *, publishing: bool, code: str
) -> None:
    api = _api(reader)
    _request(api).side_effect = WikiRefusalError(code, "stopped")
    with pytest.raises(WikiRefusalError):
        assert bool(reader.request(method, {}, publishing=publishing))
    _request(api).assert_called_once()
    api.login_reader.assert_called_once()


async def test_two_comparisons_and_download_reuse_one_session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import json

    import requests

    from pypoe.tui.runner import progress_listener, run_cli
    from pypoe.wiki.contract import release_preview

    logins: list[object] = []
    reads: list[RequestsSession] = []

    def respond(
        session: RequestsSession,
        method: str,
        _url: str,
        *,
        params: dict[str, object],
        data: dict[str, object] | None,
        **_kwargs: object,
    ) -> Mock:
        if bool(data) and data["action"] == "login":
            logins.append(data["lgname"])
            cookie = session.cookies.set("wiki", "simulated-login")
            assert cookie is not None
            payload = {"login": {"result": "Success"}}
        elif params.get("meta") == "tokens":
            payload = {"query": {"tokens": {"logintoken": "fake"}}}
        elif params.get("meta") == "userinfo":
            payload = {"query": {"userinfo": {"name": "Alice", "rights": ["apihighlimits"]}}}
        else:
            assert params["assert"] == "user"
            assert params["assertuser"] == "Alice"
            assert session.cookies.get("wiki") == "simulated-login"
            reads.append(session)
            payload = _wiki_response(method, **params)
        return Mock(status_code=200, headers={}, json=lambda: payload)

    monkeypatch.setattr(requests.Session, "request", respond)

    def no_wait(_delay: object) -> None:
        return None

    monkeypatch.setattr("pypoe.wiki.api._wait", no_wait)
    reader = ReaderLogin.connect("Alice@Wiki", "fake-test-password")
    cache = tmp_path / "cache.sqlite"
    output = tmp_path / "download"
    events: list[Progress] = []

    token = progress_listener.set(events.append)
    for _ in range(2):
        job = release_preview(
            "todo",
            patch="1.0.0.2.8",
            data_dir=tmp_path,
            state_dir=tmp_path,
            live=True,
            login_reader=True,
            cache_file=cache,
        )
        result = await run_cli(job.argv, reader=reader)
        assert result.returncode == 0, result
    result = await run_cli(
        (
            "wiki",
            "audit",
            "--live",
            "--login-reader",
            "--cache-file",
            str(cache),
            "--output-dir",
            str(output),
        ),
        reader=reader,
    )
    assert result.returncode == 0, result
    report = cast("dict[str, object]", json.loads((output / "report.json").read_text()))
    assert report["pages"] == 1
    assert report["read_batch_limit"] == _EXPECTED_READ_BATCH
    assert logins == ["Alice@Wiki"]
    assert reader.api is not None
    assert len(reads) >= _MIN_READS
    assert set(reads) == {reader.api.session}
    reader.close()
    assert bool(events)
    assert not any("Signing in" in event.phase for event in events)
    progress_listener.reset(token)


def _wiki_response(method: str, **params: object) -> dict[str, object]:
    assert method == "GET"
    assert params["action"] == "query"
    if "list" in params:
        assert params["qplimit"] == _EXPECTED_QUERY_LIMIT
        return {"query": {"querypage": {"results": []}}}
    page: dict[str, object] = {"pageid": 42, "title": "Example", "ns": 0, "lastrevid": 7}
    if "pageids" in params:
        assert params["pageids"] == "42"
        slot = {"contentmodel": "wikitext", "content": "<!-- TODO: check -->\n" + "星" * 80000}
        page["revisions"] = [{"revid": 7, "slots": {"main": slot}}]
    else:
        assert params["gaplimit"] == _EXPECTED_QUERY_LIMIT
    return {
        "curtimestamp": "2026-01-01T00:00:00Z",
        "query": {"pages": [page] if not bool(params.get("gapnamespace")) else []},
    }


@pytest.mark.parametrize(
    ("method", "values"),
    [
        (
            "GET",
            {
                "action": "query",
                "meta": "tokens|userinfo",
                "uiprop": "rights|ratelimits",
                "assert": "user",
            },
        ),
        ("POST", {"action": "edit"}),
        ("POST", {"action": "parse", "text": "unsafe"}),
        ("POST", {"action": "parse", "oldid": 5, "text": "unsafe"}),
        ("POST", {"action": "parse", "oldid": 0}),
        ("POST", {"action": "login"}),
        ("GET", {"action": "logout"}),
    ],
)
def test_read_only_channel_cannot_arm_or_change_the_session(
    reader: ReaderLogin, method: str, values: dict[str, object]
) -> None:
    from pypoe.tui.wiki_channel import WikiChannel

    with pytest.raises(ValueError, match="not approved"):
        assert bool(WikiChannel(reader).exchange(method, values))
    _request(_api(reader)).assert_not_called()


def test_reader_can_render_an_exact_saved_revision_without_an_edit_token(
    reader: ReaderLogin,
) -> None:
    from pypoe.tui.wiki_channel import WikiChannel

    channel = WikiChannel(reader)
    values = {"action": "parse", "oldid": 7, "disableeditsection": 1, "prop": "text|revid"}
    assert bool(channel.exchange("POST", values))
    api = _api(reader)
    _request(api).assert_called_once_with("POST", **values)
    api.enable_edits.assert_not_called()


async def test_stop_interrupts_backoff_without_poisoning_shared_session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import asyncio
    from threading import Event

    from pypoe.tui.runner import run_cli, stop_progress
    from pypoe.wiki.api import WikiAPI

    api = WikiAPI()
    set_attr(api, "_reader", "Alice")
    reader = ReaderLogin("Alice@Wiki", "fake", 50, api=api)
    blocked = Event()

    def rate_limited(*_args: object, **kwargs: dict[str, object]) -> Mock:
        assert kwargs["params"]["assertuser"] == "Alice"
        blocked.set()
        return Mock(status_code=429, headers={})

    request = typed_mock(Mock(side_effect=rate_limited))
    monkeypatch.setattr(api.session, "request", request)

    job = asyncio.create_task(
        run_cli(
            (
                "wiki",
                "audit",
                "--live",
                "--login-reader",
                "--cache-file",
                str(tmp_path / "cache"),
                "--output-dir",
                str(tmp_path / "out"),
            ),
            reader=reader,
            durable=True,
        )
    )
    assert await asyncio.to_thread(blocked.wait, 6)
    stop_progress(cast("asyncio.Task[None]", job))
    with pytest.raises(asyncio.CancelledError):
        assert (await asyncio.wait_for(job, 5)).returncode >= 0
    request.assert_called_once()
    api.next_query = 0
    request.side_effect = None

    def empty_query() -> dict[str, object]:
        return {"query": {}}

    request.return_value = Mock(status_code=200, headers={}, json=empty_query)
    answer = await asyncio.wait_for(
        asyncio.to_thread(reader.request, "GET", {"action": "query"}, publishing=False), 3
    )
    assert answer == {"query": {}}
    reader.close()


def test_channel_pins_exact_reviewed_png_and_never_arms_a_noop_edit(
    reader: ReaderLogin, tmp_path: Path
) -> None:
    import base64
    import hashlib

    from pypoe.tui.wiki_channel import WikiChannel
    from pypoe.wiki.contract import release_preview

    build = "1.0.0.2.8"
    data = b"reviewed pixels"
    file = {
        "name": "Town.png",
        "sha256": hashlib.sha256(data).hexdigest(),
        "sha1": hashlib.sha1(data, usedforsecurity=False).hexdigest(),
    }
    from . import approved_request

    preview = release_preview("area", patch=build, data_dir=tmp_path, state_dir=tmp_path, live=True)
    job = approved_request(preview, before="text", after="text", uploads=[file])
    with pytest.raises(ValueError, match="upload rights"):
        assert bool(WikiChannel.reviewed(reader, job).account)
    reader.rights |= {"upload"}
    channel = WikiChannel.reviewed(reader, job)
    assert not cast("bool", attr(channel, "_approved"))
    packet = {
        "filename": file["name"],
        "build": build,
        "token": "job",
        "png": base64.b64encode(data).decode(),
    }
    with pytest.raises(ValueError, match=r"not approved|confirmed review"):
        assert bool(channel.exchange("upload", packet))
    api = _api(reader)
    set_attr(api, "_reader", "Alice")
    api.enable_edits.side_effect = lambda: WikiAPI.enable_edits(
        cast("WikiAPI", cast("object", api))
    )
    _request(api).return_value = {
        "query": {"userinfo": {"name": "Alice"}, "tokens": {"csrftoken": "private"}}
    }
    response = channel.exchange(
        "GET",
        {
            "action": "query",
            "meta": "tokens|userinfo",
            "uiprop": "rights|ratelimits",
            "assert": "user",
        },
    )
    assert isinstance(response, dict)
    query = cast("dict[str, object]", response["query"])
    tokens = cast("dict[str, object]", query["tokens"])
    assert tokens["csrftoken"] == "job"
    for wrong in (
        {"filename": "Other.png"},
        {"build": "1.0.0.0"},
        {"png": "YWJj"},
        {"token": "bad"},
    ):
        with pytest.raises(ValueError, match=r"not approved|confirmed review"):
            assert bool(channel.exchange("upload", packet | wrong))
    api.upload_png.assert_not_called()
    assert channel.exchange("upload", packet) == {}
    with pytest.raises(ValueError, match=r"not approved|confirmed review"):
        assert bool(channel.exchange("upload", packet))
    api.upload_png.assert_called_once_with("Town.png", data, build)
    _request(api).assert_called_once_with(
        "GET",
        action="query",
        meta="tokens|userinfo",
        uiprop="rights|ratelimits",
        **{"assert": "user"},
    )


def test_switching_games_isolates_active_accounts_and_copies(
    reader: ReaderLogin, tmp_path: Path
) -> None:
    session = Session()
    session.reader = reader
    session.wiki_copy = tmp_path / "two"
    session.source = Source(game=1)
    assert session.reader is session.wiki_copy is None
    with pytest.raises(ValueError, match="selected wiki"):
        session.reader = reader
    api = typed_mock(Mock(reader_name="One", site=POE1))
    session.reader = one = ReaderLogin(
        "One@Read", "secret", 50, api=cast("WikiAPI", cast("object", api)), game=1
    )
    session.wiki_copy = tmp_path / "one"
    session.source = Source(game=2)
    assert session.reader is reader
    assert session.wiki_copy == tmp_path / "two"
    session.reader = None
    assert reader.closed
    assert not one.closed
    session.source = Source(game=1)
    assert session.reader is one
    assert session.wiki_copy == tmp_path / "one"
    session.source = Source(game=2)
    session.close_readers()
    api.session.close.assert_called_once()
    assert one.closed
    assert not bool(one.password)


def test_mismatched_http_session_cannot_receive_a_login_or_open_a_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pypoe.tui.wiki_channel import WikiChannel

    api = typed_mock(Mock(reader_name="Two", site=POE2))

    def make_api(game: int) -> MockObject:
        del game
        return api

    monkeypatch.setattr("pypoe.tui.session.WikiAPI", make_api)
    with pytest.raises(ValueError, match="another wiki"):
        assert bool(ReaderLogin.connect("Test@Read", "test-only", 1).user)
    api.login_reader.assert_not_called()
    with pytest.raises(ValueError, match="different wiki"):
        assert bool(
            WikiChannel(
                ReaderLogin(
                    "Test@Read", "test-only", 50, api=cast("WikiAPI", cast("object", api)), game=1
                )
            ).account
        )
