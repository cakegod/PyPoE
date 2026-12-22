import hashlib
import json
import time
from io import BytesIO
from typing import TYPE_CHECKING, cast
from unittest.mock import Mock, call
from urllib.parse import quote_plus

import pytest
import requests

from pypoe import __version__
from pypoe.wiki import api as update_api
from pypoe.wiki.api import API_URL, Snapshot, WikiAPI, WikiRefusalError
lazy from tests._native import Native

from ._checks import expect_result

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping

TWO = 2
PAGE_LIMIT = 500
FIVE = 5
SIX_THOUSAND = 6000
ANSWER = 42
ELEVEN = 11
LIST_LIMIT = 5000


def page(title: str, number: int) -> dict[str, object]:
    slot = {"contentmodel": "wikitext", "content": "Text " + title}
    return {
        "title": title,
        "ns": 0,
        "pageid": number,
        "revisions": [{"revid": number + 10, "slots": {"main": slot}}],
    }


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_batch_resolves_normalizations_redirects_and_missing_targets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = WikiAPI()
    query = {
        "pages": [
            {"title": "Missing", "missing": True, "ns": 0},
            page("Other", 2),
            {"title": "Broken", "invalid": True},
            page("New", 1),
        ],
        "normalized": [{"from": "a_gem", "to": "A gem"}],
        "redirects": [
            {"from": "A gem", "to": "Old"},
            {"from": "Old", "to": "New"},
            {"from": "Alias", "to": "Missing"},
            {"from": "Loop", "to": "Loop"},
        ],
    }
    request = Mock(return_value={"curtimestamp": "now", "query": query})
    monkeypatch.setattr(api, "_request", request)
    result = api.snapshots(["Other", "a_gem", "Old", "Alias", "Broken", "Loop", "Missing", "Old"])
    assert result["a_gem"] == result["Old"] == Snapshot("New", 1, 11, "Text New", "now")
    assert result["Other"] == Snapshot("Other", 2, 12, "Text Other", "now")
    assert result["Missing"] == Snapshot("Missing", 0, 0, "", "now")
    assert result["Broken"] is result["Loop"] is result["Alias"] is None
    assert request.call_args_list == [
        call(
            "GET",
            action="query",
            titles="Other|a_gem|Old|Alias|Broken|Loop|Missing",
            redirects=1,
            prop="revisions",
            rvprop="ids|content|contentmodel|timestamp",
            rvslots="main",
            curtimestamp=1,
        )
    ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_api_respects_anonymous_query_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    api = WikiAPI()

    def query(method: str, **params: str | int) -> dict[str, object]:
        assert method == "GET"
        raw_titles = params["titles"]
        if not isinstance(raw_titles, str):
            raise TypeError("Expected titles")
        titles = raw_titles.split("|")
        return {
            "curtimestamp": "now",
            "query": {"pages": [page(t, int(t)) for t in reversed(titles)]},
        }

    request = Mock(side_effect=query)
    monkeypatch.setattr(api, "_request", request)
    names = [str(i) for i in range(1, 103)]
    result = api.snapshots(iter(names))
    assert result == {t: Snapshot(t, int(t), int(t) + 10, "Text " + t, "now") for t in names}
    assert [cast("str", c.kwargs["titles"]).split("|") for c in request.call_args_list] == [
        names[:50],
        names[50:100],
        names[100:],
    ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_snapshot_batches_bound_percent_encoded_url_size(monkeypatch: pytest.MonkeyPatch) -> None:
    api = WikiAPI()
    names = ["冰" * 60 + str(i) for i in range(25)]

    def query(_method: str, **params: str | int) -> dict[str, object]:
        raw_titles = params["titles"]
        if not isinstance(raw_titles, str):
            raise TypeError("Expected titles")
        return {
            "curtimestamp": "now",
            "query": {"pages": [page(t, names.index(t) + 1) for t in raw_titles.split("|")]},
        }

    request = Mock(side_effect=query)
    monkeypatch.setattr(api, "_request", request)
    assert list(api.snapshots(names)) == names
    encoded = [quote_plus(cast("str", c.kwargs["titles"])) for c in request.call_args_list]
    assert 1 < len(encoded) < len(names)
    assert max(map(len, encoded)) <= SIX_THOUSAND


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_snapshot_does_not_infer_missing_from_an_incomplete_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = WikiAPI()
    request = Mock(return_value={"curtimestamp": "now", "query": {"pages": [page("Present", 2)]}})
    monkeypatch.setattr(api, "_request", request)
    with pytest.raises(ValueError, match="Incomplete wiki response for 'Not returned'"):
        expect_result(api.snapshots(["Present", "Not returned"]))


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_wanted_reports_follow_querypage_continuation(monkeypatch: pytest.MonkeyPatch) -> None:
    api = WikiAPI()
    rows = [{"title": "Equipped", "value": "370"}, {"title": "Item Armour", "value": "264"}]
    request = Mock(
        side_effect=[
            {"query": {"querypage": {"results": rows[:1]}}, "continue": {"qpoffset": 1}},
            {"query": {"querypage": {"results": rows[1:]}}},
        ]
    )
    monkeypatch.setattr(api, "_request", request)
    assert list(api.listings("querypage", qppage="Wantedpages")) == rows
    assert request.call_args.kwargs["qpoffset"] == 1


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_list_continuation_includes_empty_responses(monkeypatch: pytest.MonkeyPatch) -> None:
    api = WikiAPI()
    token = {"continue": "-||", "eicontinue": "top"}
    request = Mock(
        side_effect=[
            {"query": {"embeddedin": []}, "continue": token},
            {"query": {"embeddedin": [{"title": "One"}]}},
        ]
    )
    monkeypatch.setattr(api, "_request", request)
    assert list(api.listings("embeddedin", eititle="Template:Item")) == [{"title": "One"}]
    assert request.call_args == call(
        "GET", action="query", list="embeddedin", eititle="Template:Item", **token
    )


@pytest.mark.parametrize(
    "response",
    [
        {"warnings": {}, "query": {"embeddedin": []}},
        {"query": {}},
        {"query": {"embeddedin": "bad"}},
        {"query": {"querypage": []}},
        {"query": {"embeddedin": []}, "continue": "bad"},
        {"query": {"embeddedin": []}, "continue": {"other": "x"}},
        {"query": {"embeddedin": []}, "continue": {"eicontinue": True}},
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_listing_rejects_warnings_and_malformed_responses(
    monkeypatch: pytest.MonkeyPatch, response: dict[str, object]
) -> None:
    api = WikiAPI()
    monkeypatch.setattr(api, "_request", Mock(return_value=response))
    with pytest.raises(ValueError, match=r"wiki (?:listing response|continuation)"):
        expect_result(list(api.listings("embeddedin", eititle="Template:Item")))


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_listing_rejects_a_repeated_continuation_token(monkeypatch: pytest.MonkeyPatch) -> None:
    api = WikiAPI()
    token = {"continue": "-||", "eicontinue": "top"}
    monkeypatch.setattr(
        api,
        "_request",
        Mock(
            side_effect=[
                {"query": {"embeddedin": []}, "continue": token},
                {"query": {"embeddedin": []}, "continue": token},
            ]
        ),
    )
    with pytest.raises(ValueError, match="did not advance"):
        expect_result(list(api.listings("embeddedin", eititle="Template:Item")))


def response(
    body: object = None, *, status: int = 200, headers: Mapping[str, str] | None = None
) -> requests.Response:
    reply = requests.Response()
    reply.status_code = status
    reply.headers.update(headers or {})
    reply.raw = BytesIO(json.dumps(body).encode("utf-8"))
    return reply


@pytest.mark.parametrize(
    ("base", "bot", "target"),
    [
        pytest.param(
            Snapshot("New", 0, 0, "", "start"),
            True,
            {"title": "New", "createonly": 1, "contentmodel": "wikitext", "bot": 1},
            id="new-article-create-only",
        ),
        pytest.param(
            Snapshot("New module", 0, 0, "", "start", 828, "Scribunto"),
            True,
            {"title": "New module", "createonly": 1, "contentmodel": "Scribunto", "bot": 1},
            id="new-module-create-only",
        ),
        pytest.param(
            Snapshot("Moved title", 15, 41, "old", "start", modified="old timestamp"),
            False,
            {"pageid": 15, "baserevid": 41, "nocreate": 1},
            id="existing-page-revision-pinned",
        ),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_save_only_targets_the_reviewed_page_identity(
    monkeypatch: pytest.MonkeyPatch, base: Snapshot, *, bot: bool, target: dict[str, object]
) -> None:
    api = WikiAPI()
    api.account, api.csrf = "Bot", "fake-token"
    request = Mock(return_value=response({"edit": {"result": "Success", "newrevid": 42}}))
    monkeypatch.setattr(api.session, "request", request)

    assert api.save(base, "Text", "1.0.0.1", bot=bot) == ANSWER

    request.assert_called_once_with(
        "POST",
        API_URL,
        params=None,
        files=None,
        data={
            "format": "json",
            "formatversion": "2",
            "maxlag": 5,
            "action": "edit",
            "text": "Text",
            "summary": f"PyPoE {__version__} ExporterBot (PoE 2 build 1.0.0.1): update reviewed item data",
            "starttimestamp": "start",
            "token": "fake-token",
            "assertuser": "Bot",
            "assert": "user",
            **target,
        },
        timeout=(10, 60),
        allow_redirects=False,
    )


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_login_uses_canonical_account_and_authenticated_csrf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = WikiAPI()
    request = Mock(
        side_effect=[
            {"query": {"tokens": {"logintoken": "login-token"}}},
            {"login": {"result": "Success"}},
            {"query": {"tokens": {"csrftoken": "edit-token"}, "userinfo": {"name": "Wiki Bot"}}},
        ]
    )
    monkeypatch.setattr(api, "_request", request)

    api.login("Wiki Bot@Exporter", "fake-password")

    assert (api.account, api.csrf) == ("Wiki Bot", "edit-token")
    assert request.call_args_list == [
        call("GET", action="query", meta="tokens", type="login"),
        call(
            "POST",
            action="login",
            lgname="Wiki Bot@Exporter",
            lgpassword="fake-password",
            lgtoken="login-token",
        ),
        call(
            "GET",
            action="query",
            meta="tokens|userinfo",
            uiprop="rights|ratelimits",
            **{"assert": "user"},
        ),
    ]


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_only_explicit_write_refusal_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    api = WikiAPI()
    wait = Mock()
    monkeypatch.setattr(time, "sleep", wait)
    request = Mock(
        side_effect=[
            response({"error": {"code": "maxlag", "info": "Busy"}}, headers={"Retry-After": "9"}),
            response({"edit": {"result": "Success"}}),
        ]
    )
    monkeypatch.setattr(api.session, "request", request)

    assert api.request("POST", action="edit", text="reviewed text") == {
        "edit": {"result": "Success"}
    }
    assert len(request.call_args_list) == TWO
    assert request.call_args_list[0] == request.call_args_list[1]
    wait.assert_called_once_with(9)


@pytest.mark.parametrize(
    ("outcome", "error"),
    [
        pytest.param(requests.Timeout, "No edit", id="lost-response"),
        pytest.param(503, "HTTP 503", id="server-error"),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_uncertain_edit_is_never_replayed(
    monkeypatch: pytest.MonkeyPatch, outcome: str, error: str
) -> None:
    api = WikiAPI()
    wait = Mock()
    monkeypatch.setattr(time, "sleep", wait)
    request = Mock(side_effect=[response(status=outcome) if isinstance(outcome, int) else outcome])
    monkeypatch.setattr(api.session, "request", request)

    with pytest.raises(ValueError, match=error):
        expect_result(api.request("POST", action="edit"))
    request.assert_called_once()
    wait.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_read_backoff_can_retry_a_server_error(monkeypatch: pytest.MonkeyPatch) -> None:
    api = WikiAPI()
    wait = Mock()
    monkeypatch.setattr(time, "sleep", wait)
    request = Mock(side_effect=[response(status=503), response({"query": {"pages": []}})])
    monkeypatch.setattr(api.session, "request", request)

    assert api.request("POST", action="query") == {"query": {"pages": []}}
    assert request.call_count == TWO
    wait.assert_called_once_with(5)


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_conflict_is_a_single_explicit_refusal(monkeypatch: pytest.MonkeyPatch) -> None:
    api = WikiAPI()
    request = Mock(
        return_value=response({"error": {"code": "editconflict", "info": "Page changed"}})
    )
    monkeypatch.setattr(api.session, "request", request)
    with pytest.raises(WikiRefusalError, match="Page changed") as info:
        expect_result(api.request("POST", action="edit"))
    assert info.value.code == "editconflict"
    request.assert_called_once()


@pytest.mark.parametrize(("rights", "limit"), [([], 50), (["apihighlimits"], 500)])
@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_read_login_checks_actual_rights_without_an_edit_token(
    monkeypatch: pytest.MonkeyPatch, rights: list[str], limit: int
) -> None:
    api = WikiAPI()
    request = Mock(
        side_effect=[
            {"query": {"tokens": {"logintoken": "t"}}},
            {"login": {"result": "Success"}},
            {"query": {"userinfo": {"name": "Name", "rights": rights}}},
        ]
    )
    monkeypatch.setattr(api, "_request", request)
    expect_result(api.login_reader("Name@Preview", "password"))
    assert api.title_limit == limit
    assert api.list_limit == 10 * limit
    assert not api.account
    assert not api.csrf
    assert request.call_args.kwargs["uiprop"] == "rights"


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_large_content_response_follows_revision_continuation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = WikiAPI()
    request = Mock(
        side_effect=[
            {
                "query": {"pages": [page("A", 1), {"title": "B"}]},
                "curtimestamp": "now",
                "continue": {"rvcontinue": "next"},
            },
            {"query": {"pages": [{"title": "A"}, page("B", 2)]}, "curtimestamp": "later"},
        ]
    )
    monkeypatch.setattr(api, "_request", request)
    pages = api.snapshots(["A", "B"])
    assert request.call_args.kwargs["rvcontinue"] == "next"
    assert pages["A"]
    assert pages["A"].text == "Text A"
    assert pages["B"]
    assert pages["B"].text == "Text B"


@pytest.mark.parametrize("account", ["Wiki Bot", "Different bot"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_reviewed_read_and_edit_share_one_verified_account(
    monkeypatch: pytest.MonkeyPatch, account: str
) -> None:
    api = WikiAPI()
    request = Mock(
        side_effect=[
            response({"query": {"tokens": {"logintoken": "t"}}}),
            response({"login": {"result": "Success"}}),
            response({"query": {"userinfo": {"name": "Wiki Bot", "rights": ["apihighlimits"]}}}),
            response({"curtimestamp": "now", "query": {"pages": [page("A", 1)]}}),
            response({"query": {"tokens": {"csrftoken": "edit"}, "userinfo": {"name": account}}}),
        ]
    )
    monkeypatch.setattr(api.session, "request", request)

    def no_sleep(_seconds: float) -> None:
        pass

    monkeypatch.setattr(time, "sleep", no_sleep)
    expect_result(api.login_reader("Wiki Bot@Exporter", "password"))
    assert not api.csrf
    assert api.title_limit == PAGE_LIMIT
    assert api.snapshots(["A"])["A"]
    if account == "Wiki Bot":
        api.enable_edits()
        assert api.account == account
        assert api.csrf == "edit"
    else:
        with pytest.raises(ValueError, match="authenticated"):
            api.enable_edits()
        assert not api.account
        assert not api.csrf
    assert request.call_count == FIVE
    for sent in request.call_args_list[3:]:
        assert sent.kwargs["params"]["assertuser"] == "Wiki Bot"
        assert sent.kwargs["params"]["assert"] == "user"


@pytest.mark.parametrize(
    "other",
    [
        page("A", 2),
        {"title": "A", "ns": 0, "missing": True},
        {"title": "A", "invalid": True},
        page("A", 1)
        | {
            "revisions": [
                {"revid": 11, "slots": {"main": {"contentmodel": "wikitext", "content": "changed"}}}
            ]
        },
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_continuation_cannot_replace_a_current_revision(
    monkeypatch: pytest.MonkeyPatch, other: object
) -> None:
    api = WikiAPI()
    answers = [
        {
            "curtimestamp": "first",
            "query": {"pages": [page("A", 1)]},
            "continue": {"rvcontinue": "next"},
        },
        {"curtimestamp": "second", "query": {"pages": [other]}},
    ]
    monkeypatch.setattr(api, "_request", Mock(side_effect=answers))
    with pytest.raises(ValueError, match="Contradictory"):
        expect_result(api.snapshots(["A"]))


@pytest.mark.parametrize(
    "extra",
    [
        {"pages": [page("B", 1)]},
        {"pages": [{"title": "A", "pageid": 2}]},
        {"pages": [{"title": "A", "lastrevid": 12}]},
        {"pages": [], "normalized": None},
        {"pages": [], "redirects": 42},
        {"pages": [page("B", 2)], "redirects": [{"from": "A", "to": "B"}]},
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_direct_lookup_rejects_unexpected_or_conflicting_continuation_metadata(
    monkeypatch: pytest.MonkeyPatch, extra: object
) -> None:
    api = WikiAPI()
    answers = [
        {
            "curtimestamp": "first",
            "query": {"pages": [page("A", 1)]},
            "continue": {"rvcontinue": "next"},
        },
        {"curtimestamp": "second", "query": extra},
    ]
    monkeypatch.setattr(api, "_request", Mock(side_effect=answers))
    with pytest.raises(ValueError, match="wiki"):
        expect_result(api.snapshots(["A"]))


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_single_group_preserves_outer_progress_and_multiple_batches_finish(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = WikiAPI()
    api.title_limit = 2
    progress = Mock()
    monkeypatch.setattr(update_api, "report_progress", progress)

    def read(_method: str, **params: str | int) -> dict[str, object]:
        raw_titles = params["titles"]
        assert isinstance(raw_titles, str)
        pages: list[dict[str, object]] = [
            {"title": title, "ns": 0, "missing": True} for title in raw_titles.split("|")
        ]
        return {"curtimestamp": "now", "query": {"pages": pages}}

    monkeypatch.setattr(api, "_request", read)
    expect_result(api.snapshots(["A", "B"]))
    progress.assert_not_called()
    expect_result(api.snapshots(["A", "B", "C"]))
    assert progress.call_args_list == [call("Reading revisions", n, 3, "pages") for n in (0, 2, 3)]


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_image_lookup_only_returns_absent_for_confirmed_missing_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = WikiAPI()
    rows = [
        {"ns": 6, "title": "File:A.png", "missing": True, "imagerepository": ""},
        {
            "ns": 6,
            "title": "File:B.png",
            "missing": True,
            "imagerepository": "shared",
            "imageinfo": [{"sha1": "abc"}],
        },
        {"ns": 6, "title": "File:C.png", "redirect": True},
    ]
    monkeypatch.setattr(
        api, "_request", Mock(return_value={"curtimestamp": "now", "query": {"pages": rows}})
    )
    assert api.file_states(["A.png", "B.png", "C.png"]) == {
        "A.png": None,
        "B.png": "abc",
        "C.png": "",
    }
    with pytest.raises(ValueError, match="Incomplete"):
        expect_result(api.file_states(["A.png", "B.png", "C.png", "D.png"]))


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_single_file_uses_current_image_not_older_uploads(monkeypatch: pytest.MonkeyPatch) -> None:
    api = WikiAPI()
    name = "Desert Rune inventory icon.png"
    image = {"sha1": "abc", "url": "https://www.poe2wiki.net/images/icon.png"}
    response: dict[str, object] = {
        "curtimestamp": "now",
        "query": {"pages": [{"ns": 6, "title": "File:" + name, "imageinfo": [image]}]},
        "continue": {"continue": "||info", "iistart": "2024-12-12T13:55:12Z"},
    }
    request = Mock(return_value=response)
    monkeypatch.setattr(api, "_request", request)
    urls: dict[str, str] = {}
    assert api.file_states([name], urls=urls) == {name: "abc"}
    assert urls == {name: image["url"]}
    request.assert_called_once()
    with pytest.raises(ValueError, match="Incomplete"):
        expect_result(api.file_states([name, "Other.png"]))
    with pytest.raises(ValueError, match="Invalid wiki continuation"):
        expect_result(list(update_api.page_queries(api, prop="revisions")))
    cast("dict[str, object]", response["continue"])["extra"] = "bad"
    with pytest.raises(ValueError, match="Invalid wiki continuation"):
        expect_result(api.file_states([name]))


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_upload_sends_multipart_and_never_ignores_warnings(monkeypatch: pytest.MonkeyPatch) -> None:
    api = WikiAPI()
    api.account, api.csrf = "Editor", "token"
    upload_response = requests.Response()
    upload_response.status_code = 200
    upload_response.headers.update({})
    upload_response.raw = BytesIO(
        json.dumps({"upload": {"result": "Warning", "warnings": {"exists": "A.png"}}}).encode()
    )
    request = Mock(return_value=upload_response)
    monkeypatch.setattr(api.session, "request", request)
    with pytest.raises(ValueError, match="exists"):
        api.upload_png("A.png", b"png", "1.2")
    request.assert_called_once()
    sent = request.call_args.kwargs
    assert sent["files"] == {"file": ("A.png", b"png", "image/png")}
    assert "ignorewarnings" not in sent["data"]
    assert sent["data"]["assertuser"] == "Editor"
    assert "Copyright Grinding Gear Games" in sent["data"]["text"]


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_wiki_wide_image_match_must_return_requested_digest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = WikiAPI()
    rows: list[dict[str, object]] = []
    response: dict[str, object] = {"query": {"allimages": rows}}
    request = Mock(return_value=response)
    monkeypatch.setattr(api, "_request", request)
    digest = "a" * 40
    assert api.image_for_sha1(digest) is None
    assert request.call_args.kwargs["aisha1"] == digest
    rows.append({"title": "File:Shared image.png", "ns": 6, "sha1": digest})
    assert api.image_for_sha1(digest) == "Shared image.png"
    rows[0]["sha1"] = "b" * 40
    with pytest.raises(ValueError, match="checksum"):
        expect_result(api.image_for_sha1(digest))
    response["warnings"] = {"allimages": "Invalid parameter"}
    with pytest.raises(ValueError, match="checksum"):
        expect_result(api.image_for_sha1(digest))


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_image_index_follows_continuation_and_uses_display_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = WikiAPI()
    api.list_limit = 5000
    more = {"aicontinue": "Second_file.png", "continue": "-||"}
    replies: list[dict[str, object]] = [
        {
            "batchcomplete": True,
            "query": {"allimages": [{"ns": 6, "title": "File:" + name, "sha1": digest}]},
        }
        for name, digest in [("First.png", "a" * 40), ("Second file.png", "b" * 40)]
    ]
    replies[0]["continue"] = more
    request = Mock(side_effect=replies)
    monkeypatch.setattr(api, "_request", request)
    assert api.image_index() == {"First.png": "a" * 40, "Second file.png": "b" * 40}
    request.assert_called_with(
        "GET", action="query", list="allimages", curtimestamp=1, aiprop="sha1", ailimit=5000, **more
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"warnings": {"api": "truncated"}},
        {"batchcomplete": False},
        {"continue": {}},
        {"query": {"allimages": [{"ns": 6, "title": "File:Incomplete.png"}]}},
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_image_index_rejects_incomplete_results(
    monkeypatch: pytest.MonkeyPatch, bad: Mapping[str, object]
) -> None:
    api = WikiAPI()
    result: dict[str, object] = {"batchcomplete": True, "query": {"allimages": []}, **bad}
    monkeypatch.setattr(api, "_request", Mock(return_value=result))
    with pytest.raises(ValueError, match="image"):
        expect_result(api.image_index())


@pytest.mark.parametrize(
    ("user", "interval"),
    [
        ({"rights": ["apihighlimits"]}, 1.0),
        ({"rights": ["noratelimit"]}, 0.5),
        ({"ratelimits": {"edit": {"bot": {"hits": 300, "seconds": 60}}}}, 0.5),
        ({"ratelimits": {"edit": {"bot": {"hits": 0, "seconds": 60}}}}, 1.0),
        (
            {
                "ratelimits": {
                    "edit": {"ip": {"hits": 8, "seconds": 60}, "user": {"hits": 2, "seconds": 1}}
                }
            },
            7.5,
        ),
    ],
)
@pytest.mark.shared_native
def test_write_interval_uses_actual_limits_not_high_read_rights(
    native: Native | None, user: dict[str, object], interval: float
) -> None:
    write_interval = cast(
        "Callable[[dict[str, object], str], float]",
        vars(update_api)["_write_interval"],
    )
    assert write_interval(user, "edit") == interval
    if native is not None:
        assert native("wiki.interval", user, "edit") == interval


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_write_pacing_is_shared_across_actions_and_backs_off_on_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = WikiAPI()
    user = {"name": "Account", "ratelimits": {"edit": {"bot": {"hits": 2, "seconds": 1}}}}
    request = Mock(
        side_effect=[
            response({"query": {"userinfo": user, "tokens": {"csrftoken": "private"}}}),
            response({"edit": {"result": "Success"}}),
            response({"error": {"code": "ratelimited"}}, headers={"Retry-After": "12"}),
            response({"upload": {"result": "Success"}}),
            response({"edit": {"result": "Success"}}),
        ]
    )
    now = [10.0]

    def advance(seconds: float) -> None:
        now[0] += seconds

    wait = Mock(side_effect=advance)
    monkeypatch.setattr(api.session, "request", request)

    def monotonic() -> float:
        return now[0]

    monkeypatch.setattr(time, "monotonic", monotonic)
    monkeypatch.setattr(update_api, "_wait", wait)
    api.enable_edits()
    expect_result(api.request("POST", action="edit"))
    advance(0.25)
    expect_result(api.request("POST", action="upload"))
    expect_result(api.request("POST", action="edit"))
    assert wait.call_args_list == [call(0.25), call(12), call(2.0)]
    assert request.call_count == FIVE


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_combined_artwork_lookup_carries_images_across_revision_continuations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = WikiAPI()
    api.list_limit = 5000
    rows: list[dict[str, object]] = [page("A", 1), {"title": "A", "ns": 0, "pageid": 1}]
    responses: list[dict[str, object]] = []
    for row, name in zip(rows, ["First", "Second"], strict=True):
        row["images"] = [{"title": f"File:{name}.png"}]
        responses.append({"query": {"pages": [row]}, "curtimestamp": "now"})
    responses[0]["continue"] = {"imcontinue": "next", "continue": "||revisions"}
    request = Mock(side_effect=responses)
    monkeypatch.setattr(api, "_request", request)
    links: set[tuple[str, str]] = set()
    first = api.snapshots(["A"], images=links)["A"]
    assert first
    assert first.revision == ELEVEN
    assert links == {("A", "First.png"), ("A", "Second.png")}
    assert request.call_args.kwargs["prop"] == "revisions|images"
    assert request.call_args.kwargs["imlimit"] == LIST_LIMIT
    assert request.call_args.kwargs["imcontinue"] == "next"


@pytest.mark.parametrize("long", [True, False])
@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_saved_script_categories_are_checked_in_the_revision_request(
    monkeypatch: pytest.MonkeyPatch, *, long: bool
) -> None:
    api = WikiAPI()
    prefix = "長" * 45 if long else "Item"
    bases = [Snapshot(prefix + str(i), i, 1, "old", "now") for i in range(1, 21)]
    rows = [page(base.title, base.page_id) for base in bases]
    rows[0]["categories"] = [{"ns": 14, "title": update_api.SCRIPT_ERRORS}]
    request = Mock(return_value={"query": {"pages": rows}, "curtimestamp": "now"})
    monkeypatch.setattr(api, "_request", request)
    errors: set[str] = set()
    expect_result(update_api.recheck_pages(api, bases, script_errors=errors))
    assert errors == {bases[0].title}
    request.assert_called_once()
    assert request.call_args.kwargs["prop"] == "revisions|categories"
    assert request.call_args.kwargs["clcategories"] == update_api.SCRIPT_ERRORS
    rows[1]["categories"] = [{"title": "Category:Unrelated"}]
    with pytest.raises(ValueError, match="category response"):
        expect_result(update_api.recheck_pages(api, bases, script_errors=set()))


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_verification_uses_compact_ids_and_checks_titles(monkeypatch: pytest.MonkeyPatch) -> None:
    api = WikiAPI()
    bases = [Snapshot("長" * 45 + str(i), i, 1, "old", "now") for i in range(1, 21)]
    rows = [page(base.title, base.page_id) for base in reversed(bases)]
    request = Mock(return_value={"query": {"pages": rows}, "curtimestamp": "now"})
    monkeypatch.setattr(api, "_request", request)
    pages = update_api.recheck_pages(api, bases)
    first = pages[bases[0].title]
    assert first
    assert first.revision == ELEVEN
    assert request.call_count == 1
    assert request.call_args.kwargs["pageids"] == "|".join(str(i) for i in range(1, 21))
    rows[0]["title"] = "Moved"
    with pytest.raises(ValueError, match="moved"):
        expect_result(update_api.recheck_pages(api, bases))


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_request_stats_count_calls_including_failures_without_payloads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = WikiAPI()
    monkeypatch.setattr(api, "_send", Mock(side_effect=[{}, {}, {}, requests.Timeout]))
    monkeypatch.setattr(time, "perf_counter", iter(range(8)).__next__)
    expect_result(api.request("GET", action="query", meta="tokens"))
    expect_result(api.request("GET", action="query", titles="Private"))
    expect_result(api.request("POST", action="upload", filename="Private"))
    with pytest.raises(requests.Timeout):
        expect_result(api.request("POST", action="edit", text="Private"))
    assert api.request_stats == {
        "auth": 1,
        "reads": 1,
        "edits": 1,
        "uploads": 1,
        "elapsed_ms": 4000,
    }


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_replace_png_acknowledges_only_the_stashed_target_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = WikiAPI()
    api.account, api.csrf = "Editor", "csrf"
    name = "Test icon.png"
    prior = "a" * 40
    staged = {
        "upload": {
            "result": "Warning",
            "warnings": {"exists": "Test_icon.png"},
            "filekey": "key.1.png",
        }
    }
    success = {"upload": {"result": "Success", "warnings": {"exists": name}, "filename": name}}
    send = Mock(side_effect=[staged, success])
    monkeypatch.setattr(api, "_request", send)
    uploaded = hashlib.sha1(b"reviewed", usedforsecurity=False).hexdigest()
    states = Mock(side_effect=[{name: prior}, {name: uploaded}])
    monkeypatch.setattr(api, "file_states", states)
    api.replace_png(name, b"reviewed", "1.0", prior)
    stash, publish = send.call_args_list
    assert stash.args == ("POST", b"reviewed")
    assert stash.kwargs["stash"] == 1
    assert "ignorewarnings" not in stash.kwargs
    assert publish.args == ("POST",)
    assert publish.kwargs["ignorewarnings"] == 1
    assert publish.kwargs["filekey"] == "key.1.png"
    assert publish.kwargs["filename"] == name
    assert "text" not in publish.kwargs
    assert publish.kwargs["assertuser"] == "Editor"
    assert publish.kwargs["assert"] == "user"
    assert states.call_args_list == [call([name]), call([name])]


@pytest.mark.parametrize("final", [None, "b" * 40])
@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_replace_png_rejects_a_final_file_hash_mismatch(
    monkeypatch: pytest.MonkeyPatch, final: str | None
) -> None:
    api = WikiAPI()
    api.account, api.csrf = "Editor", "csrf"
    name = "Test icon.png"
    prior = "a" * 40
    staged = {
        "upload": {
            "result": "Warning",
            "warnings": {"exists": "Test_icon.png"},
            "filekey": "key.1.png",
        }
    }
    success = {"upload": {"result": "Success", "warnings": {"exists": name}, "filename": name}}
    send = Mock(side_effect=[staged, success])
    monkeypatch.setattr(api, "_request", send)
    states = Mock(side_effect=[{name: prior}, {name: final}])
    monkeypatch.setattr(api, "file_states", states)
    with pytest.raises(ValueError, match="final file hash"):
        api.replace_png(name, b"reviewed", "1.0", prior)
    assert send.call_count == TWO
    assert states.call_count == TWO


@pytest.mark.parametrize(
    "reason",
    ["missing", "changed", "different target", "duplicate", "warning", "missing key", "no warning"],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_replace_png_does_not_confirm_changed_or_unexpected_stashes(
    monkeypatch: pytest.MonkeyPatch, reason: str
) -> None:
    api = WikiAPI()
    api.account, api.csrf = "Editor", "csrf"
    name = "Test icon.png"
    stage: dict[str, object] = {
        "result": "Warning",
        "warnings": {"exists": name},
        "filekey": "key.1.png",
    }
    reply: dict[str, object] = {"upload": stage}
    if reason == "different target":
        stage["warnings"] = {"exists": "Other.png"}
    if reason == "duplicate":
        stage["warnings"] = {"exists": name, "duplicate": ["Other.png"]}
    if reason == "missing key":
        del stage["filekey"]
    if reason == "no warning":
        stage.update(result="Success", warnings={})
    if reason == "warning":
        reply["warnings"] = {"unrelated": {}}
    send = Mock(return_value=reply)
    monkeypatch.setattr(api, "_request", send)
    remote = {"missing": None, "changed": "b" * 40}.get(reason, "a" * 40)
    monkeypatch.setattr(api, "file_states", Mock(return_value={name: remote}))
    with pytest.raises(ValueError, match=r"stopped|changed"):
        api.replace_png(name, b"reviewed", "1.0", "a" * 40)
    assert send.call_count == 1
    assert send.call_args.kwargs["stash"] == 1


@pytest.mark.shared_native
@pytest.mark.usefixtures("api_backend")
def test_replacement_is_never_replayed_after_a_rate_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    api = WikiAPI()
    request = Mock(return_value=response({"error": {"code": "ratelimited", "info": "Later"}}))
    monkeypatch.setattr(api.session, "request", request)
    monkeypatch.setattr(update_api, "_wait", Mock())
    with pytest.raises(WikiRefusalError, match="ratelimited"):
        expect_result(api.request("POST", action="upload", filekey="key.1.png", ignorewarnings=1))
    assert request.call_count == 1


@pytest.fixture
def api_backend(native: Native | None, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    from .._requests import install

    if native is None:
        yield
    else:
        yield from install(native, monkeypatch)
