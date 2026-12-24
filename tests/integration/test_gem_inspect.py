"""Public raw gem inspection, independent of wiki rendering and publication."""

import hashlib
import json
from typing import TYPE_CHECKING

import pytest

from pypoe import __version__
from tests.conftest import write_bytes

from ._typing import decode_object, object_dict, object_list
from .gem_client import gem_client

if TYPE_CHECKING:
    from pathlib import Path

    from ._typing import ExporterCli

_BUILD = "1.0.0.5.3"
_USAGE_ERROR = 2
_UNKNOWN_EFFECT = 777
_PRISM = "Metadata/Items/Gems/SkillGemPrism"
_INSPECT = ("--offline", "--quiet", "gem", "inspect")


def _canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)


def _source(output: str, root: Path) -> dict[str, object]:
    report = decode_object(output)
    source = object_dict(report["source"])
    assert report == {
        "report_version": 1,
        "patch": _BUILD,
        "language": "English",
        "pypoe_version": __version__,
        "bundle_index_sha256": hashlib.sha256(
            (root / "Bundles2/_.index.bin").read_bytes()
        ).hexdigest(),
        "source": source,
        "source_sha256": hashlib.sha256(_canonical(source).encode()).hexdigest(),
    }
    assert output == _canonical(report) + "\n"
    return source


def _rows(source: dict[str, object], name: str) -> list[dict[str, object]]:
    return [object_dict(row) for row in object_list(object_dict(source["tables"])[name + ".dat64"])]


@pytest.mark.shared_cli
def test_gem_inspect_returns_all_variants_and_only_source_relations(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    root = gem_client(
        tmp_path / _BUILD,
        overrides={
            ("BaseItemTypes", 0): {"Name": "Prîsme 🧊", "Tags": [0]},
            ("GrantedEffectStatSets", 1): {"BaseEffectiveness": 1.52},
        },
    )
    # Inspecting raw rows needs neither renderer-only tables nor descriptions.
    write_bytes(root / "Data/StatDescriptions/prism.csd", b"invalid")
    write_bytes(root / "Data/Balance/Projectiles.datc64", b"invalid")
    args = (*_INSPECT, "--data-dir", root)
    result = exporter_cli(*args, "Cold: Prism")
    assert result.returncode == 0, result.stderr
    assert result.stdout == exporter_cli(*args, "--id", _PRISM).stdout
    source = _source(result.stdout, root)
    assert source["item"] == {"table": "BaseItemTypes.dat64", "row": 0, "Id": _PRISM}
    assert [object_dict(v)["Id"] for v in object_list(source["variants"])] == [
        "PrismCold",
        "PrismFire",
    ]
    (base,) = _rows(source, "BaseItemTypes")
    assert object_dict(base["fields"])["Name"] == "Prîsme 🧊"
    assert object_dict(base["fields"])["Tags"] == [0]
    assert set(object_dict(base["resolved"])) == {"ItemClass"}
    (skills,) = _rows(source, "SkillGems")
    assert object_dict(skills["fields"])["GemEffects"] == [1, 0]
    assert object_dict(skills["resolved"])["GemEffects"] == source["variants"]
    assert [object_dict(v["ref"])["row"] for v in _rows(source, "GemEffects")] == [0, 1]
    # Preserve the exact float32 value when serializing through a double.
    assert '"BaseEffectiveness": 1.5199999809265137' in result.stdout
    levels = _rows(source, "GrantedEffectStatSetsPerLevel")
    assert [object_dict(v["ref"])["row"] for v in levels] == [0, 1, 3, 4]
    assert source["commands"] == []
    assert source["diagnostics"] == [
        {
            "row": {"table": "GrantedEffects.dat64", "row": 0, "Id": "Fire"},
            "effect_only_levels": [],
            "primary_set_only_levels": [2],
        }
    ]


@pytest.mark.shared_cli
def test_gem_inspect_keeps_unresolved_slots_and_reports_shape_in_source_order(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    root = gem_client(
        tmp_path / _BUILD,
        overrides={
            ("GrantedEffectsPerLevel", 2): {"CostAmounts": []},
            ("GrantedEffectStatSetsPerLevel", 1): {
                "FloatStats": [0, 999, 1],
                "BaseResolvedValues": [8, 2],
                "GemLevel": 1,
            },
            ("GrantedEffectQualityStats", 0): {"StatsValuesPermille": []},
            ("GemEffects", 0): {"GrantedEffect": _UNKNOWN_EFFECT},
        },
    )
    result = exporter_cli(*_INSPECT, "--data-dir", root, "Prism")
    assert result.returncode == 0, result.stderr
    source = _source(result.stdout, root)
    row, *_ = _rows(source, "GrantedEffectStatSetsPerLevel")
    assert object_dict(row["fields"])["FloatStats"] == [0, 999, 1]
    assert object_dict(row["resolved"])["FloatStats"] == [
        {"table": "Stats.dat64", "row": 0, "Id": "prism_power"},
        None,
        {"table": "Stats.dat64", "row": 1, "Id": "prism_quality"},
    ]
    broken, _ = _rows(source, "GemEffects")
    assert object_dict(broken["fields"])["GrantedEffect"] == _UNKNOWN_EFFECT
    assert object_dict(broken["resolved"])["GrantedEffect"] is None
    cold = {"table": "GrantedEffects.dat64", "row": 1, "Id": "Cold"}
    assert source["diagnostics"] == [
        {
            "row": {"table": "GrantedEffectsPerLevel.dat64", "row": 2},
            "array_lengths": {"CostAmounts": 0, "CostTypes": 1},
        },
        {"row": row["ref"], "unresolved": "FloatStats"},
        {"row": cold, "duplicate_axis_keys": {"GemLevel": [1]}},
        {"row": row["ref"], "array_lengths": {"FloatStats": 3, "BaseResolvedValues": 2}},
        {"row": cold, "effect_only_levels": [2], "primary_set_only_levels": []},
        {
            "row": {"table": "GrantedEffectQualityStats.dat64", "row": 0},
            "array_lengths": {"Stats": 1, "StatsValuesPermille": 0},
        },
        {"row": broken["ref"], "unresolved": "GrantedEffect"},
    ]


@pytest.mark.ported("replay.goose")
def test_gem_inspect_uncut_uses_one_new_file_and_no_skill_tables(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    root = gem_client(tmp_path / _BUILD)
    write_bytes(root / "Data/Balance/GrantedEffectStatSets.datc64", b"never read")
    args = (*_INSPECT, "Uncut Prism", "--data-dir", root)
    result = exporter_cli(*args)
    assert result.returncode == 0, result.stderr
    source = _source(result.stdout, root)
    assert list(object_dict(source["tables"])) == ["BaseItemTypes.dat64"]
    assert source["variants"] == source["diagnostics"] == source["commands"] == []
    out = tmp_path / "report with spaces.json"
    assert exporter_cli(*args, "-o", out).returncode == 0
    assert out.read_bytes() == result.stdout.encode()
    write_bytes(out, b"preserve me")
    assert exporter_cli(*args, "-o", out).returncode == 1
    assert out.read_bytes() == b"preserve me"


@pytest.mark.shared_cli
def test_gem_inspect_follows_unrendered_variants_and_repeated_slots(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    root = gem_client(
        tmp_path / _BUILD, variants=(1, 0, 1), overrides={("SkillGems", 0): {"IsVaalVariant": True}}
    )
    result = exporter_cli(*_INSPECT, "--data-dir", root, "Prism")
    assert result.returncode == 0, result.stderr
    source = _source(result.stdout, root)
    assert [object_dict(v)["row"] for v in object_list(source["variants"])] == [1, 0, 1]
    for table in ("GemEffects", "GrantedEffects"):
        assert [object_dict(v["ref"])["row"] for v in _rows(source, table)] == [0, 1]


@pytest.mark.ported("cli.goose")
@pytest.mark.parametrize(
    ("args", "message"),
    [
        ((), "one of the arguments NAME --id is required"),
        (("--id", "invalid"), "--id needs the exact Metadata/... identifier."),
        (("Prism", "--id", _PRISM), "argument --id: not allowed with argument NAME"),
        (("--id", _PRISM, "Prism"), "argument NAME: not allowed with argument --id"),
        (("Prism", "--base-revision", "123"), "--base-revision requires --article"),
        (
            ("Prism", "--article", "missing", "--base-revision", "0"),
            "--base-revision must be positive",
        ),
        (("Prism", "--effect", "Cold"), "unrecognized arguments: --effect"),
        (("--all",), "unrecognized arguments: --all"),
    ],
)
def test_gem_inspect_rejects_bad_options_before_reading_data(
    args: tuple[str, ...], message: str, exporter_cli: ExporterCli
) -> None:
    result = exporter_cli(*_INSPECT, *args)
    assert result.returncode == _USAGE_ERROR
    assert not result.stdout
    assert result.stderr.startswith(f"pypoe gem inspect: {message}\n")


def _uncut_article(root: Path, cli: ExporterCli) -> str:
    draft = cli("gem", "export", "Uncut Prism", "--data-dir", root, "--quiet", "--offline")
    assert draft.returncode == 0, draft.stderr
    return draft.stdout.removesuffix("\n")


@pytest.mark.ported("replay.goose")
@pytest.mark.parametrize("revision", [None, 847])
def test_article_review_preserves_input_bytes_and_compares_named_parameters(
    tmp_path: Path, exporter_cli: ExporterCli, revision: int | None
) -> None:
    root = gem_client(tmp_path / _BUILD)
    generated = _uncut_article(root, exporter_cli)
    nested = "{{Cite|link=[[Some page|a=b]]|value=<nowiki>|x=y</nowiki>}}"
    name = f"|{'name':<40}= Uncut Prism\n"
    size_x = f"|{'size_x':<40}= 1\n"
    assert generated.count(name) == generated.count(size_x) == 1
    changed = (
        generated.replace("{{Item", "{{Template:Item")
        .replace(name, f"|{'name':<40}= Éclat\n|notes = {nested}\n")
        .replace(size_x, "")
    )
    original = f"<!-- {{{{Item|ignored}}}} -->\n{changed}\nAfterword.\n".replace(
        "\n", "\r\n"
    ).encode()
    article = tmp_path / "saved.wiki"
    write_bytes(article, original)
    flags = () if revision is None else ("--base-revision", str(revision))
    result = exporter_cli(
        *_INSPECT, "--article", article, "--data-dir", root, "Uncut Prism", *flags
    )
    assert result.returncode == 0, result.stderr
    report = decode_object(result.stdout)
    assert report.pop("article") == {
        "base_revision": revision,
        "field_differences": [
            {"article": "Éclat", "field": "name", "generated": "Uncut Prism"},
            {"article": nested, "field": "notes", "generated": None},
            {"article": None, "field": "size_x", "generated": "1"},
        ],
        "generated_sha256": hashlib.sha256(generated.encode()).hexdigest(),
        "source_sha256": hashlib.sha256(original).hexdigest(),
    }
    source = exporter_cli(*_INSPECT, "--data-dir", root, "Uncut Prism")
    assert report == decode_object(source.stdout)
    assert article.read_bytes() == original


@pytest.mark.ported("replay.goose")
@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("other", "identity or class"),
        ("repeat", "Ambiguous Item parameter"),
        ("nested", "exactly one top-level Item"),
        ("duplicate", "exactly one top-level Item"),
        ("missing", "exactly one top-level Item"),
        ("source", "separate from the article"),
        ("multiple", "Expected one supported Item export"),
    ],
)
def test_article_review_refuses_ambiguous_inputs_before_publishing(
    tmp_path: Path, exporter_cli: ExporterCli, change: str, reason: str
) -> None:
    root = gem_client(tmp_path / _BUILD)
    generated = _uncut_article(root, exporter_cli)
    article = tmp_path / "saved.wiki"
    content = {
        "other": generated.replace("SkillGemPrismUncut", "SkillGemOther"),
        "repeat": generated.replace("{{Item", "{{Item|name=Repeated"),
        "nested": "{{Outer|value=" + generated + "}}",
        "duplicate": generated + generated,
        "missing": "<nowiki>" + generated + "</nowiki>",
    }.get(change, generated)
    write_bytes(article, content.encode())
    output = article if change == "source" else tmp_path / "result.json"
    name = "Prism" if change == "multiple" else "Uncut Prism"
    result = exporter_cli(*_INSPECT, name, "--article", article, "--data-dir", root, "-o", output)
    assert result.returncode == 1, result.stderr
    assert reason in result.stderr
    assert not result.stdout
    assert article.read_bytes() == content.encode()
    if output != article:
        assert not output.exists()
