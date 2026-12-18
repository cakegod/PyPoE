"""Readers, selectors and caches belong to one game and build."""

from dataclasses import replace

import pytest

from PyPoE.export.catalog import MODULES, RESOURCES, SCOPES, Scope, comparisons
from PyPoE.export.context import DataContext, active_data, use_data_context
from PyPoE.export.draft import ItemKey
from PyPoE.export.jobs import release_jobs
from PyPoE.export.options import BuilderOptions
from PyPoE.game.formats.identity import Language
from PyPoE.wiki.model import POE1, Record
from PyPoE.wiki.parser_base import get_language


def test_each_operation_owns_its_build_and_language(tmp_path):
    one = DataContext(str(tmp_path), Language("French"), "3.30.0.9.2", game=1)
    two = DataContext(str(tmp_path), Language("English"), "1.0.0.4.3", game=2)
    other = DataContext(str(tmp_path), Language("English"), "1.0.0.1", game=2)
    assert one.specification is not two.specification
    assert one.rr is not two.rr
    assert two.rr is not other.rr
    assert one.translation_cache().sequel == 1
    assert two.translation_cache().sequel == 2
    assert two.translation_cache() is not other.translation_cache()
    with use_data_context(one):
        assert active_data() is one
        with pytest.raises(RuntimeError, match="interrupted English"), use_data_context(two):
            msg = f"interrupted {get_language()}"
            raise RuntimeError(msg)
        assert get_language() == "French"
    assert active_data() is None


@pytest.mark.parametrize("game", [1, 2])
def test_exporter_rejects_other_game_before_opening_files(game):
    command = RESOURCES["area"].command(game, "by_rowid")
    with pytest.raises(ValueError, match=f"PoE {game}"):
        command.open(
            ".", BuilderOptions(game=game), DataContext(".", Language("English"), game=3 - game)
        )


def test_comparison_scope_changes_selection_without_expanding_release():
    args = BuilderOptions(start=100)
    assert replace(args, start=0).start == 0
    assert args.start == 100
    [job] = release_jobs({"implicit"})
    scope = SCOPES["implicit"]
    assert job.command.action.__name__ == scope.action
    assert scope.create_only
    assert job.topic == "mods"
    assert all(other.command != job.command for other in release_jobs())


def test_new_scope_uses_the_same_catalogue_for_both_games(monkeypatch):
    from PyPoE.wiki.release import Comparison

    monkeypatch.setitem(SCOPES, "named", Scope("mod", "named modifiers", "by_name"))
    for game in (1, 2):
        assert comparisons(game)["named"] == "mods"
        assert Comparison(game=game, topics=("named",)).targets() == ({"mods"}, "named")
        [job] = release_jobs({"named"}, game=game)
        assert job.command == RESOURCES["mod"].command(game, "by_name")
        assert all(j.command != job.command for j in release_jobs(game=game))
    assert not list(release_jobs({"implicit"}, game=1))


def test_poe1_wiki_jobs_select_only_the_requested_builders():
    jobs = list(release_jobs(game=1))
    assert len(jobs) == 25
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
    assert len(MODULES[1]) == 13
    assert not list(release_jobs({"implicit", "ascendancies", "data"}, game=1))


def test_independent_defence_bounds_need_evidence_for_both_sides():
    from PyPoE.wiki.numeric import item_update

    armour = {"armour_min": "3", "armour_max": "9"}
    item_update({}, armour, game=1)
    with pytest.raises(ValueError, match="armour range"):
        item_update({}, armour, game=2)
    partial = {"armour_max": "11"}
    with pytest.raises(ValueError, match="No client evidence"):
        item_update(armour, partial, game=1)
    assert item_update(armour, partial, frozenset({"armour_min"}), game=1) == {
        "armour_min": 0,
        "armour_max": 11,
    }
    with pytest.raises(ValueError, match="conflicting"):
        item_update({}, armour, frozenset({"armour_min"}), game=1)


def test_two_candidate_titles_share_frozen_content_and_a_stable_variant():
    from PyPoE.export.render import ExporterResult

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
def test_ambiguous_item_identity_cannot_become_a_draft(fields):
    from PyPoE.export.render import ExporterResult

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
def test_malformed_identity_cannot_be_coerced_or_truncated(change):
    with pytest.raises(ValueError, match=r"identity|skill_id"):
        ItemKey.from_fields({"metadata_id": "Metadata/A", **change})


def test_exported_variant_requires_a_skill_even_if_an_artwork_lookup_does_not():
    fields = {"metadata_id": "Metadata/A", "gem_effect_id": "Variant"}
    assert ItemKey.from_fields(fields).variant == "Variant"
    with pytest.raises(ValueError, match="skill_id"):
        ItemKey.from_export(fields, "Metadata/A")


def test_item_keys_preserve_the_storage_column_and_distinguish_legacy_from_current_ids():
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
def test_verify_queries_the_identity_column_used_in_each_infobox(game):
    from unittest.mock import Mock

    from PyPoE.wiki.api import Snapshot
    from PyPoE.wiki.release.verify import verify_articles

    api = Mock()
    api.site.game = game
    pages = [
        ("gems", Snapshot("Alpha", 11, 12, "{{Item|metadata_id=Metadata/A|skill_id=X}}", "now")),
        ("gems", Snapshot("Beta", 13, 14, "{{Item|base_item_id=Metadata/B|skill_id=Y}}", "now")),
    ]

    def request(method, action, **args):
        if action == "parse":
            return {
                "parse": {
                    "pageid": args["oldid"] - 1,
                    "revid": args["oldid"],
                    "title": "Alpha" if args["oldid"] == 12 else "Beta",
                    "text": "rendered",
                    "categories": [],
                    "parsewarnings": [],
                }
            }
        assert action == "cargoquery"
        if args["fields"].endswith("items.base_item_id=value"):
            pid, metadata = "13", "Metadata/B"
        else:
            assert args["fields"].endswith("items.metadata_id=value")
            pid, metadata = "11", "Metadata/A"
        assert args["where"] == f"items._pageID IN ({pid})"
        return {"cargoquery": [{"title": {"pid": pid, "value": metadata}}]}

    api._request.side_effect = request
    assert verify_articles(api, pages) == {}
    assert api._request.call_count == 4


@pytest.mark.parametrize(
    ("bad", "cause"),
    [
        ({"ward_min": 1}, "ward range"),
        ({"stack_size": False}, "stack_size"),
        ({"required_strength": 1.25}, "required_strength"),
        ({"physical_damage_min": 9, "physical_damage_max": 3}, "physical_damage range"),
    ],
)
def test_incomplete_or_invalid_numbers_hold_the_local_item_before_review(bad, cause):
    from PyPoE.export.render import ExporterResult

    pages = ExporterResult()
    fields = {"metadata_id": "Metadata/Fixture", "class_id": "Helmet", **bad}
    record = Record("item", "Metadata/Fixture", fields, title="Helm")
    record.emit(pages, POE1, BuilderOptions(game=1))
    [draft] = pages
    assert cause in draft.hold
    assert not record.issues


@pytest.mark.parametrize(
    "bad", ["", "Fixture", "Metadata/Test#", "Metadata/Test#A#B", "Metadata//Item"]
)
def test_malformed_marked_identity_never_selects_an_entire_item_family(bad):
    from PyPoE.export.draft import ItemKey

    with pytest.raises(ValueError, match="reviewed item identity"):
        ItemKey.target_metadata(bad)
