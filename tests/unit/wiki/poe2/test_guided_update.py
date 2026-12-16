import json
from dataclasses import asdict, replace
from unittest.mock import Mock, call

import pytest

from PyPoE.cli.commands import wiki_update
from PyPoE.cli.frontend import main_cli
from PyPoE.export.draft import Draft
from PyPoE.export.jobs import BuilderCommand
from PyPoE.export.render import ExporterResult
from PyPoE.game.source.builds import PatchVersion
from PyPoE.wiki.poe2.article import article_fields
from PyPoE.wiki.poe2.publishing.update_api import Snapshot, WikiAPI
from PyPoE.wiki.poe2.publishing.update_plan import Edit, Plan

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
ITEM_ARTICLE = """{{Item
|class_id = Bow
|metadata_id = Metadata/Items/Bows/Example
|physical_damage_min = 10
|physical_damage_max = 25
|attack_speed = 1.30 <!-- editor verified it in game -->
|release_version = 0.1.0
|custom_editor_field = keep
}}

Do not change this article prose.
"""
ITEM = Snapshot("Example Bow", 11, 124, ITEM_ARTICLE, "2026-12-11T12:00:00Z")
ITEM_CANDIDATE = article_fields(ITEM_ARTICLE) | {
    "physical_damage_min": 11,
    "physical_damage_max": 25,
    "attack_speed": "1.40",
    "release_version": "2.0.0",
    "custom_editor_field": "replace",
}
APPROVED_TEXT = ITEM_ARTICLE.replace("physical_damage_min = 10", "physical_damage_min = 11")


def prepare_item_edit(base=ITEM):
    edit = wiki_update._prepare_edit(base, ITEM_CANDIDATE, ("physical_damage_min",))
    assert edit is not None
    return edit


def test_plan_round_trip_never_replaces_an_existing_plan(tmp_path):
    plan = Plan(PATCH, (prepare_item_edit(),))
    path = tmp_path / "plan.json"
    plan.write(path)
    original = path.read_bytes()
    assert Plan.read(path) == plan
    with pytest.raises(ValueError, match="already exists"):
        Plan(PATCH, ()).write(path)
    assert path.read_bytes() == original


@pytest.mark.parametrize(
    ("changed", "error"),
    [
        pytest.param({"title": "Moved Bow"}, "moved or", id="same-id-moved-title"),
        pytest.param(
            {"page_id": 88, "text": APPROVED_TEXT}, "identity changed", id="replacement-page"
        ),
        pytest.param(
            {"revision": 125}, "changed since preview", id="reverted-content-new-revision"
        ),
        pytest.param(
            {"text": ITEM_ARTICLE + "Another editor"}, "changed since preview", id="body-mismatch"
        ),
    ],
)
def test_plan_rejects_moved_replaced_or_changed_pages(changed, error):
    with pytest.raises(ValueError, match=error):
        prepare_item_edit().check(replace(ITEM, **changed))


def test_changed_damage_bounds_are_reviewed_together_and_round_trip():
    low, high = "physical_damage_min", "physical_damage_max"
    generated = ITEM_CANDIDATE | {low: 46, high: 62}
    for key in (low, high):
        with pytest.raises(ValueError, match="reviewed together"):
            wiki_update._prepare_edit(ITEM, generated, [key])

    edit = wiki_update._prepare_edit(ITEM, generated, ())
    assert edit and edit.fields == {low: "46", high: "62"}
    assert edit == wiki_update._prepare_edit(ITEM, generated, [low, high])
    assert edit.check(ITEM) == ITEM.text.replace("min = 10", "min = 46").replace(
        "max = 25", "max = 62"
    )


@pytest.mark.parametrize("stem", ["armour", "evasion", "energy_shield"])
def test_guided_defence_requires_equal_old_and_new_bounds(stem):
    low, high = stem + "_min", stem + "_max"
    text = ITEM.text.replace("physical_damage", stem).replace("max = 25", "max = 10")
    base = replace(ITEM, text=text)
    generated = article_fields(text) | {low: 21, high: 21}
    edit = wiki_update._prepare_edit(base, generated, ())
    assert edit and edit.fields == {low: "21", high: "21"}
    assert edit.check(base) == text.replace(" = 10", " = 21")
    for key in (low, high):
        with pytest.raises(ValueError, match="reviewed together"):
            wiki_update._prepare_edit(base, generated, [key])
    with pytest.raises(ValueError, match=f"{stem} range"):
        wiki_update._prepare_edit(base, generated | {high: 22}, ())
    authored = replace(base, text=text.replace("max = 10", "max = 15"))
    with pytest.raises(ValueError, match=f"{stem} range"):
        wiki_update._prepare_edit(authored, generated, ())


@pytest.mark.parametrize(
    ("minimum", "maximum", "reason"),
    [
        ("46", "25", "physical_damage range"),
        ("10", "9", "physical_damage range"),
        ("11", None, "reviewed together"),
        ("+11", "25", "nonstandard"),
        ("-1", "25", "negative"),
    ],
)
def test_guided_damage_rejects_bad_client_pair(minimum, maximum, reason):
    candidate = ITEM_CANDIDATE | {"physical_damage_min": minimum, "physical_damage_max": maximum}
    with pytest.raises(ValueError, match=reason):
        wiki_update._prepare_edit(ITEM, candidate, ())


def test_review_does_not_replace_editor_expression_or_ignore_missing_partner():
    low = "physical_damage_min"
    for text, reason in [
        (ITEM.text.replace("min = 10", "min = {{calc|5+5}}"), "nonstandard"),
        (ITEM.text.replace("|physical_damage_max = 25\n", ""), "Incomplete"),
    ]:
        page = replace(ITEM, text=text)
        with pytest.raises(ValueError, match=reason):
            wiki_update._prepare_edit(page, ITEM_CANDIDATE, [low, "physical_damage_max"])


def test_apply_rechecks_combined_range_before_login_even_with_matching_hashes(
    api, tmp_path, capsys
):
    plan = tmp_path / "edited.json"
    changed = ITEM.text.replace("min = 10", "min = 46")
    edit = Edit.from_review(ITEM, changed, {"physical_damage_min": "46"})
    Plan(PATCH, (edit,)).write(plan)
    api.snapshot.return_value = ITEM
    assert publish(plan) == 1
    assert "physical_damage range" in capsys.readouterr().err
    assert api.mock_calls == [call.snapshot(ITEM.title)]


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


@pytest.fixture
def api(monkeypatch):
    wiki = Mock(spec_set=WikiAPI)
    monkeypatch.setattr(wiki_update, "WikiAPI", lambda: wiki)
    return wiki


def set_credentials(monkeypatch):
    monkeypatch.setenv("PYPOE_BOT_USER", "Bot@PyPoE")
    monkeypatch.setenv("PYPOE_BOT_PASSWORD", "fake-password")


def publish(path):
    return main_cli(["wiki", "apply", str(path), "--no-input"])


def test_cli_preview_then_publish_preserves_exactly_the_reviewed_scope(
    api, monkeypatch, tmp_path, capsys
):
    api.snapshot.return_value = ITEM
    monkeypatch.setattr(wiki_update, "_cached_patch", lambda _: tmp_path)
    builder = Mock(spec_set=BuilderCommand)
    monkeypatch.setattr(wiki_update, "BuilderCommand", lambda *_: builder)

    def generated(_source, args):
        assert args.id == ("Metadata/Items/Bows/Example",)
        return [
            Draft("items", ITEM.title, ITEM.text, fields=candidate)
            for candidate in (
                ITEM_CANDIDATE | {"metadata_id": "Metadata/Items/Bows/Foreign"},
                ITEM_CANDIDATE | {"class_id": "Crossbow"},
                ITEM_CANDIDATE | {"skill_id": "OtherSkill"},
                ITEM_CANDIDATE,
            )
        ]

    builder.build.side_effect = generated
    path = tmp_path / "plan.json"
    assert (
        main_cli(
            [
                "wiki",
                "preview",
                "--live",
                ITEM.title,
                "--patch",
                PATCH.value,
                "--field",
                "physical_damage_min",
                "--save-plan",
                str(path),
            ]
        )
        == 0
    )
    assert "+|physical_damage_min = 11" in capsys.readouterr().out
    assert api.mock_calls == [call.snapshot(ITEM.title)]
    [edit] = Plan.read(path).edits
    assert edit.fields == {"physical_damage_min": "11"}
    assert edit.check(ITEM) == APPROVED_TEXT

    api.reset_mock()
    set_credentials(monkeypatch)
    saved = replace(ITEM, revision=125, text=APPROVED_TEXT)
    api.snapshot.side_effect = [ITEM, saved]
    assert publish(path) == 0
    assert api.mock_calls == [
        call.snapshot(ITEM.title),
        call.login("Bot@PyPoE", "fake-password"),
        call.save(ITEM, APPROVED_TEXT, PATCH.value),
        call.snapshot(ITEM.title),
    ]
    assert "Published Example Bow: revision 124 → 125" in capsys.readouterr().out

    api.reset_mock()
    api.snapshot.side_effect = None
    api.snapshot.return_value = saved
    assert publish(path) == 0
    assert api.mock_calls == [call.snapshot(ITEM.title)]
    assert "Already up to date" in capsys.readouterr().out


def test_cli_rejects_stale_second_page_before_any_login_or_write(
    api, monkeypatch, tmp_path, capsys
):
    set_credentials(monkeypatch)
    another = replace(ITEM, title="Another Bow", page_id=99, revision=200)
    plan = tmp_path / "edits.json"
    Plan(PATCH, (prepare_item_edit(), prepare_item_edit(another))).write(plan)
    api.snapshots.return_value = {ITEM.title: ITEM, another.title: replace(another, revision=201)}

    assert publish(plan) == 1

    assert "Another Bow: changed since preview" in capsys.readouterr().err
    assert api.mock_calls == [call.snapshots([ITEM.title, another.title])]


def test_cli_fails_when_wiki_acknowledges_edit_but_readback_is_unchanged(
    api, monkeypatch, tmp_path, capsys
):
    set_credentials(monkeypatch)
    plan = tmp_path / "edits.json"
    Plan(PATCH, (prepare_item_edit(),)).write(plan)
    api.save.return_value = 125
    api.snapshot.return_value = ITEM

    assert publish(plan) == 1

    captured = capsys.readouterr()
    assert "Could not verify Example Bow after saving" in captured.err
    assert "Published Example Bow" not in captured.out
    api.save.assert_called_once_with(ITEM, APPROVED_TEXT, PATCH.value)
    assert api.snapshot.call_args_list == [call(ITEM.title), call(ITEM.title)]


def test_cli_rejects_tampered_fields_even_when_other_fields_are_editable(api, tmp_path, capsys):
    plan = tmp_path / "edits.json"
    Plan(PATCH, (prepare_item_edit(),)).write(plan)
    data = json.loads(plan.read_text(encoding="utf-8"))
    data["edits"][0]["fields"] = {"physical_damage_max": "26"}
    plan.write_text(json.dumps(data), encoding="utf-8")
    api.snapshot.return_value = ITEM

    assert publish(plan) == 1

    assert "no longer reproduces the reviewed text" in capsys.readouterr().err
    assert api.mock_calls == [call.snapshot(ITEM.title)]


def test_gem_plan_cannot_publish_flat_fields(api, tmp_path, capsys):
    plan = tmp_path / "edits.json"
    with pytest.raises(ValueError, match="regenerate"):
        wiki_update._prepare_edit(BASE, CANDIDATE, ())
    updated = ARTICLE.replace("Old text", "New text")
    edit = Edit.from_review(BASE, updated, {"stat_text": "New text"})
    with pytest.raises(ValueError, match="regenerate"):
        edit.check(BASE)
    assert edit.check(replace(BASE, revision=124, text=updated)) is None
    Plan(PATCH, (edit,)).write(plan)
    api.snapshot.return_value = BASE

    assert publish(plan) == 1

    assert "regenerate with 'pypoe gem export'" in capsys.readouterr().err
    assert api.mock_calls == [call.snapshot(BASE.title)]


def test_old_plan_stays_readable_but_needs_a_fresh_preview_before_wiki_access(
    monkeypatch, tmp_path, capsys
):
    factory = Mock(side_effect=AssertionError("Must reject before connecting"))
    monkeypatch.setattr(wiki_update, "WikiAPI", factory)
    current = Plan(PATCH, (prepare_item_edit(),))
    assert current.version == 2
    path = tmp_path / "old.json"
    replace(current, version=1).write(path)
    old = Plan.read(path)
    assert old.edits == current.edits and old.version == 1
    copy = tmp_path / "copy.json"
    old.write(copy)
    assert publish(copy) == 1
    assert "fresh preview" in capsys.readouterr().err
    factory.assert_not_called()


@pytest.mark.parametrize(
    ("marker", "reason"),
    [
        ("{{Historical content}}", "historical"),
        ("{{Template: Historical_content|1.0}}", "historical"),
        ("{{Unreleased}}", "unreleased"),
        ("{{Template:Nobots}}", "bot restrictions"),
        ("{{bots|deny=all}}", "bot restrictions"),
        ("|removal_version = 1.0", "historical"),
        ("|release_version = Unreleased", "unavailable"),
        ("|is_in_game = False", "unavailable"),
        ("|is_in_game = 0", "unavailable"),
        ("|is_in_game = no", "unavailable"),
        ("|rarity_id = unique", "unique"),
        ("|base_item = Bow", "unique"),
        ("|gem_effect_id = Example", "Gem infobox"),
        ("|gem_format = 3", "Gem infobox"),
        ("|class_id = UncutSkillGemStackable", "Gem infobox"),
    ],
)
def test_ineligible_article_stops_preview_and_apply_before_login(
    api, tmp_path, monkeypatch, capsys, marker, reason
):
    if marker.startswith("{{"):
        text = marker + ITEM.text
    elif marker.startswith("|class_id"):
        text = ITEM.text.replace("|class_id = Bow", marker)
    elif marker.startswith("|release_version"):
        text = ITEM.text.replace("|release_version = 0.1.0", marker)
    else:
        text = ITEM.text.replace("}}", marker + "\n}}")
    article = replace(ITEM, text=text)
    api.snapshot.return_value = article
    monkeypatch.setattr(wiki_update, "_cached_patch", Mock(side_effect=AssertionError))
    path = tmp_path / "plan.json"
    assert main_cli(["wiki", "preview", "--live", ITEM.title, "--save-plan", str(path)]) == 1
    assert reason in capsys.readouterr().err
    assert not path.exists()

    # Even a plan with matching revision and before/after hashes must recheck the article.
    proposed = text.replace("physical_damage_min = 10", "physical_damage_min = 11")
    edit = Edit.from_review(article, proposed, {"physical_damage_min": "11"})
    Plan(PATCH, (edit,)).write(path)
    assert publish(path) == 1
    assert reason in capsys.readouterr().err
    assert api.mock_calls == [call.snapshot(ITEM.title)] * 2


@pytest.mark.parametrize("issue", ["hold", "skipped", "failures"])
def test_incomplete_client_draft_stops_guided_plan(api, tmp_path, monkeypatch, capsys, issue):
    api.snapshot.return_value = ITEM
    monkeypatch.setattr(wiki_update, "_cached_patch", lambda _: tmp_path)
    builder = Mock(spec_set=BuilderCommand)
    monkeypatch.setattr(wiki_update, "BuilderCommand", lambda *_: builder)

    def generated(_source, args):
        reason = "Missing client data"
        page = Draft(
            "items",
            ITEM.title,
            ITEM.text,
            fields=ITEM_CANDIDATE,
            hold=reason if issue == "hold" else "",
        )
        result = ExporterResult([page])
        if issue != "hold":
            getattr(result, issue).append((ITEM.title, reason))
        return result

    builder.build.side_effect = generated
    path = tmp_path / "plan.json"
    assert main_cli(["wiki", "preview", "--live", ITEM.title, "--save-plan", str(path)]) == 1
    assert "Missing client data" in capsys.readouterr().err
    assert not path.exists()
    assert api.mock_calls == [call.snapshot(ITEM.title)]


def test_empty_or_malformed_plan_never_contacts_the_wiki(monkeypatch, tmp_path, capsys):
    factory = Mock(side_effect=AssertionError("Should validate the plan before opening the wiki"))
    monkeypatch.setattr(wiki_update, "WikiAPI", factory)
    path = tmp_path / "nested" / "edits.json"
    Plan(PATCH, ()).write(path)
    assert publish(path) == 0
    assert "No changes to publish" in capsys.readouterr().out

    data = json.loads(path.read_text(encoding="utf-8"))
    data["edits"] = [{"title": "Incomplete edit"}]
    path.write_text(json.dumps(data), encoding="utf-8")
    assert publish(path) == 1
    assert "invalid fields in edit 1" in capsys.readouterr().err

    entry = asdict(prepare_item_edit())
    data["edits"] = [entry, entry | {"title": "Alias"}]
    path.write_text(json.dumps(data), encoding="utf-8")
    assert publish(path) == 1
    assert "duplicated edit 2" in capsys.readouterr().err

    path.write_text("{", encoding="utf-8")
    assert publish(path) == 1
    assert "invalid plan JSON" in capsys.readouterr().err
    factory.assert_not_called()


def test_local_publishing_login(monkeypatch, capsys):
    from contextlib import nullcontext

    from PyPoE.support import bot_login
    from PyPoE.support.bot_login import BotLogin

    store = {}
    vault = Mock()
    vault.set_password.side_effect = lambda service, key, value: store.update({service: value})
    vault.get_password.side_effect = lambda service, key: store.get(service)
    vault.delete_password.side_effect = lambda service, key: store.pop(service)
    monkeypatch.setattr(bot_login, "_vault", lambda: nullcontext(vault))
    monkeypatch.delenv("PYPOE_BOT_USER", raising=False)
    monkeypatch.delenv("PYPOE_BOT_PASSWORD", raising=False)
    monkeypatch.setattr("builtins.input", lambda prompt: "Bot@Editor")
    monkeypatch.setattr(wiki_update.getpass, "getpass", lambda prompt: "fake-password")
    login = Mock(side_effect=ValueError("Rejected"))
    monkeypatch.setattr(WikiAPI, "login", login)
    with pytest.raises(ValueError, match="Rejected"):
        wiki_update.manage_login(False)
    assert not store
    login.side_effect = None
    assert main_cli(["wiki", "login"]) == 0
    login.assert_called_with("Bot@Editor", "fake-password")
    assert BotLogin.READER.load() is None
    monkeypatch.setattr("builtins.input", Mock(side_effect=AssertionError))
    assert wiki_update._credentials(True) == ("Bot@Editor", "fake-password")
    with pytest.raises(ValueError, match="PYPOE_BOT_USER"):
        wiki_update._credentials(False)
    monkeypatch.setenv("PYPOE_BOT_USER", "Other@Bot")
    monkeypatch.setenv("PYPOE_BOT_PASSWORD", "other")
    assert wiki_update._credentials(True) == ("Other@Bot", "other")
    assert main_cli(["wiki", "login", "--forget"]) == 0
    assert not store
    assert "fake-password" not in str(capsys.readouterr())


def test_unavailable_keyring_does_not_save(monkeypatch):
    import keyring

    from PyPoE.support.bot_login import BotLogin

    backend = Mock()
    monkeypatch.setattr(keyring, "get_keyring", lambda: backend)
    with pytest.raises(ValueError, match="OS keyring"):
        BotLogin.READER.save("Reader@Preview", "test")
    backend.set_password.assert_not_called()
