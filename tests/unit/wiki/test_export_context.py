"""Readers, selectors and caches belong to one game and build."""

from dataclasses import replace
from typing import Protocol, cast
lazy from pathlib import Path

import pytest

from pypoe.export.catalog import MODULES, RESOURCES, SCOPES, Scope, comparisons
from pypoe.export.context import (
    DataContext,
    active_data,
    get_language,
    use_data_context,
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
lazy from tests._native import Native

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


@pytest.mark.shared_native
def test_each_operation_owns_its_build_and_language(native: Native | None, tmp_path: Path) -> None:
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
    if native is not None:
        assert native(
            "client.scopes",
            [
                [
                    context.game,
                    str(context.language),
                    context.patch.value if context.patch else None,
                ]
                for context in (one, two, other)
            ],
        ) == [True, True, True, 1, 2, True, True]


@pytest.mark.parametrize("game", [1, 2])
@pytest.mark.shared_native
def test_exporter_rejects_other_game_before_opening_files(native: Native | None, game: int) -> None:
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
    if native is not None:
        assert f"PoE {game}" in native.reject("client.open", game, 3 - game)


@pytest.mark.shared_native
def test_comparison_scope_changes_selection_without_expanding_release(
    native: Native | None,
) -> None:
    args = BuilderOptions(start=_START_ROW)
    assert replace(args, start=0).start == 0
    assert args.start == _START_ROW
    [job] = release_jobs({"implicit"})
    scope = SCOPES["implicit"]
    assert cast("_NamedCallable", job.command.action).__name__ == scope.action
    assert scope.create_only
    assert job.topic == "mods"
    assert all(other.command != job.command for other in release_jobs())
    if native is not None:
        assert native("route.scope", 2, "implicit", None) == ["mods", scope.action, True, False]


@pytest.mark.shared_native
def test_new_scope_uses_the_same_catalogue_for_both_games(
    native: Native | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(SCOPES, "named", Scope("mod", "named modifiers", "by_name"))
    for game in (1, 2):
        assert comparisons(game)["named"] == "mods"
        assert Comparison(game=game, topics=("named",)).targets() == ({"mods"}, "named")
        [job] = release_jobs({"named"}, game=game)
        assert job.command == RESOURCES["mod"].command(game, "by_name")
        assert all(j.command != job.command for j in release_jobs(game=game))
    assert not list(release_jobs({"implicit"}, game=1))
    if native is not None:
        for game in (1, 2):
            assert native("route.scope", game, "named", ["mod", "named modifiers", "by_name"]) == [
                "mods",
                "by_name",
                False,
                False,
            ]
        assert native("route.jobs", 1, ["implicit"]) == []


@pytest.mark.shared_native
def test_poe1_wiki_jobs_select_only_the_requested_builders(native: Native | None) -> None:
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
    if native is not None:
        for topics in (
            set(comparisons(1).values()),
            {"gems", "items", "passives"},
            {"modules"},
            {"implicit", "ascendancies", "data"},
        ):
            assert native("route.jobs", 1, sorted(topics)) == [
                [job.name, job.chunk] for job in release_jobs(topics, game=1)
            ]


@pytest.mark.shared_native("article.item_update")
@pytest.mark.usefixtures("check_native_calls")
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


@pytest.mark.shared_native
def test_two_candidate_titles_share_frozen_content_and_a_stable_variant(
    native: Native | None,
) -> None:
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
    if native is not None:
        assert native("client.variants", 1, base, "Fire", ["Fire (gem)"], ["Fire1", "Fire2"]) == [
            [list(r.titles), list(r.identity), r.text] for r in (first, second)
        ]


@pytest.mark.parametrize(
    "fields", [{}, {"metadata_id": "wrong"}, {"metadata_id": "A", "base_item_id": "A"}]
)
@pytest.mark.shared_native
def test_ambiguous_item_identity_cannot_become_a_draft(
    native: Native | None, fields: dict[str, object]
) -> None:
    pages = ExporterResult()
    Record("item", "A", fields, title="Fire").emit(pages, POE1, BuilderOptions(game=1))
    assert not pages
    assert pages.failures == [("Fire", "ValueError: Item fields do not identify 'A'")]
    if native is not None:
        assert "Item fields do not identify 'A'" in native.reject("item.identity", "A", fields)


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
@pytest.mark.shared_native
def test_malformed_identity_cannot_be_coerced_or_truncated(
    native: Native | None, change: dict[str, object]
) -> None:
    with pytest.raises(ValueError, match=r"identity|skill_id"):
        pytest.fail(str(ItemKey.from_fields({"metadata_id": "Metadata/A", **change})))
    if native is not None:
        message = native.reject("item.key", {"metadata_id": "Metadata/A", **change})
        assert "identity" in message or "skill_id" in message


@pytest.mark.shared_native
def test_exported_variant_requires_a_skill_even_if_an_artwork_lookup_does_not(
    native: Native | None,
) -> None:
    fields = {"metadata_id": "Metadata/A", "gem_effect_id": "Variant"}
    assert ItemKey.from_fields(fields).variant == "Variant"
    with pytest.raises(ValueError, match="skill_id"):
        pytest.fail(str(ItemKey.from_export(fields, "Metadata/A")))
    if native is not None:
        assert native("item.key", fields) == ["Metadata/A", "", "Variant", "metadata_id"]
        assert "skill_id" in native.reject("item.identity", "Metadata/A", fields)


@pytest.mark.shared_native
def test_item_keys_preserve_the_storage_column_and_distinguish_legacy_from_current_ids(
    native: Native | None,
) -> None:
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
    if native is not None:
        for column in ("metadata_id", "base_item_id"):
            assert native("item.key", {column: "Metadata/A", "skill_id": "Shared"}) == [
                "Metadata/A",
                "Shared",
                "",
                column,
            ]
        for skill in ("Other", "Reworked"):
            assert native(
                "item.lookup",
                {"base_item_id": "Metadata/A", "skill_id": skill, "gem_effect_id": "Shared"},
            ) == list(current.lookup)
        assert native("item.lookup", {"metadata_id": "Metadata/A", "skill_id": "Shared"}) == list(
            direct.lookup
        )


@pytest.mark.parametrize("game", [1, 2])
@pytest.mark.shared_native
def test_verify_queries_the_identity_column_used_in_each_infobox(
    native: Native | None, game: int, monkeypatch: pytest.MonkeyPatch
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
    if native is not None:
        from tests._exchange import exchange, service

        calls.clear()
        assert (
            exchange(native, "wiki.verify_articles", [game, pages], service({"request": request}))
            == {}
        )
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
@pytest.mark.shared_native
def test_incomplete_or_invalid_numbers_hold_the_local_item_before_review(
    native: Native | None, bad: dict[str, object], cause: str
) -> None:
    pages = ExporterResult()
    fields: dict[str, object] = {"metadata_id": "Metadata/Fixture", "class_id": "Helmet", **bad}
    record = Record("item", "Metadata/Fixture", fields, title="Helm")
    record.emit(pages, POE1, BuilderOptions(game=1))
    [draft] = pages
    assert cause in draft.hold
    assert not record.issues
    if native is not None:
        assert cause in native.reject("item.numeric", fields)


@pytest.mark.parametrize(
    "bad", ["", "Fixture", "Metadata/Test#", "Metadata/Test#A#B", "Metadata//Item"]
)
@pytest.mark.shared_native
def test_malformed_marked_identity_never_selects_an_entire_item_family(
    native: Native | None, bad: str
) -> None:
    with pytest.raises(ValueError, match="reviewed item identity"):
        pytest.fail(str(ItemKey.target_metadata(bad)))
    if native is not None:
        assert "reviewed item identity" in native.reject("item.target", bad)
