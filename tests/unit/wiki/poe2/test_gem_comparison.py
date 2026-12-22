from collections import Counter
from typing import cast
lazy from collections.abc import Mapping

import pytest

from pypoe.wiki.poe2.gems.comparison import (
    AUDIT_VERSION,
    Baseline,
    Record,
    compare_audits,
    projection_fields,
)
lazy from tests._native import Native

from ._checks import expect_result


def record(
    metadata: str = "Metadata/Example", variant: str = "Example", name: str = "Gem"
) -> Record:
    return {
        "name": name,
        "id": metadata,
        "variant": variant,
        "effect": "SharedEffect",
        "game_class": "Active Skill Gem",
        "fields": {
            "name": name,
            "class_id": "Active Skill Gem",
            "metadata_id": metadata,
            "skill_id": "SharedEffect",
            "gem_effect_id": variant,
            "gem_format": "1",
            "gem_levels[2].cost_amounts": "0",
        },
        "status": "checked",
        "findings": [],
    }


def _status(row: Mapping[str, object]) -> str:
    status = row.get("status")
    assert isinstance(status, str)
    return status


def _fields(row: Record) -> dict[str, str]:
    fields = row.get("fields")
    assert fields is not None
    return fields


def _rows(result: dict[str, object], key: str) -> list[dict[str, object]]:
    rows = result[key]
    assert isinstance(rows, list)
    return cast("list[dict[str, object]]", rows)


def baseline(*records: Mapping[str, object]) -> dict[str, object]:
    return {
        "audit_version": AUDIT_VERSION,
        "language": "English",
        "build": "1.0.0.1",
        "bundle_index_sha256": "a" * 64,
        "counts": dict(Counter(_status(row) for row in records)),
        "records": list(records),
    }


@pytest.mark.shared_native("gem.projection_fields")
@pytest.mark.usefixtures("check_native_calls")
def test_snapshot_matches_by_stat_and_level_without_treating_blank_as_zero() -> None:
    fields = projection_fields(
        {
            "gem_levels": "level; cost_amounts\n   1  ; 0, 3\n2; ",
            "gem_static": "field; value\ncost_types; Mana,Life",
            "gem_stats": "level; slot; stat; value\n0; 2; constant; -7",
            "gem_quality_stats": "type; slot; stat; value\n1; 1; bonus; 500",
            "gem_level_text": "level; text\n2; word; {{!}}",
            "skill_section1_text": "   First\n   Second",
        }
    )
    assert fields == {
        "gem_levels[1]": "True",
        "gem_levels[2]": "True",
        "gem_levels[1].cost_amounts": "0, 3",
        "gem_static[cost_types]": "Mana,Life",
        "gem_stats[0].constant": "-7",
        "gem_quality_stats[1].bonus": "500",
        "gem_level_text[2]": "word; |",
        "skill_section1_text": "First\nSecond",
    }


@pytest.mark.shared_native
def test_compare_matches_stable_ids_not_display_names_or_shared_effects(
    native: Native | None,
) -> None:
    original = baseline(record(), record(variant="Lost"), record("Metadata/Other"))
    previous = Baseline.parse(original, "English")
    renamed = record(name="Renamed")
    del _fields(renamed)["gem_levels[2].cost_amounts"]
    added = record(variant="New")
    result = compare_audits(previous, [renamed, added, record("Metadata/Other")])
    assert [r["variant"] for r in _rows(result, "added")] == ["New"]
    assert [r["variant"] for r in _rows(result, "removed")] == ["Lost"]
    assert [r["fields"] for r in _rows(result, "changed")] == [
        {
            "name": {"before": "Gem", "after": "Renamed"},
            "gem_levels[2].cost_amounts": {"before": "0", "after": None},
        }
    ]
    if native is not None:
        assert native("gem.compare", original, [renamed, added, record("Metadata/Other")]) == result


@pytest.mark.shared_native
def test_failed_export_is_not_evidence_of_removal_and_new_findings_are_changes(
    native: Native | None,
) -> None:
    old = baseline(record(), record("Metadata/Other"))
    failed = record()
    del failed["fields"]
    failed["status"] = "error"
    flagged = record("Metadata/Other")
    flagged["findings"] = [{"severity": "review", "check": "no_description"}]
    result = compare_audits(Baseline.parse(old, "English"), [flagged, failed])
    assert result["unavailable"] == ["Metadata/Example"]
    assert result["removed"] == []
    assert [r["id"] for r in _rows(result, "changed")] == ["Metadata/Other"]
    if native is not None:
        assert native("gem.compare", old, [flagged, failed]) == result


@pytest.mark.shared_native
def test_explicit_zero_counts_are_equivalent_to_omitting_unused_statuses(
    native: Native | None,
) -> None:
    report = baseline(record()) | {"counts": {"checked": 1, "review": 0, "internal": 0, "error": 0}}
    expect_result(Baseline.parse(report, "English"))
    if native is not None:
        assert native("gem.baseline", report, "English") == True


@pytest.mark.shared_native
def test_bad_or_incompatible_baselines_fail_closed(native: Native | None) -> None:
    bad = record()
    bad["status"] = "error"
    for report in (
        baseline(),
        baseline(bad),
        baseline(record(), record()),
        baseline(record()) | {"counts": {"review": 1}},
        baseline(record()) | {"counts": {"checked": True}},
        baseline(record()) | {"counts": ["checked"]},
        baseline(record()) | {"language": "French"},
        {"audit_version": 1},
    ):
        if native is not None:
            message = native.reject("gem.baseline", report, "English").lower()
            assert "baseline" in message or "duplicate" in message
        with pytest.raises(ValueError, match=r"(?i)baseline|duplicate"):
            expect_result(Baseline.parse(report, "English"))


@pytest.mark.shared_native
def test_internal_variants_stay_in_baselines_but_are_not_release_targets(
    native: Native | None,
) -> None:
    from pypoe.wiki.inventory import Inventory
    from pypoe.wiki.poe2.gem_projection import GemBuild

    prior = record()
    internal = record()
    internal["status"] = "internal"
    internal["internal_reason"] = "Playtest skill"
    expect_result(Baseline.parse(baseline(internal), "English"))
    result = compare_audits(Baseline.parse(baseline(prior), "English"), [internal])
    assert result["removed"] == []
    assert [r["previous_status"] for r in _rows(result, "changed")] == ["checked"]

    inventory = Inventory()
    inventory.add_gems(GemBuild([internal], {}, Counter(internal=1), 0))
    assert not inventory.pages
    assert not inventory.failures
    if native is not None:
        assert native("gem.baseline", baseline(internal), "English") is True
        assert native("gem.compare", baseline(prior), [internal]) == result
        assert native("gem.targets", [internal]) == []


@pytest.mark.shared_native
def test_parsed_baseline_cannot_be_changed_by_mutating_the_input(native: Native | None) -> None:
    raw = baseline(record())
    saved = Baseline.parse(raw, "English")
    rows = cast("list[Record]", raw["records"])
    _fields(rows[0])["name"] = "Broken"
    assert not compare_audits(saved, [record()])["changed"]
    if native is not None:
        assert native("gem.compare", baseline(record()), [record()]) == compare_audits(
            saved, [record()]
        )


@pytest.mark.parametrize(
    "change",
    [
        {"id": "Metadata/Other"},
        {"effect": "Different"},
        {"variant": None},
        {"name": "Changed"},
        {"game_class": "UncutSkillGemStackable"},
        {"status": "review"},
        {"internal_reason": "Playtest"},
        {"findings": [{"severity": "error", "check": "wrong_identity"}]},
        {"findings": [{"severity": "review", "check": "no_description"}]},
        {"status": "review", "findings": [{"severity": "review"}]},
        {"status": "review", "findings": ["unknown"]},
    ],
)
@pytest.mark.shared_native
def test_baseline_requires_consistent_identity_and_findings(
    native: Native | None, change: dict[str, object]
) -> None:
    with pytest.raises(ValueError, match=r"(?i)baseline"):
        expect_result(Baseline.parse(baseline(record() | change), "English"))
    if native is not None:
        assert (
            "baseline"
            in native.reject("gem.baseline", baseline(record() | change), "English").lower()
        )


@pytest.mark.shared_native
def test_a_filtered_baseline_cannot_hide_omissions_by_deleting_totals(
    native: Native | None,
) -> None:
    raw = baseline(record(), record(variant="Lost"))
    rows = cast("list[Record]", raw["records"])
    removed = rows.pop()
    assert removed["variant"] == "Lost"
    del raw["counts"]
    with pytest.raises(ValueError, match="baseline"):
        expect_result(Baseline.parse(raw, "English"))
    if native is not None:
        assert "baseline" in native.reject("gem.baseline", raw, "English")


@pytest.mark.shared_native
def test_audit_and_artwork_share_the_same_variant_decision(native: Native | None) -> None:
    from pypoe.export.draft import ItemKey

    held = record(variant="Held")
    held.update(status="review", findings=[{"severity": "review", "check": "no_description"}])
    audit = Baseline.parse(baseline(record(), held), "English")
    assert audit.artwork == {
        ItemKey("Metadata/Example", "SharedEffect", "Example"): True,
        ItemKey("Metadata/Example", "SharedEffect", "Held"): False,
    }
    if native is not None:
        assert native("gem.artwork", baseline(record(), held)) == [
            ["Metadata/Example", "SharedEffect", "Example", True],
            ["Metadata/Example", "SharedEffect", "Held", False],
        ]


@pytest.mark.shared_native
def test_targeted_release_is_not_a_full_baseline_even_when_its_counts_match(
    native: Native | None,
) -> None:
    from pypoe.wiki.poe2.gem_projection import GemBuild

    selected = frozenset({"Metadata/Example"})
    build = GemBuild([record()], {}, Counter(checked=1), 0, selected_metadata_ids=selected)
    report = build.report("1.0.0.1", "English", "a" * 64)
    assert report["selected_metadata_ids"] == sorted(selected)
    with pytest.raises(ValueError, match="targeted gem export"):
        expect_result(Baseline.parse(report, "English"))
    if native is not None:
        assert "targeted gem export" in native.reject("gem.baseline", report, "English")


@pytest.mark.shared_native
def test_failed_projection_with_diagnostic_fields_is_not_evidence_of_a_removal(
    native: Native | None,
) -> None:
    old = Baseline.parse(baseline(record(), record(variant="Sibling")), "English")
    failed = record(name="Broken")
    failed["status"] = "error"
    failed["findings"] = [{"severity": "error", "check": "wrong_identity"}]
    changes = compare_audits(old, [failed])
    assert changes["unavailable"] == ["Metadata/Example"]
    assert not changes["changed"]
    assert not changes["removed"]
    if native is not None:
        assert (
            native("gem.compare", baseline(record(), record(variant="Sibling")), [failed])
            == changes
        )
