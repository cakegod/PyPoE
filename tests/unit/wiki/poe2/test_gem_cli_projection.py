"""Follow a multi-effect gem from keyed client rows through export and audit."""

import json
from dataclasses import dataclass
from io import BytesIO
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol, cast
lazy from pathlib import Path

import msgspec
import mwparserfromhell
import pytest
from PIL import Image

from pypoe.cli.commands import gem_package
from pypoe.export.context import DataContext
from pypoe.game.constants.poe2 import GemStyles
from pypoe.game.formats.identity import Language
from pypoe.game.schemas import load_for_poe2_patch
from pypoe.game.source.builds import DEFAULT_BUILD, PatchVersion
from pypoe.game.storage.bundle import Index
from pypoe.wiki import artwork as _artwork
from pypoe.wiki.assets import article_art
from pypoe.wiki.poe2.article import article_fields
from tests.unit.wiki._binary import write_client
lazy from tests.conftest import CliResult

from ._access import get_attribute, set_attribute
from ._checks import expect_result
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


class _TemplateFilter(Protocol):
    def filter_templates(self, *, recursive: bool = ...) -> list[object]: ...


def _json(raw: str | bytes) -> dict[str, object]:
    data = raw.encode() if isinstance(raw, str) else raw
    return msgspec.json.decode(data, type=dict[str, object])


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


def _constant_digest(*_args: object) -> str:
    return "a" * 64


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
    monkeypatch.setattr(gem_package, "pinned_index_sha256", _constant_digest)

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


def _pages(text: str) -> dict[str, dict[str, str]]:
    templates = _template_filter(mwparserfromhell.parse(text)).filter_templates(recursive=False)
    pages = [article_fields(str(template)) for template in templates]
    by_variant = {fields["gem_effect_id"]: fields for fields in pages}
    assert len(by_variant) == len(pages), "duplicate emitted gem variant"
    return by_variant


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


@pytest.mark.parametrize("effect", ["", " \t"])
@pytest.mark.parametrize("action", ["package"])
@pytest.mark.ported("validation.goose")
def test_empty_effect_does_not_expand_to_every_variant(
    exporter_cli: Callable[..., CliResult],
    build_prism_client: Callable[..., Path],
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
        build_prism_client(),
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


def test_package_keeps_primary_and_secondary_icons_when_a_bound_name_is_normalized(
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
