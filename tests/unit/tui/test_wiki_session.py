"""One TUI account owns the session across otherwise isolated Wiki jobs."""

from unittest.mock import Mock

import pytest

from PyPoE.tui.session import ReaderLogin, Session
from PyPoE.wiki.poe2.publishing.update_api import WikiRefusal


@pytest.fixture
def reader(monkeypatch):
    api = Mock(reader_name="Alice", title_limit=500, list_limit=5000)
    api.login_reader.return_value = frozenset({"edit", "apihighlimits"})
    monkeypatch.setattr("PyPoE.tui.session.WikiAPI", lambda: api)
    return ReaderLogin.connect("Alice@Wiki", "fake-test-password")


def test_session_reused_and_closed_on_switch_and_sign_out(reader):
    app = Session()
    app.reader = reader
    api = reader.api
    for _ in range(3):
        reader.request("GET", {"action": "query"}, publishing=False)
    api.login_reader.assert_called_once()
    api.session.close.assert_not_called()
    app.reader = ReaderLogin("Bob@Wiki", "other", 50)
    api.session.close.assert_called_once()
    with pytest.raises(ValueError, match="ended"):
        reader.request("GET", {"action": "query"}, publishing=False)
    other = app.reader
    app.reader = None
    assert other.closed and not other.password


@pytest.mark.parametrize("outcome", ["ok", "rejected", "changed", "failed", "twice"])
def test_renew_only_rejected_read_once(reader, outcome):
    api = reader.api
    expired = WikiRefusal("assertuserfailed", "expired")
    api._request.side_effect = [expired, expired if outcome == "twice" else {"ok": True}]
    if outcome == "changed":
        api.login_reader.return_value = frozenset()
    elif outcome == "failed":
        api.login_reader.side_effect = ValueError("sensitive")
    elif outcome == "rejected":

        def change_user(*args):
            api.reader_name = "Bob"
            return reader.rights

        api.login_reader.side_effect = change_user
    if outcome == "ok":
        assert reader.request("GET", {}, publishing=False) == {"ok": True}
        assert not reader.closed
    else:
        with pytest.raises(ValueError, match="expired"):
            reader.request("GET", {}, publishing=False)
        assert reader.closed
        api.session.close.assert_called_once()
    assert api.login_reader.call_count == 2
    assert api._request.call_count == (2 if outcome in {"ok", "twice"} else 1)


@pytest.mark.parametrize(
    ("method", "publishing", "code"),
    [
        ("POST", True, "assertuserfailed"),
        ("GET", True, "assertuserfailed"),
        ("GET", False, "permissiondenied"),
    ],
)
def test_no_replay_of_publication_or_unrelated_refusal(reader, method, publishing, code):
    api = reader.api
    api._request.side_effect = WikiRefusal(code, "stopped")
    with pytest.raises(WikiRefusal):
        reader.request(method, {}, publishing=publishing)
    api._request.assert_called_once()
    api.login_reader.assert_called_once()
