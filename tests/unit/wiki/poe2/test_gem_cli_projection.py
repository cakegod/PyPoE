"""Follow a multi-effect gem from keyed client rows through export and audit."""

import hashlib
import json
from dataclasses import dataclass
from functools import partial
from io import BytesIO
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol, TypedDict, cast
lazy from pathlib import Path

import msgspec
import mwparserfromhell
import pytest
from PIL import Image

from pypoe.cli.commands import gem_audit, gem_package
from pypoe.export.context import DataContext
from pypoe.game.constants.poe2 import GemStyles
from pypoe.game.formats.identity import Language
from pypoe.game.schemas import load_for_poe2_patch
from pypoe.game.source.builds import DEFAULT_BUILD, PatchVersion
from pypoe.game.storage.bundle import Index
from pypoe.wiki import artwork as _artwork
from pypoe.wiki.assets import article_art
from pypoe.wiki.contract import bulk_export, gem_export
from pypoe.wiki.poe2 import items
from pypoe.wiki.poe2.article import article_fields
from pypoe.wiki.poe2.gems import cache as gem_cache
from pypoe.wiki.poe2.gems.infobox import compact_gem, gem_table_rows
from tests._exchange import Command, service
lazy from tests.conftest import CliResult

from .._binary import write_client
from ._access import get_attribute, set_attribute
from ._checks import expect_result
from ._io import write_bytes as _write_bytes
from ._io import write_text as _write_text

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from pypoe.game.formats.dat import DatRecord, Table

_drafts = cast("Callable[..., Iterable[tuple[str, str]]]", get_attribute(_artwork, "_drafts"))

BASE_ID = "Metadata/Items/Gems/SkillGemPrism"


TWO = 2


@dataclass(frozen=True, slots=True)
class _PrismRows:
    hot: DatRecord
    cold: DatRecord
    pulse: DatRecord
    xp: DatRecord


@dataclass(frozen=True, slots=True)
class _PrismClientOptions:
    hot_levels: Sequence[tuple[int, int]] = ((2, 12), (5, 60), (1, 9), (3, 16))
    pulse_levels: Sequence[tuple[int, int]] = ((3, 4), (2, 2))
    vaal: bool = False
    cold_style: object = GemStyles.UNUSED_1
    hot_style: object = GemStyles.DEFAULT
    sparse_quality: bool = False
    sparse_secondary_cost: bool = False
    base_name: str = "Prism"
    cold_name: str = "Cold Prism"
    twin: bool = False


def _client_options(options: Mapping[str, object]) -> _PrismClientOptions:
    allowed = {
        "hot_levels",
        "pulse_levels",
        "vaal",
        "cold_style",
        "hot_style",
        "base_name",
        "cold_name",
        "twin",
        "sparse_quality",
        "sparse_secondary_cost",
    }
    if unknown := sorted(options.keys() - allowed):
        raise TypeError(f"Unexpected build option {unknown[0]!r}")
    defaults = _PrismClientOptions()
    return _PrismClientOptions(
        hot_levels=cast(
            "Sequence[tuple[int, int]]", options.get("hot_levels", defaults.hot_levels)
        ),
        pulse_levels=cast(
            "Sequence[tuple[int, int]]", options.get("pulse_levels", defaults.pulse_levels)
        ),
        vaal=cast("bool", options.get("vaal", defaults.vaal)),
        sparse_quality=cast("bool", options.get("sparse_quality", defaults.sparse_quality)),
        sparse_secondary_cost=cast("bool", options.get("sparse_secondary_cost", False)),
        cold_style=options.get("cold_style", defaults.cold_style),
        hot_style=options.get("hot_style", defaults.hot_style),
        base_name=cast("str", options.get("base_name", defaults.base_name)),
        cold_name=cast("str", options.get("cold_name", defaults.cold_name)),
        twin=cast("bool", options.get("twin", defaults.twin)),
    )


class _ArtifactRow(TypedDict):
    variant: str
    status: str
    fields: dict[str, str]
    findings: list[dict[str, object]]


class _TemplateFilter(Protocol):
    def filter_templates(self, *, recursive: bool = ...) -> list[object]: ...


def _json(raw: str | bytes) -> dict[str, object]:
    data = raw.encode() if isinstance(raw, str) else raw
    return msgspec.json.decode(data, type=dict[str, object])


def _mapping(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise TypeError(f"Expected a mapping, got {type(value).__name__}")
    return cast("dict[str, object]", value)


def _seq(value: object) -> list[object]:
    if not isinstance(value, list):
        raise TypeError(f"Expected a list, got {type(value).__name__}")
    return cast("list[object]", value)


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError(f"Expected text, got {type(value).__name__}")
    return value


def _template_filter(code: object) -> _TemplateFilter:
    return cast("_TemplateFilter", code)


def _artifact_rows(raw: str | bytes) -> dict[str, _ArtifactRow]:
    report = _json(raw)
    records = cast("list[_ArtifactRow]", _seq(report["records"]))
    return {record["variant"]: record for record in records}


def _constant_digest(*_args: object) -> str:
    return "a" * 64


def _fixed_fingerprint(*_args: object) -> str:
    return "build"


def _no_local(*_args: object) -> None:
    return None


class _MemoryTables(Protocol):
    def add(self, name: str, *rows: Mapping[str, object]) -> Table: ...

    def __getitem__(self, name: str) -> Table: ...


def _effect(
    name: str, description: str, cast: int, path: str, stat_set: DatRecord | object
) -> dict[str, object]:
    return {
        "Id": name + "Player",
        "IsSupport": False,
        "ActiveSkill": {
            "Id": name,
            "DisplayedName": name,
            "Icon_DDSFile": f"Art/{name}.dds",
            "Description": description,
            "StatDescription": path,
            "WeaponRequirements": None,
        },
        "CastTime": cast,
        "CostTypes": [{"Id": "Mana"}, {"Id": "Life"}],
        "StatSet": stat_set,
        "AdditionalStatSets": [],
    }


def _timing(effect: object, level: int, mana: int, life: int) -> dict[str, object]:
    return {
        "GrantedEffect": effect,
        "Level": level,
        "CostAmounts": [mana, life],
        "CostMultiplier": 0,
        "StoredUses": 0,
        "Cooldown": 0,
        "VaalSouls": 0,
        "VaalStoredUses": 0,
        "SoulGainPreventionDuration": 0,
        "AttackSpeedMultiplier": 0,
        "Reservation": 0,
        "AttackTime": 0,
    }


def _add_prism_variants(rr: _MemoryTables, config: _PrismClientOptions) -> _PrismRows:
    stat_rows: list[dict[str, object]] = [
        {
            "Id": name,
            "ConstantStats": [],
            "ConstantStatsValues": [],
            "ImplicitStats": [],
            "IgnoredStats": [],
        }
        for name in ("HotStats", "ColdStats", "PulseStats")
    ]
    if config.sparse_quality:
        stat_rows.append(stat_rows[2] | {"Id": "SparseQualityStats"})
    stats = rr.add("GrantedEffectStatSets.dat64", *stat_rows)
    hot, cold, pulse = rr.add(
        "GrantedEffects.dat64",
        _effect(
            "HotPrism",
            "A rushing flame.",
            650,
            "prism/statset_0.csd" if config.sparse_quality else "hot.csd",
            stats[0],
        )
        | ({"AdditionalStatSets": [None, stats[3]]} if config.sparse_quality else {}),
        _effect("ColdPrism", "A sheet of frost.", 950, "cold.csd", stats[1]),
        _effect("Pulse", "Creates a pulse.", 1000, "pulse.csd", stats[2])
        | (
            {"CostTypes": [None, {"Id": "Life", "FormatText": "{0} Life", "Divisor": 1}]}
            if config.sparse_secondary_cost
            else {}
        ),
    )
    variants = rr.add(
        "GemEffects.dat64",
        *(
            {
                "Id": key,
                "Name": name,
                "GrantedEffect": effect,
                "ItemColor": style,
                "AdditionalGrantedEffects": extra,
                "GemTags": [],
                "SupportText": "",
            }
            for key, name, effect, extra, style in (
                ("PrismCold", config.cold_name, cold, [], config.cold_style),
                ("PrismHot", "", hot, [pulse], config.hot_style),
            )
        ),
    )
    base: dict[str, object] = {
        "Id": BASE_ID,
        "Name": config.base_name,
        "ItemClass": {"Id": "Active Skill Gem"},
        "Width": 1,
        "Height": 1,
        "DropLevel": 1,
        "InheritsFrom": "Metadata/Gem",
        "Tags": [],
        "Implicit_Mods": [],
    }
    bases = [{"Id": "Metadata/Other", "Name": "Other", "ItemClass": {"Id": "QuestItem"}}, base]
    if config.twin:
        bases.append(base | {"Id": BASE_ID + "Twin"})
    expect_result(rr.add("BaseItemTypes.dat64", *bases))
    (xp,) = rr.add("ItemExperienceTypes.dat64", {"Id": "PrismProgression"})
    gem = {
        "BaseItemType": 1,
        "GemEffects": list(variants),
        "ItemExperienceType": xp,
        "CraftingLevel": 2,
        "GemType": 0,
        "IsVaalVariant": config.vaal,
        "StrengthRequirementPercent": 0,
        "DexterityRequirementPercent": 0,
        "IntelligenceRequirementPercent": 100,
    }
    expect_result(
        rr.add("SkillGems.dat64", gem, *((gem | {"BaseItemType": 2},) if config.twin else ()))
    )
    return _PrismRows(hot, cold, pulse, xp)


def _add_progression(rr: _MemoryTables, rows: _PrismRows, config: _PrismClientOptions) -> None:
    hot, cold, pulse, xp = rows.hot, rows.cold, rows.pulse, rows.xp
    # Each source deliberately has a different order. Level 5 has stats but no timing.
    expect_result(
        rr.add(
            "ItemExperiencePerLevel.dat64",
            *(
                {"ItemExperienceType": xp, "ItemCurrentLevel": n, "Level": req}
                for n, req in [(2, 13), (3, 21), (1, 0)]
            ),
        )
    )
    pulse_costs = (
        (_timing(pulse, 2, 99, 7), _timing(pulse, 3, 99, 11))
        if config.sparse_secondary_cost
        else ()
    )
    if pulse_costs:
        expect_result(
            rr.add("ClientStrings.dat64", {"Id": "ItemDisplaySkillGemManaCost", "Text": "Cost"})
        )
    expect_result(
        rr.add(
            "GrantedEffectsPerLevel.dat64",
            _timing(hot, 3, 16, 9),
            _timing(cold, 2, 9, 2),
            _timing(hot, 1, 0, 3),
            _timing(cold, 3, 13, 4),
            _timing(hot, 2, 11, 7),
            _timing(cold, 1, 5, 1),
            *pulse_costs,
        )
    )
    expect_result(
        rr.add(
            "GrantedEffectStatSetsPerLevel.dat64",
            *(
                {
                    "StatSet": effect["StatSet"],
                    "GemLevel": level,
                    "BaseMultiplier": 0,
                    "AttackCritChance": 0,
                    "SpellCritChance": 0,
                    "FloatStats": [{"Id": "test_prism_power"}],
                    "BaseResolvedValues": [power],
                    "AdditionalStats": [],
                    "AdditionalStatsValues": [],
                }
                for effect, levels in (
                    (hot, config.hot_levels),
                    (cold, [(3, 55), (1, 21), (2, 34)]),
                    (pulse, config.pulse_levels),
                )
                for level, power in levels
            ),
        )
    )
    expect_result(
        rr.add(
            "GrantedEffectQualityStats.dat64",
            {
                "GrantedEffect": hot,
                "Stats": [{"Id": "test_prism_quality"}],
                "StatsValuesPermille": [250],
                "AltStats": [{"Id": "test_prism_alt_quality"}],
                "AltStatValuesPermille": [500],
            },
            {
                "GrantedEffect": pulse,
                "Stats": [{"Id": "test_secondary_quality"}],
                "StatsValuesPermille": [100],
                "AltStats": [],
                "AltStatValuesPermille": [],
            },
        )
    )


@pytest.fixture
def build_prism_client(
    native_cli: Path | None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dat_tables: Callable[[object], _MemoryTables],
) -> Callable[..., Path]:
    client = tmp_path / "synthetic-client"
    descriptions = client / "Data" / "StatDescriptions"
    descriptions.mkdir(parents=True)
    for name in ("hot", "cold", "pulse"):
        text = f'description\n 1 test_prism_power\n 1\n # "{name} power {{0}}"\n'
        if name == "pulse":
            text += (
                'description\n 1 test_secondary_quality\n 1\n # gem_quality "{0}% pulse speed"\n'
            )
        if name == "hot":
            text += (
                'description\n 1 test_prism_quality\n 1\n # gem_quality "{0}% bonus damage"\n'
                'description\n 1 test_prism_alt_quality\n 1\n # "{0}% bonus pulse damage"\n'
            )
        _write_text(descriptions / f"{name}.csd", text, encoding="utf-16")
    (client / "Metadata").mkdir()
    _write_text(client / "Metadata" / "Gem.it", 'version 1\nextends "nothing"\n', encoding="utf-16")

    # Stub only the binary DAT/archive boundary; keep the actual builder, translations and codecs.
    for command in (gem_package, gem_audit):
        monkeypatch.setattr(command, "pinned_index_sha256", _constant_digest)

    def build(**options: object) -> Path:
        config = _client_options(options)
        if config.sparse_quality:
            numbered = descriptions / "prism"
            numbered.mkdir()
            for slot, stat in (
                (
                    0,
                    (
                        'description\n 1 test_prism_power\n 1\n # "hot power {0}"\n'
                        'description\n 1 test_prism_alt_quality\n 1\n # "{0}% bonus pulse damage"\n'
                    ),
                ),
                (
                    1,
                    'description\n 1 test_prism_quality\n 1\n # gem_quality "{0}% wrong quality bonus"\n',
                ),
                (
                    2,
                    'description\n 1 test_prism_quality\n 1\n # gem_quality "{0}% intended quality bonus"\n',
                ),
            ):
                _write_text(numbered / f"statset_{slot}.csd", stat, encoding="utf-16")
        rr = dat_tables(load_for_poe2_patch(DEFAULT_BUILD))
        rows = _add_prism_variants(rr, config)
        _add_progression(rr, rows, config)
        if native_cli is not None:
            write_client(rr, client)

        def relational_reader(*_args: object, **_kwargs: object) -> _MemoryTables:
            return rr

        monkeypatch.setattr(DataContext, "relational_reader", relational_reader)
        return client

    return build


@pytest.fixture
def prism_client(build_prism_client: Callable[..., Path]) -> Path:
    return build_prism_client()


def _pages(text: str) -> dict[str, dict[str, str]]:
    templates = _template_filter(mwparserfromhell.parse(text)).filter_templates(recursive=False)
    pages = [article_fields(str(template)) for template in templates]
    by_variant = {fields["gem_effect_id"]: fields for fields in pages}
    assert len(by_variant) == len(pages), "duplicate emitted gem variant"
    return by_variant


def _row_values(page: Mapping[str, str], field: str) -> list[tuple[int, str]]:
    return [
        (int(level), value)
        for level, name, value in gem_table_rows("gem_levels", page["gem_levels"])[1:]
        if name == field
    ]


@pytest.mark.shared_cli
def test_gem_export_preserves_sparse_numbered_quality_slots(
    exporter_cli: Callable[..., CliResult], build_prism_client: Callable[..., Path]
) -> None:
    result = exporter_cli(
        "gem",
        "export",
        "Prism",
        "--data-dir",
        build_prism_client(sparse_quality=True),
        "--patch",
        DEFAULT_BUILD.value,
    )

    assert result.returncode == 0, result.stderr
    quality = _pages(result.stdout)["PrismHot"]["quality_type1_stat_text"]
    assert "(0-5)% intended quality bonus" in quality
    assert "wrong quality bonus" not in quality


@pytest.mark.shared_cli
def test_gem_export_preserves_sparse_secondary_cost_slots(
    exporter_cli: Callable[..., CliResult], build_prism_client: Callable[..., Path]
) -> None:
    result = exporter_cli(
        "gem",
        "export",
        "Prism",
        "--data-dir",
        build_prism_client(sparse_secondary_cost=True),
        "--patch",
        DEFAULT_BUILD.value,
    )

    assert result.returncode == 0, result.stderr
    pulse = _pages(result.stdout)["PrismHot"]["skill_section2_text"]
    assert "Cost: (7-11) Life" in pulse
    assert "99 Life" not in pulse


@pytest.mark.shared_cli
def test_bulk_drafts_keep_both_variants_and_the_audit(
    exporter_cli: Callable[..., CliResult], prism_client: Path, tmp_path: Path
) -> None:
    request = bulk_export(
        "gem",
        game=2,
        patch=DEFAULT_BUILD.value,
        language="English",
        data_dir=prism_client,
        output_dir=tmp_path / "gem drafts",
    )
    result = exporter_cli(*request.argv)
    assert result.returncode == 0, result.stderr
    drafts = sorted(request.directory.glob("*.wiki"))
    assert len(drafts) == TWO
    audit = _json((request.directory / "gems.json").read_bytes())
    assert audit["build"] == DEFAULT_BUILD.value
    assert len(_seq(audit["records"])) == TWO
    one = exporter_cli(
        "gem", "export", "--data-dir", prism_client, "--patch", DEFAULT_BUILD.value, "Prism"
    )
    assert _pages("\n".join(p.read_text(encoding="utf-8") for p in drafts)) == _pages(one.stdout)
    _write_text(drafts[0], "Editor changes", encoding="utf-8")
    assert exporter_cli(*request.argv).returncode
    assert drafts[0].read_text(encoding="utf-8") == "Editor changes"


def _check_artwork_drafts(report: Path, held: Path) -> None:
    folder = report.parent
    digest = _text(_json(report.read_bytes())["bundle_index_sha256"])
    (checked,) = [file for file in folder.glob("*.wiki") if file != held]
    held = held.rename(folder / "renamed.wiki")
    for path in (folder, checked):
        assert list(_drafts([path], DEFAULT_BUILD, digest=digest)) == [
            (str(checked), checked.read_text(encoding="utf-8"))
        ]
        with pytest.raises(ValueError, match="pinned build"):
            expect_result(list(_drafts([path], PatchVersion("1.0.0.2.1"))))
    with pytest.raises(ValueError, match="review"):
        expect_result(list(_drafts([held], DEFAULT_BUILD)))
    with pytest.raises(ValueError, match="pinned build"):
        expect_result(list(_drafts([checked], DEFAULT_BUILD, game=1)))
    with pytest.raises(ValueError, match="pinned build"):
        expect_result(list(_drafts([folder], DEFAULT_BUILD, digest="wrong-index")))
    _write_text(
        checked,
        checked.read_text(encoding="utf-8").replace("PrismCold", "OtherVariant"),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="does not match"):
        expect_result(list(_drafts([checked], DEFAULT_BUILD)))
    checked.unlink()
    with pytest.raises(ValueError, match="No unheld"):
        expect_result(list(_drafts([folder], DEFAULT_BUILD)))


@pytest.mark.shared_cli
def test_missing_secondary_row_holds_only_its_variant_even_when_text_matches_zero(
    exporter_cli: Callable[..., CliResult], build_prism_client: Callable[..., Path], tmp_path: Path
) -> None:
    def export(label: str, levels: Sequence[tuple[int, int]]) -> _ArtifactRow:
        client = build_prism_client(hot_levels=((1, 9), (2, 12), (3, 16)), pulse_levels=levels)
        out = tmp_path / label
        result = exporter_cli(
            "gem",
            "export",
            "--all",
            "--quiet",
            "--data-dir",
            client,
            "--patch",
            DEFAULT_BUILD.value,
            "--output-dir",
            out,
        )
        assert result.returncode == 0, result.stderr
        by_id = _artifact_rows((out / "gems.json").read_bytes())
        assert by_id["PrismCold"]["status"] == "checked"
        hot = by_id["PrismHot"]
        drafts = list(out.glob("*review*.wiki"))
        assert len(drafts) == int(label == "missing")
        assert ("Review " in result.stderr) == bool(drafts)
        if drafts:
            assert list(_pages(drafts[0].read_text(encoding="utf-8"))) == ["PrismHot"]
            _check_artwork_drafts(out / "gems.json", drafts[0])
        return hot

    complete = export("zero", [(3, 0), (2, 30)])
    partial = export("missing", [(2, 30)])
    assert complete["status"] == "checked"
    assert partial["status"] == "review"
    assert partial["fields"] == complete["fields"]
    assert "pulse power (30-0)" in partial["fields"]["skill_section2_text"]
    assert partial["findings"] == [
        {
            "severity": "review",
            "check": "missing_secondary_levels",
            "owner": "PulseStats",
            "levels": [3],
        }
    ]


@pytest.mark.parametrize(
    "options",
    [
        ("--all",),
        ("--all", "--output-dir", "folder", "--effect", "Prism"),
        ("--output-dir", "folder", "Prism"),
        ("--all", "-o", "file"),
        ("--all", "--output-dir", "folder", "Prism"),
    ],
)
@pytest.mark.shared_cli
def test_bulk_drafts_require_a_new_directory_and_no_other_selectors(
    exporter_cli: Callable[..., CliResult], options: Sequence[str]
) -> None:
    assert exporter_cli("gem", "export", *options).returncode == TWO


@pytest.mark.shared_cli
def test_export_routes_variants_by_identity_and_progression_by_level(
    exporter_cli: Callable[..., CliResult], prism_client: Path
) -> None:
    args = ("gem", "export", "--data-dir", prism_client, "--patch", DEFAULT_BUILD.value)
    result = exporter_cli(*args, "Prism")
    assert result.returncode == 0, result.stderr
    export = partial(
        gem_export, data_dir=prism_client, language="English", patch=DEFAULT_BUILD.value
    )
    assert exporter_cli(*export("Prism").argv) == result
    pages = _pages(result.stdout)
    assert set(pages) == {"PrismHot", "PrismCold"}

    hot, cold = pages["PrismHot"], pages["PrismCold"]
    assert (hot["name"], hot["metadata_id"], hot["skill_id"], hot["cast_time"]) == (
        "Prism",
        BASE_ID,
        "HotPrismPlayer",
        "0.65",
    )
    assert (cold["name"], cold["base_item_id"], cold["skill_id"], cold["cast_time"]) == (
        "Cold Prism",
        BASE_ID,
        "ColdPrismPlayer",
        "0.95",
    )
    assert hot["additional_skill_ids"] == "PulsePlayer"
    assert "additional_skill_ids" not in cold
    assert hot["skill_section1_text"] == "hot power (12-16)"
    assert [line.strip() for line in hot["skill_section2_text"].splitlines()] == [
        "Creates a pulse.",
        "pulse power (2-4)",
    ]
    assert cold["skill_section1_text"] == "cold power (34-55)"
    assert "skill_section2_text" not in cold
    assert gem_table_rows("gem_quality_stats", hot["gem_quality_stats"])[1:] == [
        ["1", "1", "250", "test_prism_quality"]
    ]
    assert [float(value) for value in hot["quality_type1_breakpoints"].split(",")] == [4]
    assert "(0-2)% pulse speed" in hot["quality_type1_stat_text"]
    assert "(0-5)% bonus damage" in hot["quality_type1_stat_text"]
    assert "(0-10)% bonus pulse damage" in hot["quality_type1_stat_text"]
    assert "gem_quality_stats" not in cold
    assert "quality_type1_stat_text" not in cold
    for page in (hot, cold):
        assert page["gem_min_level"] == "2"
        assert page["gem_level_count"] == "3"
        assert _row_values(page, "level_requirement") == [(1, "0"), (2, "13"), (3, "21")]
    assert _row_values(hot, "cost_amounts") == [(1, "0,3"), (2, "11,7"), (3, "16,9")]
    assert _row_values(cold, "cost_amounts") == [(1, "5,1"), (2, "9,2"), (3, "13,4")]

    for query, options, expected in (
        ("Cold Prism", (), {"PrismCold": cold}),
        (BASE_ID, ("--effect", "HotPrismPlayer"), {"PrismHot": hot}),
    ):
        selected = exporter_cli(*args, *(["--id"] if query == BASE_ID else []), query, *options)
        assert selected.returncode == 0, selected.stderr
        assert _pages(selected.stdout) == expected
        request = (
            export(gem_id=BASE_ID, effect="HotPrismPlayer") if query == BASE_ID else export(query)
        )
        assert exporter_cli(*request.argv) == selected

    wrong = exporter_cli(*export("Prism", effect="PrismHot").argv)
    assert wrong.returncode == 1
    assert not wrong.stdout
    assert "PrismHot" in wrong.stderr


@pytest.mark.shared_cli
def test_fixed_gem_with_engraving_tier_can_be_checked_and_exported(
    native_cli: Path | None, exporter_cli: Callable[..., CliResult], prism_client: Path
) -> None:
    context = DataContext(str(prism_client), Language("English"), DEFAULT_BUILD)
    tables = cast("_MemoryTables", cast("object", context.relational_reader()))
    xp = tables["ItemExperienceTypes.dat64"][0]
    xp[xp.parent.table_columns["Id"]] = "FixedLevel2"
    for table, field in (
        ("GrantedEffectStatSetsPerLevel.dat64", "GemLevel"),
        ("GrantedEffectsPerLevel.dat64", "Level"),
        ("ItemExperiencePerLevel.dat64", "ItemCurrentLevel"),
    ):
        rows = [dict(zip(r.keys(), r, strict=True)) for r in tables[table] if r[field] == TWO]
        expect_result(tables.add(table, *rows))
    if native_cli is not None:
        write_client(tables, prism_client)
    source = ("--data-dir", prism_client, "--patch", DEFAULT_BUILD.value)
    audit = exporter_cli("gem", "check", *source, "--format", "json")
    assert audit.returncode == 0, audit.stderr
    assert _json(audit.stdout)["counts"] == {"checked": 2}
    exported = exporter_cli("gem", "export", "Prism", *source)
    assert exported.returncode == 0, exported.stderr
    pages = _pages(exported.stdout)
    assert set(pages) == {"PrismHot", "PrismCold"}
    for page in pages.values():
        assert page["gem_fixed_level"] == "2"
        assert "gem_min_level" not in page


@pytest.mark.shared_native
@pytest.mark.usefixtures("native")
def test_quiet_selected_drafts_preserve_review_after_audit_and_repeated_exports(
    command_io: Command,
    exporter_cli: Callable[..., CliResult],
    build_prism_client: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = build_prism_client(hot_levels=((1, 9), (2, 12), (3, 16)), pulse_levels=[(2, 30)])

    command_io.options.update(root=str(root), fingerprint="build")
    command_io.service = service({})

    def gem_source(_args: object) -> tuple[Path, PatchVersion]:
        return root, DEFAULT_BUILD

    for command in (gem_package, gem_audit):
        monkeypatch.setattr(command, "gem_source", gem_source)
    monkeypatch.setattr(gem_cache, "fingerprint", _fixed_fingerprint)

    def cached(name: str, effect: str | None = None) -> str | None:
        return gem_cache.read(root, "build", gem_cache.query_key(name, effect))

    audit = exporter_cli("gem", "check", "--quiet")
    assert audit.returncode == 0, audit.stderr
    assert cached("Prism") is None
    assert cached(BASE_ID) is None
    for query in (("Prism",), ("--id", BASE_ID, "--effect", "HotPrismPlayer")):
        for _ in range(2):
            output = exporter_cli("gem", "export", "--quiet", *query)
            assert output.returncode == 0, output.stderr
            assert output.stderr.startswith("Review Prism (PrismHot)")
            assert "Missing secondary levels (PulseStats): 3" in output.stderr
            assert "PrismCold" not in output.stderr
            assert "Review " not in output.stdout
            assert "pulse power (30-0)" in _pages(output.stdout)["PrismHot"]["skill_section2_text"]
    assert cached("Prism") is None
    assert cached(BASE_ID, "HotPrismPlayer") is None
    clean = exporter_cli("gem", "export", "--quiet", "Cold Prism")
    assert clean.returncode == 0
    assert not clean.stderr
    assert list(_pages(clean.stdout)) == ["PrismCold"]
    assert cached("Cold Prism") == clean.stdout.rstrip()


@pytest.mark.parametrize("effect", ["", " \t"])
@pytest.mark.parametrize("action", ["export", "package"])
@pytest.mark.shared_cli
def test_empty_effect_does_not_expand_to_every_variant(
    exporter_cli: Callable[..., CliResult],
    prism_client: Path,
    action: str,
    effect: str,
    tmp_path: Path,
) -> None:
    target = tmp_path / "draft"
    destination = "--output-dir" if action == "package" else "-o"
    result = exporter_cli(
        "gem",
        action,
        "Prism",
        "--data-dir",
        prism_client,
        "--patch",
        DEFAULT_BUILD.value,
        "--effect",
        effect,
        destination,
        target,
    )
    assert result.returncode == TWO
    assert not result.stdout
    assert "--effect" in result.stderr
    assert "non-blank" in result.stderr
    assert not target.exists()


def _check_package_manifest(out: Path) -> None:
    manifest_data = _json((out / "manifest.json").read_bytes())
    variants = cast("list[dict[str, object]]", _seq(manifest_data["variants"]))
    icons: dict[str, list[tuple[object, object]]] = {}
    for row in variants:
        images = cast("list[dict[str, object]]", _seq(row["images"]))
        icons[_text(row["infobox"])] = [(art["effect"], art["game_path"]) for art in images]
    assert icons == {
        "Prism.wiki": [("HotPrismPlayer", "Art/HotPrism.dds"), ("PulsePlayer", "Art/Pulse.dds")],
        "Cold Prism.wiki": [("ColdPrismPlayer", "Art/ColdPrism.dds")],
    }
    assert all(
        (out / _text(art["file"])).is_file()
        for row in variants
        for art in cast("list[dict[str, object]]", _seq(row["images"]))
    )


def _check_package_artwork(out: Path, client: Path) -> None:
    hot = _pages((out / "Prism.wiki").read_text(encoding="utf-8"))["PrismHot"]
    assert hot["skill_icon"] == "Prism"
    manifest = out / "manifest.json"
    [(_, text)] = _drafts([out], DEFAULT_BUILD)
    context = DataContext(str(client), Language("English"), DEFAULT_BUILD)
    set_attribute(context, "file_system", SimpleNamespace(index=Index()))
    [icon] = article_art(context, text)
    assert (icon.name, icon.path) == ("Cold Prism skill icon.png", "Art/ColdPrism.dds")
    _check_artwork_drafts(manifest, out / "Prism.wiki")
    legacy = _json(manifest.read_bytes())
    legacy_variants = cast("list[dict[str, object]]", _seq(legacy["variants"]))
    for row in legacy_variants:
        del row["status"], row["variant"]
    _write_text(manifest, json.dumps(legacy), encoding="utf-8")
    with pytest.raises(ValueError, match="regenerate with pypoe gem package"):
        expect_result(list(_drafts([out], DEFAULT_BUILD)))


@pytest.mark.shared_cli
def test_package_keeps_primary_and_secondary_icons_when_a_bound_name_is_normalized(
    command_io: Command,
    exporter_cli: Callable[..., CliResult],
    build_prism_client: Callable[..., Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = build_prism_client(base_name="Prism: {0}")
    out = tmp_path / "package"
    texture = BytesIO()
    Image.new("RGBA", (4, 4), "red").save(texture, format="DDS")

    def lookup(_index: object, path: str) -> SimpleNamespace:
        if path not in {"Art/HotPrism.dds", "Art/ColdPrism.dds", "Art/Pulse.dds"}:
            raise FileNotFoundError(path)
        return SimpleNamespace(
            bundle=SimpleNamespace(contents=b""),
            get_file=texture.getvalue,
            span=SimpleNamespace(size=1),
        )

    monkeypatch.setattr(Index, "read_local", _no_local)
    monkeypatch.setattr(Index, "get_file_record", lookup)
    for name in ("HotPrism", "ColdPrism", "Pulse"):
        path = client / "Art" / f"{name}.dds"
        path.parent.mkdir(exist_ok=True)
        _write_bytes(path, texture.getvalue())
    result = exporter_cli(
        "gem",
        "package",
        "Prism",
        "--quiet",
        "--data-dir",
        client,
        "--patch",
        DEFAULT_BUILD.value,
        "--output-dir",
        out,
    )
    assert result.returncode == 0, result.stderr
    assert "Review Prism (PrismHot)" in result.stderr
    assert "Unprojected primary levels: 5" in result.stderr
    assert "PrismCold" not in result.stderr
    assert not result.stdout
    _check_package_manifest(out)
    _check_package_artwork(out, client)


@pytest.mark.parametrize(
    ("styles", "expected"),
    [
        pytest.param({}, {"PrismHot", "PrismCold"}, id="regular-includes-other-colours"),
        pytest.param({"vaal": True}, {"PrismHot"}, id="vaal-unnamed-only"),
        pytest.param(
            {"vaal": True, "cold_style": GemStyles.DEFAULT, "hot_style": GemStyles.UNUSED_2},
            {"PrismCold"},
            id="vaal-named-only",
        ),
        pytest.param(
            {"vaal": True, "hot_style": GemStyles.UNUSED_2},
            set[str](),
            id="vaal-no-draft",
        ),
    ],
)
@pytest.mark.shared_cli
def test_discovery_only_offers_renderable_gems(
    exporter_cli: Callable[..., CliResult],
    build_prism_client: Callable[..., Path],
    styles: Mapping[str, object],
    expected: set[str],
) -> None:
    client = build_prism_client(**styles)
    args = ("--data-dir", client, "--patch", DEFAULT_BUILD.value)
    result = exporter_cli("gem", "find", *args)
    if not expected:
        assert result.returncode == 1
        assert "No gem names available" in result.stderr
        assert not result.stdout
        return

    names = ["Cold Prism", "Prism"] if "PrismCold" in expected else ["Prism"]
    assert result.returncode == 0
    assert result.stdout.splitlines() == names
    for name in names:
        draft = exporter_cli("gem", "export", name, *args)
        assert draft.returncode == 0, draft.stderr
        assert set(_pages(draft.stdout)) == (expected if name == "Prism" else {"PrismCold"})
    if "PrismCold" not in expected:
        target = client / "draft.wiki"
        _write_text(target, "manual edits")
        for query in (("Cold Prism",), ("--id", BASE_ID, "--effect", "ColdPrismPlayer")):
            rejected = exporter_cli("gem", "export", *query, *args, "-o", target)
            assert rejected.returncode == 1
            assert "No matching PoE 2 gem" in rejected.stderr
            assert query[-1] in rejected.stderr
            assert not rejected.stdout
            assert target.read_text() == "manual edits"


@pytest.mark.parametrize("twin", [False, True])
@pytest.mark.shared_cli
def test_gem_find_only_counts_case_aliases_once_per_base(
    exporter_cli: Callable[..., CliResult],
    build_prism_client: Callable[..., Path],
    *,
    twin: bool,
) -> None:
    client = build_prism_client(cold_name="pRiSM", twin=twin)
    args = ("--data-dir", client, "--patch", DEFAULT_BUILD.value)
    result = exporter_cli("gem", "find", *args)
    assert result.returncode == 0, result.stderr
    expected = (
        {"Prism (Skill Gem)": BASE_ID, "Prism (Prism Twin)": BASE_ID + "Twin"}
        if twin
        else {"Prism": BASE_ID}
    )
    assert result.stdout.splitlines() == sorted(expected)
    for name, metadata in expected.items():
        exported = exporter_cli("gem", "export", name, *args)
        assert exported.returncode == 0, exported.stderr
        pages = _pages(exported.stdout)
        assert set(pages) == {"PrismHot", "PrismCold"}
        assert pages["PrismHot"]["metadata_id"] == metadata


@pytest.mark.shared_cli
def test_gem_check_rejects_a_filtered_baseline_that_would_hide_a_removed_variant(
    exporter_cli: Callable[..., CliResult], build_prism_client: Callable[..., Path], tmp_path: Path
) -> None:
    client = build_prism_client(vaal=True, cold_style=GemStyles.DEFAULT)
    check = (
        "gem",
        "check",
        "--data-dir",
        client,
        "--patch",
        DEFAULT_BUILD.value,
        "--format",
        "json",
    )
    baseline = tmp_path / "reviewed.json"
    assert exporter_cli(*check, "-o", baseline).returncode == 0
    report = _json(baseline.read_bytes())
    assert report["counts"] == {"checked": 1, "review": 1}

    expect_result(build_prism_client(vaal=True))  # Only the hot variant still renders.
    candidate = tmp_path / "candidate.json"
    compare = (*check, "--baseline", baseline, "--fail-on-change", "-o", candidate)
    assert exporter_cli(*compare).returncode == 1
    saved = candidate.read_bytes()
    diff = _mapping(_json(saved)["comparison"])
    removed = cast("list[dict[str, object]]", _seq(diff["removed"]))
    assert [row["variant"] for row in removed] == ["PrismCold"]
    assert not diff["added"]
    assert not diff["changed"]

    # A review-only extract still claims it contains the checked variant.
    records = cast("list[dict[str, object]]", _seq(report["records"]))
    report["records"] = [row for row in records if row["status"] == "review"]
    _write_text(baseline, json.dumps(report), encoding="utf-8")
    rejected = exporter_cli(*compare)
    assert rejected.returncode == 1
    assert "baseline counts" in rejected.stderr
    assert candidate.read_bytes() == saved


@pytest.mark.shared_native
@pytest.mark.usefixtures("native")
def test_audit_catches_validly_encoded_values_from_the_wrong_effect(
    command_io: Command,
    exporter_cli: Callable[..., CliResult],
    prism_client: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def audit(status: int, counts: Mapping[str, int]) -> dict[str, _ArtifactRow]:
        result = exporter_cli(
            "gem",
            "check",
            "--data-dir",
            prism_client,
            "--patch",
            DEFAULT_BUILD.value,
            "--format",
            "json",
            "-o",
            "-",
        )
        assert result.returncode == status, result.stdout + result.stderr
        report = _json(result.stdout)
        assert report["counts"] == counts
        return _artifact_rows(result.stdout)

    command_io.service = service({})
    records = audit(0, {"review": 1, "checked": 1})
    assert records["PrismHot"]["findings"] == [
        {"severity": "review", "check": "unprojected_primary_levels", "levels": [5]}
    ]
    cold = records["PrismCold"]
    cost = "gem_levels[2].cost_amounts"
    assert cold["findings"] == []
    assert cold["fields"][cost] == "9,2"
    assert records["PrismHot"]["fields"][cost] == "11,7"

    def crosswire(fields: dict[str, object]) -> dict[str, object]:
        if fields["gem_effect_id"] == "PrismHot":
            fields |= {"level2_cost_amounts": "9,2"}  # Cold Prism's level 2 cost.
        return compact_gem(fields)

    monkeypatch.setattr(items.ItemsParser, "_compact_gem", staticmethod(crosswire))
    command_io.options["overrides"] = {"PrismHot": {"level2_cost_amounts": "9,2"}}
    records = audit(1, {"error": 1, "checked": 1})
    assert records["PrismCold"] == cold
    assert records["PrismHot"]["fields"][cost] == "9,2"
    assert [f for f in records["PrismHot"]["findings"] if f["severity"] == "error"] == [
        {
            "severity": "error",
            "check": "wrong_progression_value",
            "field": "cost_amounts",
            "rows": [{"level": 2, "expected": [11, 7], "actual": "9,2"}],
        },
    ]
    args = ("gem", "export", "--data-dir", prism_client, "--patch", DEFAULT_BUILD.value, "--quiet")
    rejected = exporter_cli(*args, "Prism", "--effect", "HotPrismPlayer")
    assert rejected.returncode == 1
    assert not rejected.stdout
    assert "Wrong progression value" in rejected.stderr
    assert "PrismHot" in rejected.stderr
    accepted = exporter_cli(*args, "Prism", "--effect", "ColdPrismPlayer")
    assert accepted.returncode == 0
    assert list(_pages(accepted.stdout)) == ["PrismCold"]
    assert not accepted.stderr


@pytest.mark.shared_native
@pytest.mark.usefixtures("native")
def test_gem_inspect_pipe_preserves_the_hashed_source(
    command_io: Command,
    tmp_path: Path,
    ascii_pipe_cli: Callable[..., tuple[CliResult, bytes]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "Bundles2").mkdir()
    _write_bytes(tmp_path / "Bundles2" / "_.index.bin", b"fixture")
    source: dict[str, object] = {"item": {"Id": BASE_ID, "Name": "Prï雪m"}}

    def read_source(*_args: object) -> dict[str, object]:
        return source

    monkeypatch.setattr("pypoe.wiki.poe2.gems.source.read_gem_source", read_source)
    command_io.options["source"] = source
    command_io.service = service({})
    result, output = ascii_pipe_cli(
        "gem",
        "inspect",
        "--id",
        BASE_ID,
        "--data-dir",
        tmp_path,
        "--patch",
        DEFAULT_BUILD.value,
        errors="replace",
    )
    assert result.returncode == 0, result.stderr
    report = _json(output)
    assert report["source"] == source
    canonical = json.dumps(source, ensure_ascii=False, sort_keys=True, indent=2)
    assert report["source_sha256"] == hashlib.sha256(canonical.encode()).hexdigest()


@pytest.mark.parametrize("destination", ["-", "report.json"])
@pytest.mark.shared_cli
def test_gem_audit_preserves_unicode_when_stdout_is_ascii(
    ascii_pipe_cli: Callable[..., tuple[CliResult, bytes]],
    build_prism_client: Callable[..., Path],
    tmp_path: Path,
    destination: str,
) -> None:
    client = build_prism_client(base_name="Prï雪m")
    result, output = ascii_pipe_cli(
        "gem",
        "check",
        "--data-dir",
        client,
        "--patch",
        DEFAULT_BUILD.value,
        "--format",
        "json",
        "-o",
        destination,
    )
    assert result.returncode == 0, result.stderr
    payload = output if destination == "-" else (tmp_path / destination).read_bytes()
    assert "Prï雪m" in {
        _text(row["name"])
        for row in cast("list[dict[str, object]]", _seq(_json(payload)["records"]))
    }
