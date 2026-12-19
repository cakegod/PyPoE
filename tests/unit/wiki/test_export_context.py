"""Readers, selectors and caches belong to one game and build."""

from dataclasses import replace
from pathlib import Path
from typing import Protocol, cast

import pytest

from pypoe.export.catalog import MODULES, RESOURCES, SCOPES, Scope, comparisons
from pypoe.export.context import (
    DataContext,
    active_data,
    get_language,
    new_data_context,
    use_data_context,
    use_data_context_factory,
)
from pypoe.export.draft import ItemKey
from pypoe.export.jobs import release_jobs
from pypoe.export.options import BuilderOptions
from pypoe.export.render import ExporterResult
from pypoe.game.formats.identity import Language
from pypoe.wiki.api import Snapshot, WikiAPI
from pypoe.wiki.model import POE1, Record
from pypoe.wiki.numeric import item_update
from pypoe.wiki.release import Comparison
from pypoe.wiki.release.verify import verify_articles

_SECOND_SEQUEL = 2
_START_ROW = 100
_POE1_JOB_COUNT = 25
_POE1_MODULE_COUNT = 13
_ALPHA_REVID = 12
_EXPECTED_REQUESTS = 4


class _NamedCallable(Protocol):
    __name__: str


def _interrupted() -> None:
    raise RuntimeError(f"interrupted {get_language()}")


def test_each_operation_owns_its_build_and_language(tmp_path: Path) -> None:
    one = DataContext(str(tmp_path), Language("French"), "3.30.0.9.2", game=1)
    two = DataContext(str(tmp_path), Language("English"), "1.0.0.4.3", game=2)
    other = DataContext(str(tmp_path), Language("English"), "1.0.0.1", game=2)
    assert one.specification is not two.specification
    assert one.rr is not two.rr
    assert two.rr is not other.rr
    assert one.translation_cache().sequel == 1
    assert two.translation_cache().sequel == _SECOND_SEQUEL
    assert two.translation_cache() is not other.translation_cache()
    with use_data_context(one):
        assert active_data() is one
        with pytest.raises(RuntimeError, match="interrupted English"), use_data_context(two):
            _interrupted()
        assert get_language() == "French"
    assert active_data() is None


def test_data_context_factory_is_context_local(tmp_path: Path) -> None:
    replacement = DataContext(str(tmp_path), Language("French"), "3.30.0.9.2", game=1)

    def factory(
        base_path: str, language: Language, patch: object = None, *, game: int = _SECOND_SEQUEL
    ) -> DataContext:
        assert base_path == str(tmp_path)
        assert language == "English"
        assert patch is None
        assert game == _SECOND_SEQUEL
        return replacement

    with use_data_context_factory(factory):
        assert new_data_context(str(tmp_path), Language("English")) is replacement
    created = new_data_context(str(tmp_path), Language("English"))
    assert isinstance(created, DataContext)
    assert created is not replacement
    assert DataContext(str(tmp_path), Language("English")).__class__ is DataContext


@pytest.mark.parametrize("game", [1, 2])
def test_exporter_rejects_other_game_before_opening_files(game: int) -> None:
    command = RESOURCES["area"].command(game, "by_rowid")
    with pytest.raises(ValueError, match=f"PoE {game}"):
        pytest.fail(
            str(
                command.open(
                    ".",
                    BuilderOptions(game=game),
                    DataContext(".", Language("English"), game=3 - game),
                )
            )
        )


def test_comparison_scope_changes_selection_without_expanding_release() -> None:
    args = BuilderOptions(start=_START_ROW)
    assert replace(args, start=0).start == 0
    assert args.start == _START_ROW
    [job] = release_jobs({"implicit"})
    scope = SCOPES["implicit"]
    assert cast("_NamedCallable", job.command.action).__name__ == scope.action
    assert scope.create_only
    assert job.topic == "mods"
    assert all(other.command != job.command for other in release_jobs())


def test_new_scope_uses_the_same_catalogue_for_both_games(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(SCOPES, "named", Scope("mod", "named modifiers", "by_name"))
    for game in (1, 2):
        assert comparisons(game)["named"] == "mods"
        assert Comparison(game=game, topics=("named",)).targets() == ({"mods"}, "named")
        [job] = release_jobs({"named"}, game=game)
        assert job.command == RESOURCES["mod"].command(game, "by_name")
        assert all(j.command != job.command for j in release_jobs(game=game))
    assert not list(release_jobs({"implicit"}, game=1))


def test_poe1_wiki_jobs_select_only_the_requested_builders() -> None:
    jobs = list(release_jobs(game=1))
    assert len(jobs) == _POE1_JOB_COUNT
    assert not any(j.chunk for j in jobs)
    assert {j.name for j in release_jobs(set(comparisons(1).values()), game=1) if j.chunk} == {
        "items",
        "skills",
        "mods",
        "monsters",
    }
    assert [job.name for job in release_jobs({"gems", "items", "passives"}, game=1)] == [
        "items",
        "passives",
        "alt-passives",
    ]
    assert [job.name for job in release_jobs({"modules"}, game=1)] == [
        "lua-" + k for k in MODULES[1]
    ]
    assert len(MODULES[1]) == _POE1_MODULE_COUNT
    assert not list(release_jobs({"implicit", "ascendancies", "data"}, game=1))


def test_independent_defence_bounds_need_evidence_for_both_sides() -> None:
    armour = {"armour_min": "3", "armour_max": "9"}
    assert item_update({}, armour, game=1) is not None
    with pytest.raises(ValueError, match="armour range"):
        pytest.fail(str(item_update({}, armour, game=2)))
    partial = {"armour_max": "11"}
    with pytest.raises(ValueError, match="No client evidence"):
        pytest.fail(str(item_update(armour, partial, game=1)))
    assert item_update(armour, partial, frozenset({"armour_min"}), game=1) == {
        "armour_min": 0,
        "armour_max": 11,
    }
    with pytest.raises(ValueError, match="conflicting"):
        pytest.fail(str(item_update({}, armour, frozenset({"armour_min"}), game=1)))


def test_two_candidate_titles_share_frozen_content_and_a_stable_variant() -> None:
    base = "Metadata/Items/Fire"
    original: dict[str, object] = {"base_item_id": base, "skill_id": "Fire1", "name": "Fire"}
    pages = ExporterResult()
    for skill in ("Fire1", "Fire2"):
        original["skill_id"] = skill
        Record(
            "gem",
            base,
            original,
            title="Fire",
            alternatives=("Fire (gem)",),
            file_label=skill,
        ).emit(pages, POE1, BuilderOptions(game=1))
    first, second = pages
    assert first.titles == second.titles == ("Fire", "Fire (gem)")
    assert first.identity == ("gems", "Metadata/Items/Fire#Fire1")
    assert first.identity != second.identity
    assert first.fields
    assert first.fields["skill_id"] == "Fire1"
    assert "Fire2" not in first.text
    assert "Fire1" in first.text


@pytest.mark.parametrize(
    "fields", [{}, {"metadata_id": "wrong"}, {"metadata_id": "A", "base_item_id": "A"}]
)
def test_ambiguous_item_identity_cannot_become_a_draft(fields: dict[str, object]) -> None:
    pages = ExporterResult()
    Record("item", "A", fields, title="Fire").emit(pages, POE1, BuilderOptions(game=1))
    assert not pages
    assert pages.failures == [("Fire", "ValueError: Item fields do not identify 'A'")]


@pytest.mark.parametrize(
    "change",
    [
        {"metadata_id": None},
        {"metadata_id": "Metadata/"},
        {"metadata_id": "Metadata//A"},
        {"metadata_id": "Metadata/A#B"},
        {"base_item_id": "Metadata/A"},
        {"skill_id": 1},
        {"skill_id": ""},
        {"skill_id": "Fire", "gem_effect_id": None},
        {"skill_id": "Fire", "gem_effect_id": "B#A"},
    ],
)
def test_malformed_identity_cannot_be_coerced_or_truncated(change: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=r"identity|skill_id"):
        pytest.fail(str(ItemKey.from_fields({"metadata_id": "Metadata/A", **change})))


def test_exported_variant_requires_a_skill_even_if_an_artwork_lookup_does_not() -> None:
    fields = {"metadata_id": "Metadata/A", "gem_effect_id": "Variant"}
    assert ItemKey.from_fields(fields).variant == "Variant"
    with pytest.raises(ValueError, match="skill_id"):
        pytest.fail(str(ItemKey.from_export(fields, "Metadata/A")))


def test_item_keys_preserve_the_storage_column_and_distinguish_legacy_from_current_ids() -> None:
    direct = ItemKey.from_fields({"metadata_id": "Metadata/A", "skill_id": "Shared"})
    named = ItemKey.from_fields({"base_item_id": "Metadata/A", "skill_id": "Shared"})
    assert direct == named
    assert direct.column == "metadata_id"
    assert named.column == "base_item_id"
    current = ItemKey.from_fields(
        {"base_item_id": "Metadata/A", "skill_id": "Other", "gem_effect_id": "Shared"}
    )
    assert current.lookup != direct.lookup
    assert replace(current, skill="Reworked").lookup == current.lookup


@pytest.mark.parametrize("game", [1, 2])
def test_verify_queries_the_identity_column_used_in_each_infobox(
    game: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = WikiAPI(game)
    calls: list[str] = []
    pages = [
        ("gems", Snapshot("Alpha", 11, 12, "{{Item|metadata_id=Metadata/A|skill_id=X}}", "now")),
        ("gems", Snapshot("Beta", 13, 14, "{{Item|base_item_id=Metadata/B|skill_id=Y}}", "now")),
    ]

    def request(method: str, action: str, **args: object) -> dict[str, object]:
        del method
        calls.append(action)
        if action == "parse":
            oldid = args["oldid"]
            assert isinstance(oldid, int)
            return {
                "parse": {
                    "pageid": oldid - 1,
                    "revid": oldid,
                    "title": "Alpha" if oldid == _ALPHA_REVID else "Beta",
                    "text": "rendered",
                    "categories": [],
                    "parsewarnings": [],
                }
            }
        assert action == "cargoquery"
        fields_arg = args["fields"]
        assert isinstance(fields_arg, str)
        if fields_arg.endswith("items.base_item_id=value"):
            pid, metadata = "13", "Metadata/B"
        else:
            assert fields_arg.endswith("items.metadata_id=value")
            pid, metadata = "11", "Metadata/A"
        where = args["where"]
        assert isinstance(where, str)
        assert where == f"items._pageID IN ({pid})"
        return {"cargoquery": [{"title": {"pid": pid, "value": metadata}}]}

    monkeypatch.setattr(api, "_request", request)
    assert verify_articles(api, pages) == {}
    assert len(calls) == _EXPECTED_REQUESTS


@pytest.mark.parametrize(
    ("bad", "cause"),
    [
        ({"ward_min": 1}, "ward range"),
        ({"stack_size": False}, "stack_size"),
        ({"required_strength": 1.25}, "required_strength"),
        ({"physical_damage_min": 9, "physical_damage_max": 3}, "physical_damage range"),
    ],
)
def test_incomplete_or_invalid_numbers_hold_the_local_item_before_review(
    bad: dict[str, object], cause: str
) -> None:
    pages = ExporterResult()
    fields: dict[str, object] = {"metadata_id": "Metadata/Fixture", "class_id": "Helmet", **bad}
    record = Record("item", "Metadata/Fixture", fields, title="Helm")
    record.emit(pages, POE1, BuilderOptions(game=1))
    [draft] = pages
    assert cause in draft.hold
    assert not record.issues


@pytest.mark.parametrize(
    "bad", ["", "Fixture", "Metadata/Test#", "Metadata/Test#A#B", "Metadata//Item"]
)
def test_malformed_marked_identity_never_selects_an_entire_item_family(bad: str) -> None:
    with pytest.raises(ValueError, match="reviewed item identity"):
        pytest.fail(str(ItemKey.target_metadata(bad)))
