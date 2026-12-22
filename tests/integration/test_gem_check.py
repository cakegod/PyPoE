"""Cross-runtime checks for saved audits and comparisons by game identity."""

import json
from typing import TYPE_CHECKING

import pytest

from tests.conftest import write_text

from ._typing import decode_object, object_dict, object_list
from .gem_client import gem_client

if TYPE_CHECKING:
    from pathlib import Path

    from ._typing import ExporterCli

_BUILD = "1.0.0.5.3"
_USAGE_ERROR = 2
_PRISM = "Metadata/Items/Gems/SkillGemPrism"


@pytest.fixture
def client(tmp_path: Path) -> Path:
    return gem_client(tmp_path / _BUILD)


def _baseline(client: Path, target: Path, exporter_cli: ExporterCli) -> Path:
    result = exporter_cli(
        "--offline", "gem", "export", "--all", "--data-dir", client, "--output-dir", target
    )
    assert result.returncode == 0, result.stderr
    return target / "gems.json"


@pytest.mark.ported("replay.goose")
def test_gem_check_summary_matches_the_complete_bulk_audit(
    client: Path, tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    args = ("--offline", "gem", "check", "--data-dir", client)
    result = exporter_cli(*args)
    assert result.returncode == 0, result.stderr
    assert result.stdout == (
        f"PoE 2 {_BUILD} · 4 gems · 2 checked · 1 internal · 1 to review · 0 errors\n"
        "Most common findings (may overlap):\n"
        "     1  Missing playable effect rows\n"
        "Add --format json -o audit.json to save all findings.\n"
    )
    assert result.stderr == f"Checking PoE 2 gems · {_BUILD} · English\n"
    quiet = exporter_cli(*args, "--quiet", "--format", "summary")
    assert quiet.stdout == result.stdout
    assert not quiet.stderr
    baseline = _baseline(client, tmp_path / "drafts", exporter_cli)
    audit = exporter_cli(*args, "--format", "json")
    assert audit.returncode == 0
    assert audit.stdout.encode() == baseline.read_bytes()
    target = tmp_path / "audit.json"
    saved = exporter_cli(*args, "--format", "json", "-o", target)
    assert saved.returncode == 0
    assert not saved.stdout
    assert f"Saved to {target}" in saved.stderr
    assert target.read_bytes() == baseline.read_bytes()
    repeat = exporter_cli(*args, "-o", target)
    assert repeat.returncode == 1
    assert "already exists" in repeat.stderr
    assert target.read_bytes() == baseline.read_bytes()


@pytest.mark.ported("replay.goose")
def test_gem_check_baseline_reports_sparse_field_changes_and_variant_identity(
    client: Path, tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    path = _baseline(client, tmp_path / "before", exporter_cli)
    args = (
        "--offline",
        "gem",
        "check",
        "--data-dir",
        client,
        "--format",
        "json",
        "--baseline",
        path,
    )
    same = exporter_cli(*args, "--fail-on-change")
    assert same.returncode == 0, same.stderr
    assert "0 added, 0 removed, 0 changed" in same.stderr
    report = decode_object(path.read_bytes())
    cold, fire, internal, uncut = [object_dict(row) for row in object_list(report["records"])]
    old = "1.0.0.5.2"
    report["build"] = old
    cold_fields = object_dict(cold["fields"])
    del cold_fields["gem_levels[2].cost_amounts"]
    cold["fields"] = cold_fields | {"gem_stats[2].prism_power": "100", "extra": "old"}
    fire["variant"] = "PrismOld"
    fire["fields"] = object_dict(fire["fields"]) | {"gem_effect_id": "PrismOld"}
    report["records"] = [uncut, fire, internal, cold]
    write_text(path, json.dumps(report))
    changed = exporter_cli(*args, "--fail-on-change")
    assert changed.returncode == 1
    assert f"Since {old}: 1 added, 1 removed, 1 changed." in changed.stderr
    permissive = exporter_cli(*args)
    assert permissive.returncode == 0
    assert permissive.stdout == changed.stdout
    diff = object_dict(decode_object(changed.stdout)["comparison"])
    assert diff["build"] == old
    assert diff["bundle_index_sha256"] == report["bundle_index_sha256"]
    assert diff["unavailable"] == []
    identity = {"id": _PRISM, "name": "Prism", "effect": "Fire"}
    assert diff["added"] == [identity | {"variant": "PrismFire"}]
    assert diff["removed"] == [identity | {"variant": "PrismOld"}]
    assert diff["changed"] == [
        {
            "id": _PRISM,
            "name": "Cold: Prism",
            "effect": "Cold",
            "variant": "PrismCold",
            "fields": {
                "extra": {"before": "old", "after": None},
                "gem_levels[2].cost_amounts": {"before": None, "after": "3"},
                "gem_stats[2].prism_power": {"before": "100", "after": "7"},
            },
            "previous_status": "checked",
            "previous_findings": [],
        }
    ]


@pytest.mark.ported("replay.goose")
def test_gem_check_does_not_report_failed_siblings_as_removed(
    client: Path, tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    path = _baseline(client, tmp_path / "before", exporter_cli)
    broken = gem_client(tmp_path / "other" / _BUILD, fire_name="Compagnon : {0}")
    args = ("--offline", "gem", "check", "--data-dir", broken, "--baseline", path)
    result = exporter_cli(*args, "--format", "json")
    assert result.returncode == 1
    diff = object_dict(decode_object(result.stdout)["comparison"])
    assert diff["removed"] == []
    assert diff["unavailable"] == [_PRISM]
    summary = exporter_cli(*args)
    assert summary.returncode == 1
    assert (
        f"Prism ({_PRISM}): ValueError: Wrong granted effect or name for PrismFire"
        in summary.stdout
    )


@pytest.mark.ported("replay.goose")
def test_gem_check_baseline_must_be_complete_and_consistent(
    client: Path, tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    path = _baseline(client, tmp_path / "before", exporter_cli)
    destination = tmp_path / "result.json"
    args = ("--offline", "gem", "check", "--data-dir", client, "--baseline", path)
    original = path.read_bytes()
    report = decode_object(original)
    rows = [object_dict(row) for row in object_list(report["records"])]
    first, *rest = rows
    fields = object_dict(first["fields"])
    invalid: list[tuple[dict[str, object], str]] = [
        ({"audit_version": 1}, "Incompatible gem audit baseline"),
        ({"language": "French"}, "same language"),
        ({"bundle_index_sha256": "bad"}, "Incomplete gem audit baseline"),
        ({"selected_metadata_ids": [_PRISM]}, "targeted gem export"),
        ({"records": [*rows, first]}, "Duplicate gem audit identity"),
        ({"counts": {"checked": 4}}, "counts do not match"),
        ({"records": [first | {"status": "review"}, *rest]}, "status contradicts findings"),
        ({"records": [first | {"name": "Changed"}, *rest]}, "identity differs"),
        ({"records": [first | {"fields": fields | {"metadata_id": _PRISM}}, *rest]}, "exactly one"),
        ({"records": [first | {"fields": {}}, *rest]}, "complete gem audit without errors"),
    ]
    same = exporter_cli(*args, "-o", path)
    assert same.returncode == 1
    assert "separate from --baseline" in same.stderr
    assert path.read_bytes() == original
    for changes, reason in invalid:
        write_text(path, json.dumps(report | changes))
        rejected = exporter_cli(*args, "-o", destination)
        assert rejected.returncode == 1
        assert reason in rejected.stderr
        assert not rejected.stdout
        assert not destination.exists()


@pytest.mark.ported("replay.goose")
def test_gem_check_compares_findings_and_translation_evidence(
    client: Path, tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    path = _baseline(client, tmp_path / "before", exporter_cli)
    report = decode_object(path.read_bytes())
    cold, fire, internal, uncut = [object_dict(row) for row in object_list(report["records"])]
    cold["untranslated_stats"] = ["private_stat"]
    fire["findings"] = [{"severity": "review", "check": "no_description", "message": "Review me"}]
    internal["internal_reason"] = "Placeholder"
    report["records"] = [cold, fire, internal, uncut]
    write_text(path, json.dumps(report))
    changed = exporter_cli(
        "--offline",
        "gem",
        "check",
        "--data-dir",
        client,
        "--format",
        "json",
        "--baseline",
        path,
        "--fail-on-change",
    )
    assert changed.returncode == 1
    diff = object_dict(decode_object(changed.stdout)["comparison"])
    previous = [object_dict(row) for row in object_list(diff["changed"])]
    assert [row["variant"] for row in previous] == ["PrismCold", "PrismFire", "PrismTest"]
    assert all(row["fields"] == {} for row in previous)
    assert previous[1]["previous_findings"] == fire["findings"]
    assert previous[2]["previous_status"] == "internal"


@pytest.mark.ported("replay.goose")
def test_gem_check_parse_errors_do_not_open_a_client(exporter_cli: ExporterCli) -> None:
    missing = exporter_cli("--offline", "gem", "check", "--fail-on-change")
    assert missing == (
        2,
        "",
        "pypoe gem check: --fail-on-change requires --baseline\nTry: pypoe gem check --help\n",
    )
    assert exporter_cli("--offline", "gem", "check", "--format", "lua").returncode == _USAGE_ERROR
    assert (
        exporter_cli("--offline", "gem", "check", "--language", "French").returncode == _USAGE_ERROR
    )


@pytest.mark.ported("replay.goose")
def test_gem_check_keeps_resolved_slots_and_holds_inconsistent_source_rows(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    root = gem_client(
        tmp_path / _BUILD,
        overrides={
            ("GrantedEffectStatSets", 1): {
                "ImplicitStats": [1, 1],
                "ConstantStats": [0],
                "ConstantStatsValues": [],
            },
            ("GrantedEffectStatSetsPerLevel", 1): {
                "SpellCritChance": 300,
                "AttackCritChance": 500,
                "BaseResolvedValues": [],
            },
            ("GrantedEffectsPerLevel", 2): {"CostAmounts": [3, 4]},
        },
    )
    args = ("--offline", "--quiet", "gem")
    result = exporter_cli(*args, "check", "--data-dir", root, "--format", "json")
    assert result.returncode == 0, result.stderr
    cold = object_dict(object_list(decode_object(result.stdout)["records"])[0])
    assert cold["status"] == "review"
    assert cold["findings"] == [
        {
            "severity": "review",
            "check": "multiple_critical_chances",
            "level": 2,
            "spell": 300,
            "attack": 500,
        },
        {"severity": "review", "check": "unresolved_cost_vector", "levels": [2]},
        {"severity": "review", "check": "repeated_implicit_flags", "stats": ["prism_quality"]},
        {
            "severity": "review",
            "check": "unresolved_stat_vector",
            "field": "ConstantStats",
            "stats": 1,
            "values": 0,
        },
        {
            "severity": "review",
            "check": "unresolved_stat_vector",
            "field": "FloatStats",
            "stats": 1,
            "values": 0,
        },
    ]
    fields = object_dict(cold["fields"])
    assert fields["gem_levels[2].critical_strike_chance"] == "5"
    assert fields["gem_stats[0].prism_quality"] == "1"
    assert fields["gem_stats[1].prism_power"] == "4"
    assert "gem_stats[2].prism_power" not in fields
    assert fields["gem_levels[2].cost_amounts"] == "3,4"
    draft = exporter_cli(*args, "export", "--data-dir", root, "Cold: Prism")
    assert draft.returncode == 0
    assert draft.stderr == (
        "Review Cold: Prism (PrismCold) · Multiple critical chances; Unresolved cost vector: 2; "
        "Repeated implicit flags; Unresolved stat vector; Unresolved stat vector\n"
    )


@pytest.mark.ported("replay.goose")
@pytest.mark.parametrize(
    ("stats", "values", "message"),
    [
        ([1], [], "IDs and values have different lengths: 1, 0"),
        ([1, 1], [100, 100], "missing or duplicate stat ID at slot 1: 'prism_quality'"),
    ],
)
def test_gem_check_malformed_quality_fails_the_base_with_original_slot_numbers(
    tmp_path: Path, exporter_cli: ExporterCli, stats: list[int], values: list[int], message: str
) -> None:
    root = gem_client(
        tmp_path / _BUILD,
        overrides={
            ("GrantedEffectQualityStats", 0): {"Stats": stats, "StatsValuesPermille": values}
        },
    )
    result = exporter_cli("--offline", "gem", "check", "--data-dir", root, "--format", "json")
    assert result.returncode == 1
    failed = object_dict(object_list(decode_object(result.stdout)["records"])[0])
    assert failed["id"] == _PRISM
    assert failed["status"] == "error"
    assert failed["findings"] == [
        {
            "severity": "error",
            "check": "projection_failed",
            "message": f"ValueError: Cold: Stats/StatsValuesPermille {message}",
        }
    ]
