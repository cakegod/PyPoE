from collections.abc import Mapping, Sequence
from dataclasses import replace
from unittest.mock import Mock

import pytest

from PyPoE.cli.commands import wiki
from PyPoE.cli.frontend import main_cli
from PyPoE.game.source.builds import PatchVersion
from PyPoE.wiki.api import Snapshot, WikiAPI
from PyPoE.wiki.poe2.article import article_fields
from PyPoE.wiki.poe2.publishing.article_review import review_article, selected_fields
from PyPoE.wiki.sites import POE1, POE2

from ._checks import expect_result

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


def prepare_edit(base: Snapshot, candidate: Mapping[str, object], fields: Sequence[str]) -> str:
    before = article_fields(base.text)
    return review_article(
        base.text,
        candidate,
        before["metadata_id"],
        selected_fields(before, candidate, fields),
        gem_only=False,
    ).proposed


def test_single_field_preserves_notes_prose_and_history() -> None:
    assert prepare_edit(ITEM, ITEM_CANDIDATE, ("physical_damage_min",)) == APPROVED_TEXT


def test_changed_damage_bounds_are_reviewed_together_and_round_trip() -> None:
    low, high = "physical_damage_min", "physical_damage_max"
    generated = ITEM_CANDIDATE | {low: 46, high: 62}
    for key in (low, high):
        with pytest.raises(ValueError, match="reviewed together"):
            expect_result(prepare_edit(ITEM, generated, [key]))

    edit = prepare_edit(ITEM, generated, ())
    assert edit == prepare_edit(ITEM, generated, [low, high])
    assert edit == ITEM.text.replace("min = 10", "min = 46").replace("max = 25", "max = 62")


@pytest.mark.parametrize("stem", ["armour", "evasion", "energy_shield"])
def test_guided_defence_requires_equal_old_and_new_bounds(stem: str) -> None:
    low, high = stem + "_min", stem + "_max"
    text = ITEM.text.replace("physical_damage", stem).replace("max = 25", "max = 10")
    base = replace(ITEM, text=text)
    generated = article_fields(text) | {low: 21, high: 21}
    edit = prepare_edit(base, generated, ())
    assert edit == text.replace(" = 10", " = 21")
    for key in (low, high):
        with pytest.raises(ValueError, match="reviewed together"):
            expect_result(prepare_edit(base, generated, [key]))
    with pytest.raises(ValueError, match=f"{stem} range"):
        expect_result(prepare_edit(base, generated | {high: 22}, ()))
    authored = replace(base, text=text.replace("max = 10", "max = 15"))
    with pytest.raises(ValueError, match=f"{stem} range"):
        expect_result(prepare_edit(authored, generated, ()))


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
def test_guided_damage_rejects_bad_client_pair(minimum: int, maximum: int, reason: str) -> None:
    candidate = ITEM_CANDIDATE | {"physical_damage_min": minimum, "physical_damage_max": maximum}
    with pytest.raises(ValueError, match=reason):
        expect_result(prepare_edit(ITEM, candidate, ()))


def test_review_does_not_replace_editor_expression_or_ignore_missing_partner() -> None:
    low = "physical_damage_min"
    for text, reason in [
        (ITEM.text.replace("min = 10", "min = {{calc|5+5}}"), "nonstandard"),
        (ITEM.text.replace("|physical_damage_max = 25\n", ""), "Incomplete"),
    ]:
        page = replace(ITEM, text=text)
        with pytest.raises(ValueError, match=reason):
            expect_result(prepare_edit(page, ITEM_CANDIDATE, [low, "physical_damage_max"]))


def test_static_stat_id_and_value_are_not_split() -> None:
    before = article_fields(ARTICLE) | {"static_stat1_id": "old", "static_stat1_value": "10"}
    after = before | {"static_stat1_id": "new", "static_stat1_value": "20"}
    with pytest.raises(ValueError, match="reviewed together"):
        expect_result(selected_fields(before, after, ["static_stat1_value"]))
    assert selected_fields(before, after, ()) == ["static_stat1_id", "static_stat1_value"]


def test_quality_requires_explicit_review_of_the_whole_change() -> None:
    text, value = "quality_type1_stat_text", "quality_type1_stat1_value"
    before = article_fields(ARTICLE) | {text: "Old quality text", value: "10"}
    after = before | {text: "New quality text", value: "20"}
    assert selected_fields(before, after, ()) == []
    with pytest.raises(ValueError, match="reviewed together"):
        expect_result(selected_fields(before, after, [text]))
    assert selected_fields(before, after, [text, value]) == [value, text]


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
def test_ineligible_article_is_not_proposed(marker: str, reason: str) -> None:
    if marker.startswith("{{"):
        text = marker + ITEM.text
    elif marker.startswith("|class_id"):
        text = ITEM.text.replace("|class_id = Bow", marker)
    elif marker.startswith("|release_version"):
        text = ITEM.text.replace("|release_version = 0.1.0", marker)
    else:
        text = ITEM.text.replace("}}", marker + "\n}}")
    article = replace(ITEM, text=text)
    with pytest.raises(ValueError, match=reason):
        expect_result(prepare_edit(article, ITEM_CANDIDATE, ("physical_damage_min",)))


def test_local_publishing_login(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from contextlib import nullcontext

    from PyPoE.support import bot_login
    from PyPoE.support.bot_login import BotLogin

    store = {}
    vault = Mock()
    vault.set_password.side_effect = lambda service, _key, value: store.update({service: value})
    vault.get_password.side_effect = lambda service, _key: store.get(service)
    vault.delete_password.side_effect = lambda service, _key: store.pop(service)
    monkeypatch.setattr(bot_login, "_vault", lambda: nullcontext(vault))
    monkeypatch.delenv("PYPOE_BOT_USER", raising=False)
    monkeypatch.delenv("PYPOE_BOT_PASSWORD", raising=False)
    monkeypatch.setattr("builtins.input", lambda _prompt: "Bot@Editor")
    monkeypatch.setattr(wiki.getpass, "getpass", lambda _prompt: "fake-password")
    login = Mock(side_effect=ValueError("Rejected"))
    monkeypatch.setattr(WikiAPI, "login_reader", login)
    assert main_cli(["wiki", "login"]) == 1
    assert not store
    login.side_effect = None
    assert main_cli(["wiki", "login"]) == 0
    login.assert_called_with("Bot@Editor", "fake-password")
    assert BotLogin.READER.load() is None
    monkeypatch.setattr("builtins.input", Mock(side_effect=AssertionError))
    assert wiki._credentials(interactive=True, site=POE2) == ("Bot@Editor", "fake-password")
    with pytest.raises(ValueError, match="PYPOE_BOT_USER"):
        expect_result(wiki._credentials(interactive=False, site=POE2))
    monkeypatch.setenv("PYPOE_BOT_USER", "Other@Bot")
    monkeypatch.setenv("PYPOE_BOT_PASSWORD", "other")
    assert wiki._credentials(interactive=True, site=POE2) == ("Other@Bot", "other")
    assert BotLogin.PUBLISHER.for_game(1).load() is None
    with pytest.raises(ValueError, match="PYPOE1_BOT_USER"):
        expect_result(wiki._credentials(interactive=False, site=POE1))
    assert main_cli(["wiki", "login", "--forget"]) == 0
    assert not store
    assert "fake-password" not in str(capsys.readouterr())
    assert main_cli(["wiki", "login", "--forget", "--offline"]) == 0
    assert "No saved" in capsys.readouterr().out


def test_publish_command_uses_windows_quoting(monkeypatch: pytest.MonkeyPatch) -> None:
    from PyPoE.cli.commands import wiki

    monkeypatch.setattr(wiki.os, "name", "nt")
    assert (
        wiki._command_line(["pypoe", "wiki", "publish", r"C:\My Approval.json", "--sha256", "abc"])
        == 'pypoe wiki publish "C:\\My Approval.json" --sha256 abc'
    )


def test_keyring_context_does_not_misreport_with_body_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import nullcontext

    from PyPoE.support import bot_login
    from PyPoE.support.bot_login import BotLogin

    vault = Mock()
    vault.get_password.return_value = "{}"
    monkeypatch.setattr(bot_login, "_vault", lambda: nullcontext(vault))
    with pytest.raises(ValueError, match="Saved login is invalid") as error:
        expect_result(BotLogin.READER.load())
    assert "OS keyring" not in str(error.value)

    vault.set_password.side_effect = RuntimeError("secret backend detail")
    with pytest.raises(ValueError, match="OS keyring") as error:
        BotLogin.READER.save("Reader@Preview", "test")
    assert "secret backend detail" not in str(error.value)


def test_unavailable_keyring_does_not_save(monkeypatch: pytest.MonkeyPatch) -> None:
    import keyring

    from PyPoE.support.bot_login import BotLogin

    backend = Mock()
    monkeypatch.setattr(keyring, "get_keyring", lambda: backend)
    with pytest.raises(ValueError, match="OS keyring"):
        BotLogin.READER.save("Reader@Preview", "test")
    backend.set_password.assert_not_called()
