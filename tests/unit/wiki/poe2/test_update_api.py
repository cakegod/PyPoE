from unittest.mock import Mock, call

import pytest
import requests

from PyPoE.wiki.poe2.publishing import update_api
from PyPoE.wiki.poe2.publishing.update_api import Snapshot, WikiAPI, WikiRefusal


def page(title, number):
    slot = {"contentmodel": "wikitext", "content": "Text " + title}
    return {
        "title": title,
        "ns": 0,
        "pageid": number,
        "revisions": [{"revid": number + 10, "slots": {"main": slot}}],
    }


def test_batch_resolves_normalizations_redirects_and_missing_targets(monkeypatch):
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
    assert request.call_args.kwargs["titles"] == "Other|a_gem|Old|Alias|Broken|Loop|Missing"


def test_api_respects_anonymous_query_limit(monkeypatch):
    api = WikiAPI()

    def query(method, **params):
        assert method == "GET"
        titles = params["titles"].split("|")
        return {
            "curtimestamp": "now",
            "query": {"pages": [page(t, int(t)) for t in reversed(titles)]},
        }

    request = Mock(side_effect=query)
    monkeypatch.setattr(api, "_request", request)
    result = api.snapshots(str(i) for i in range(1, 103))
    assert len(result) == 102 and result["52"] == Snapshot("52", 52, 62, "Text 52", "now")
    assert request.call_count == 3


def test_snapshot_reads_bound_url_size_and_require_complete_responses(monkeypatch):
    api = WikiAPI()
    request = Mock(return_value={"curtimestamp": "now", "query": {"pages": []}})
    monkeypatch.setattr(api, "_request", request)
    with pytest.raises(ValueError, match="Incomplete wiki response"):
        api.snapshots("冰" * 60 + str(i) for i in range(25))
    assert 1 < len(request.call_args.kwargs["titles"].split("|")) < 25


def test_wanted_reports_follow_querypage_continuation(monkeypatch):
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


def test_list_continuation_includes_empty_responses(monkeypatch):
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


def test_save_missing_page_cannot_overwrite_a_concurrent_creation(monkeypatch):
    api = WikiAPI()
    api.account, api.csrf = "Bot", "token"
    request = Mock(return_value={"edit": {"result": "Success", "newrevid": 42}})
    monkeypatch.setattr(api, "_request", request)
    base = Snapshot("New", 0, 0, "", "start")
    assert api.save(base, "Text", "1.0.0.1", bot=True) == 42
    args = request.call_args.kwargs
    assert args["createonly"] == args["bot"] == 1
    assert args["title"] == "New" and "pageid" not in args and "nocreate" not in args


def test_network_backoff_never_replays_an_uncertain_edit(monkeypatch):
    api = WikiAPI()
    wait = Mock()
    monkeypatch.setattr(update_api.time, "sleep", wait)
    lag = Mock(status_code=200, headers={"Retry-After": "9"})
    lag.json.return_value = {"error": {"code": "maxlag", "info": "Busy"}}
    success = Mock(status_code=200, headers={})
    success.json.return_value = {"ok": 1}
    request = Mock(
        side_effect=[lag, success, requests.Timeout(), Mock(status_code=503, headers={}), success]
    )
    monkeypatch.setattr(api.session, "request", request)
    assert api._request("POST", action="edit") == {"ok": 1}
    with pytest.raises(ValueError, match="No edit"):
        api._request("POST", action="edit")
    assert api._request("POST", action="query") == {"ok": 1}
    assert wait.call_args_list == [call(9), call(5)]
    assert request.call_count == 5


def test_conflict_is_a_single_explicit_refusal(monkeypatch):
    api = WikiAPI()
    reply = Mock(status_code=200, headers={})
    reply.json.return_value = {"error": {"code": "editconflict", "info": "Page changed"}}
    request = Mock(return_value=reply)
    monkeypatch.setattr(api.session, "request", request)
    with pytest.raises(WikiRefusal, match="Page changed") as info:
        api._request("POST", action="edit")
    assert info.value.code == "editconflict"
    assert request.call_count == 1
