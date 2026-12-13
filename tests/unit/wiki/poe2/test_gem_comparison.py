import pytest

from PyPoE.wiki.poe2.gems.comparison import (
    AUDIT_VERSION,
    Record,
    compare_audits,
    projection_fields,
    validate_baseline,
)


def record(metadata="Metadata/Example", variant="Example", name="Gem") -> Record:
    return {
        "name": name,
        "id": metadata,
        "variant": variant,
        "effect": "SharedEffect",
        "game_class": "Active Skill Gem",
        "fields": {"name": name, "gem_levels[2].cost_amounts": "0"},
        "status": "checked",
        "findings": [],
    }


def baseline(*records):
    return {
        "audit_version": AUDIT_VERSION,
        "language": "English",
        "build": "1.0.0.1",
        "bundle_index_sha256": "a" * 64,
        "records": list(records),
    }


def test_snapshot_matches_by_stat_and_level_without_treating_blank_as_zero():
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


def test_compare_matches_stable_ids_not_display_names_or_shared_effects():
    original = baseline(record(), record(variant="Lost"), record("Metadata/Other"))
    validate_baseline(original, "English")
    renamed = record(name="Renamed")
    renamed["fields"] = {"name": "Renamed"}
    added = record(variant="New")
    result = compare_audits(original, [renamed, added, record("Metadata/Other")])
    assert [r["variant"] for r in result["added"]] == ["New"]
    assert [r["variant"] for r in result["removed"]] == ["Lost"]
    assert [r["fields"] for r in result["changed"]] == [
        {
            "name": {"before": "Gem", "after": "Renamed"},
            "gem_levels[2].cost_amounts": {"before": "0", "after": None},
        }
    ]


def test_failed_export_is_not_evidence_of_removal_and_new_findings_are_changes():
    old = baseline(record(), record("Metadata/Other"))
    failed = record()
    del failed["fields"]
    failed["status"] = "error"
    flagged = record("Metadata/Other")
    flagged["findings"] = [{"severity": "review", "check": "no_description"}]
    result = compare_audits(old, [flagged, failed])
    assert result["unavailable"] == ["Metadata/Example"]
    assert result["removed"] == []
    assert [r["id"] for r in result["changed"]] == ["Metadata/Other"]


def test_explicit_zero_counts_are_equivalent_to_omitting_unused_statuses():
    report = baseline(record()) | {"counts": {"checked": 1, "review": 0, "internal": 0, "error": 0}}
    validate_baseline(report, "English")


def test_bad_or_incompatible_baselines_fail_closed():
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
        with pytest.raises(ValueError, match=r"(?i)baseline|duplicate"):
            validate_baseline(report, "English")


def test_internal_variants_stay_in_baselines_but_are_not_release_targets():
    from collections import Counter

    from PyPoE.cli.release_inventory import Inventory
    from PyPoE.wiki.poe2.gems.projection import GemBuild

    prior = record()
    internal = record()
    internal["status"] = "internal"
    internal["internal_reason"] = "Playtest skill"
    validate_baseline(baseline(internal), "English")
    result = compare_audits(baseline(prior), [internal])
    assert result["removed"] == []
    assert [r["previous_status"] for r in result["changed"]] == ["checked"]

    inventory = Inventory()
    inventory.add_gems(GemBuild([internal], {}, Counter(internal=1), 0))
    assert not inventory.pages and not inventory.failures
