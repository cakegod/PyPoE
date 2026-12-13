import json
from argparse import Namespace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PyPoE.cli.commands import wiki_update
from PyPoE.game.source.builds import PatchVersion
from PyPoE.wiki.poe2.article import article_fields
from PyPoE.wiki.poe2.publishing.update_api import Snapshot, WikiAPI
from PyPoE.wiki.poe2.publishing.update_plan import Plan

ARTICLE = """{{Item
|class_id = Support Skill Gem
|metadata_id = Metadata/Items/Gems/example
|skill_id = ExamplePlayer
|stat_text = Old text
|release_version = 0.1.0
|custom_editor_field = keep
}}

Do not change this article prose.
"""
BASE = Snapshot("Example Gem", 10, 123, ARTICLE, "2026-12-11T12:00:00Z")
CANDIDATE = article_fields(ARTICLE) | {"stat_text": "New text", "release_version": "2.0.0"}
PATCH = PatchVersion("1.0.0.1")
ITEM_ARTICLE = ARTICLE.replace("Support Skill Gem", "Bow").replace(
    "stat_text = Old text", "physical_damage_min = 10"
)
ITEM = Snapshot("Example Bow", 11, 124, ITEM_ARTICLE, "2026-12-11T12:00:00Z")
ITEM_CANDIDATE = article_fields(ITEM_ARTICLE) | {"physical_damage_min": "11"}


def test_plan_round_trip_preserves_article_and_protects_revision(tmp_path):
    edit = wiki_update._prepare_edit(BASE, CANDIDATE, ())
    assert edit is not None
    plan = Plan(PATCH, (edit,))
    path = tmp_path / "plan.json"
    plan.write(path)
    assert Plan.read(path) == plan
    assert edit.fields == {"stat_text": "New text"}
    assert edit.check(BASE) == ARTICLE.replace("Old text", "New text")
    assert (
        edit.check(
            Snapshot(BASE.title, BASE.page_id, 124, ARTICLE.replace("Old text", "New text"), "")
        )
        is None
    )
    with pytest.raises(ValueError, match="changed since preview"):
        edit.check(Snapshot(BASE.title, BASE.page_id, 125, ARTICLE + "Another editor", ""))
    with pytest.raises(ValueError, match="already exists"):
        plan.write(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["edits"][0]["fields"]["stat_text"] = "Different from reviewed text"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="no longer reproduces"):
        Plan.read(path).edits[0].check(BASE)


def test_static_stat_id_and_value_are_not_split():
    before = article_fields(ARTICLE) | {"static_stat1_id": "old", "static_stat1_value": "10"}
    after = before | {"static_stat1_id": "new", "static_stat1_value": "20"}
    with pytest.raises(ValueError, match="reviewed together"):
        wiki_update._fields(before, after, ["static_stat1_value"])
    assert wiki_update._fields(before, after, ()) == ["static_stat1_id", "static_stat1_value"]


def test_quality_requires_explicit_review_of_the_whole_change():
    text, value = "quality_type1_stat_text", "quality_type1_stat1_value"
    before = article_fields(ARTICLE) | {text: "Old quality text", value: "10"}
    after = before | {text: "New quality text", value: "20"}
    assert wiki_update._fields(before, after, ()) == []
    with pytest.raises(ValueError, match="reviewed together"):
        wiki_update._fields(before, after, [text])
    assert wiki_update._fields(before, after, [text, value]) == [value, text]


def test_noninteractive_preview_never_needs_credentials(monkeypatch, tmp_path, capsys):
    api = Mock()
    api.snapshot.return_value = ITEM
    monkeypatch.setattr(wiki_update, "WikiAPI", lambda: api)
    monkeypatch.setattr(wiki_update, "_cached_patch", lambda _: tmp_path)
    monkeypatch.setattr(
        wiki_update, "BuilderCommand", lambda *_: SimpleNamespace(open=lambda *a, **k: None)
    )
    monkeypatch.setattr(wiki_update, "_projection", lambda *a: ITEM_CANDIDATE)
    args = Namespace(
        no_input=True,
        plan=None,
        pages=[ITEM.title],
        patch=PATCH,
        field=None,
        output=tmp_path / "plan.json",
        config=None,
    )
    assert wiki_update.update(args) == 0
    assert "physical_damage_min = 11" in capsys.readouterr().out
    assert Plan.read(args.output).edits[0].fields == {"physical_damage_min": "11"}
    api.login.assert_not_called()
    api.save.assert_not_called()


def test_apply_checks_before_login_and_verifies_saved_text(monkeypatch):
    edit = wiki_update._prepare_edit(ITEM, ITEM_CANDIDATE, ())
    assert edit is not None
    api = Mock()
    monkeypatch.setenv("PYPOE_BOT_USER", "Bot@PyPoE")
    monkeypatch.setenv("PYPOE_BOT_PASSWORD", "fake-password")
    changed = Snapshot(ITEM.title, ITEM.page_id, 124, ITEM_ARTICLE + "Another editor", "")
    saved = Snapshot(ITEM.title, ITEM.page_id, 125, ITEM_ARTICLE.replace("= 10", "= 11"), "")
    plan = Plan(PATCH, (edit,))
    api.snapshot.return_value = changed
    with pytest.raises(ValueError, match="changed since preview"):
        wiki_update._apply(api, plan, False)
    api.login.assert_not_called()
    api.save.assert_not_called()
    api.snapshot.side_effect = [ITEM, saved]
    wiki_update._apply(api, plan, False)
    api.login.assert_called_once()
    api.save.assert_called_once_with(ITEM, saved.text, PATCH.value)


def test_old_gem_plan_cannot_publish_flat_fields():
    edit = wiki_update._prepare_edit(BASE, CANDIDATE, ())
    assert edit is not None
    api = Mock()
    api.snapshot.return_value = BASE
    with pytest.raises(ValueError, match="regenerate with 'pypoe gem export'"):
        wiki_update._apply(api, Plan(PATCH, (edit,)), False)
    api.login.assert_not_called()
    api.save.assert_not_called()


def test_wiki_edit_pins_page_account_and_revision(monkeypatch):
    api = WikiAPI()
    api.account = "Wiki Bot"
    api.csrf = "fake-token"
    request = Mock(return_value={"edit": {"result": "Success"}})
    monkeypatch.setattr(api, "_request", request)
    api.save(BASE, "reviewed", PATCH.value)
    args = request.call_args.kwargs
    assert args["pageid"] == BASE.page_id
    assert args["baserevid"] == BASE.revision
    assert args["starttimestamp"] == BASE.server_time
    assert args["assertuser"] == "Wiki Bot"
    assert args["assert"] == "user" and args["nocreate"] == 1 and args["maxlag"] > 0
    assert "basetimestamp" not in args


def test_empty_or_malformed_plan_never_contacts_the_wiki(monkeypatch, tmp_path, capsys):
    api = Mock()
    monkeypatch.setattr(wiki_update, "WikiAPI", api)
    path = tmp_path / "nested" / "edits.json"
    Plan(PATCH, ()).write(path)
    args = Namespace(plan=path, no_input=True)
    assert wiki_update.update(args) == 0
    assert "No changes to publish" in capsys.readouterr().out

    data = json.loads(path.read_text())
    data["edits"] = [{"title": "Incomplete edit"}]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="edit 1"):
        wiki_update.update(args)
    path.write_text("{")
    with pytest.raises(ValueError, match="invalid plan JSON"):
        wiki_update.update(args)
    api.assert_not_called()
