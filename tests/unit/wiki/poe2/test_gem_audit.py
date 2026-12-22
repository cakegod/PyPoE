from collections import UserDict
from collections.abc import Callable, Iterator, Mapping
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast, override
lazy from pathlib import Path

import pytest

from pypoe.cli.commands import gem_audit
from pypoe.export.result import ExporterResult
from pypoe.wiki.model import POE2, Record
from pypoe.wiki.poe2 import gem_projection as projection
from pypoe.wiki.poe2.article import article_fields
from pypoe.wiki.poe2.gems import checks
from pypoe.wiki.poe2.gems.checks import check_progression, check_stats, missing_fields
from pypoe.wiki.poe2.gems.comparison import projection_fields
from pypoe.wiki.poe2.item_infobox import format_item_infobox
lazy from pypoe.export.options import BuilderOptions
lazy from pypoe.game.formats.dat import DatRecord
lazy from tests._native import Native

from ._access import get_attribute

if TYPE_CHECKING:
    from pypoe.export.context import DataContext


class _Builder:
    rr: dict[str, object]
    open_calls: int
    build_calls: int
    render: Callable[[object, BuilderOptions, list[object]], ExporterResult] | None

    def __init__(self, rr: dict[str, object]) -> None:
        self.rr = rr
        self.open_calls = 0
        self.build_calls = 0
        self.render = None

    def open(self, *_args: object, **_kwargs: object) -> SimpleNamespace:
        self.open_calls += 1
        return SimpleNamespace(rr=self.rr, data_context=None)

    def build(self, source: object, options: BuilderOptions, bases: list[object]) -> ExporterResult:
        self.build_calls += 1
        assert self.render is not None
        return self.render(source, options, bases)


def row(**fields: object) -> DatRecord:
    return cast("DatRecord", cast("object", fields))


_section_findings = cast(
    "Callable[..., Iterator[dict[str, object]]]", get_attribute(checks, "_section_findings")
)


@pytest.mark.shared_native("gem._section_findings")
@pytest.mark.usefixtures("check_native_calls")
def test_shared_lines_must_belong_to_distinct_named_source_blocks() -> None:
    fields = {
        "skill_section1_name": "Projectile",
        "skill_section1_text": "Deals 10 damage\nKnocks Back",
        "skill_section2_name": "Explosion",
        "skill_section2_text": "Deals 10 damage\nRadius 2 metres",
    }
    source = {"hit": "Deals 10 damage<br>Knocks Back", "area": "Deals 10 damage<br>Radius 2 metres"}

    def check(data: dict[str, str], evidence: dict[str, str]) -> list[dict[str, object]]:
        return list(_section_findings(data, {}, {}, evidence, primary=None))

    assert check(fields, source) == []
    for changed in (
        {"skill_section2_name": "projectile"},
        {"skill_section1_name": ""},
        {"skill_section1_text": fields["skill_section2_text"]},
        {"skill_section2_text": "Deals 10 damage\nRadius 3 metres"},
    ):
        assert check(fields | changed, source)[0]["check"] == "repeated_section_lines"
    assert check(fields, {"hit": source["hit"]})[0]["lines"] == ["Deals 10 damage"]


@pytest.mark.shared_native("gem._section_findings")
@pytest.mark.usefixtures("check_native_calls")
def test_grouped_sections_require_complete_lines_and_evidence_for_silent_owners() -> None:
    class Owner(Mapping[str, object]):
        _values: dict[str, object]

        def __init__(self, **values: object) -> None:
            self._values = dict(values)

        @override
        def __getitem__(self, key: str) -> object:
            return self._values[key]

        @override
        def __iter__(self) -> Iterator[str]:
            return iter(self._values)

        @override
        def __len__(self) -> int:
            return len(self._values)

        def __setitem__(self, key: str, value: object) -> None:
            self._values[key] = value

        @override
        def __hash__(self) -> int:
            return id(self)

    silent = Owner(
        ImplicitStats=[row(Id="is_hazard", IsPublic=False)],
        ConstantStats=[],
        ConstantStatsValues=[],
    )
    owners = cast("dict[str, DatRecord]", {"trigger": silent, "spawn": Owner(), "burst": Owner()})
    levels = {silent: [row(FloatStats=[], AdditionalStats=[])]}
    text = {"trigger": "", "spawn": "Duration 2", "burst": "Damage 40<br>Radius 2"}
    fields = {"skill_section1_text": "Duration 2\nDamage 40\nRadius 2"}

    def check(evidence: dict[str, str]) -> list[dict[str, object]]:
        return list(_section_findings(fields, owners, levels, evidence, primary=owners["trigger"]))

    assert check(text) == []
    assert check(text | {"burst": "Damage 4"})[0]["unaccounted_owners"] == ["burst"]
    assert check({"spawn": "Duration 2"})[0]["unaccounted_owners"] == ["burst", "trigger"]
    silent["ImplicitStats"] = [row(Id="public_bonus", IsPublic=True)]
    assert check(text)[0]["unaccounted_owners"] == ["trigger"]
    silent["ImplicitStats"] = []
    silent["ConstantStats"] = [row(Id="active_skill_base_area_of_effect_radius")]
    silent["ConstantStatsValues"] = [30]
    assert check(text)[0]["unaccounted_owners"] == ["trigger"]
    silent["ConstantStats"] = []
    silent["ConstantStatsValues"] = []
    levels[silent] = [row(FloatStats=[row(Id="bonus")], AdditionalStats=[])]
    assert check(text)[0]["unaccounted_owners"] == ["trigger"]
    assert check(text | {"trigger": "Duration 2"}) == []


type _AuditCase = tuple[_Builder, str, list[str], DataContext]


@pytest.fixture
def shared_gem_audit(monkeypatch: pytest.MonkeyPatch) -> _AuditCase:
    class Base(UserDict[str, object]):
        rowid: int = 12

    cls = "Active Skill Gem"
    base = Base(Id="Metadata/Items/Gems/Shared", Name="Shared", ItemClass={"Id": cls})
    variants = [
        {
            "Id": key,
            "Name": "Shared",
            "GrantedEffect": {"Id": "SharedPlayer", "ActiveSkill": None},
            "SupportText": "",
        }
        for key in ("A", "B")
    ]
    hidden = variants[0] | {"Id": "C", "Name": "Hidden", "ItemColor": 1}
    gems = [
        {"GemEffects": variants, "IsVaalVariant": False},
        {"GemEffects": [hidden], "IsVaalVariant": True},
    ]
    base_id = str(base["Id"])
    builder = _Builder(
        {
            "SkillGems.dat64": SimpleNamespace(index={"BaseItemType": {12: gems}}),
            "BaseItemTypes.dat64": [base],
        }
    )

    rendered_variants = ["A", "B"]

    def render(_source: object, options: BuilderOptions, bases: list[object]) -> ExporterResult:
        assert bases == [base]
        assert options.item_scope == "gems"
        assert not options.store_images
        diagnostics = options.skill_diagnostics
        assert diagnostics is not None
        diagnostics["test"] += 1
        result = ExporterResult()
        for key in rendered_variants:
            Record(
                "gem",
                base_id,
                {
                    "metadata_id": base_id,
                    "name": "Shared",
                    "class_id": cls,
                    "skill_id": "SharedPlayer",
                    "gem_format": 1,
                    "gem_effect_id": key,
                },
                title="Shared",
                file_label=key,
            ).emit(result, POE2, options)
        return result

    builder.render = render

    def make_command(*_args: object) -> _Builder:
        return builder

    def no_findings(*_args: object, **_kwargs: object) -> list[dict[str, object]]:
        return []

    monkeypatch.setattr(projection, "BuilderCommand", make_command)
    monkeypatch.setattr(projection, "variant_findings", no_findings)
    context = cast("DataContext", cast("object", SimpleNamespace(patch=None)))
    return builder, base_id, rendered_variants, context


@pytest.mark.shared_native
def test_release_and_audit_share_the_rendered_variant_identity(
    native: Native | None,
    shared_gem_audit: _AuditCase,
) -> None:
    builder, base_id, _, context = shared_gem_audit
    exports: list[tuple[str, str, set[str], str | None]] = []

    def on_export(metadata: str, name: str, names: set[str], text: str | None) -> None:
        exports.append((metadata, name, names, text))

    build = projection.project_gems(context, on_export=on_export)
    assert builder.open_calls == 1
    assert builder.build_calls == 1
    assert build.counts == {"checked": 2}
    assert build.rendering_warnings == 1
    assert exports == [
        (
            base_id,
            "Shared",
            {"shared"},
            "\n\n".join(build.text[base_id, key] for key in ("A", "B")),
        )
    ]
    from pypoe.wiki.inventory import Inventory

    inventory = Inventory()
    inventory.add_gems(build, {base_id + "#B"})
    assert [page.identity for page in inventory.pages["gems"]] == [("gems", base_id + "#B")]
    for data in build.records:
        assert data["variant"] in {"A", "B"}
        text = build.text[data["id"], data["variant"]]
        assert article_fields(text)["gem_effect_id"] == data["variant"]

    first_export = exports[0]
    exports.clear()
    audit_only = projection.project_gems(context, on_export=on_export, retain_text=False)
    assert audit_only.text == {}
    assert audit_only.records == build.records
    assert exports == [first_export]
    if native is not None:
        from tests._native import _transport
        from tests.unit.wiki._builders import _copy

        for keep in (False, True):
            assert native(
                "audit.project", _copy(builder.rr, {}), ["A", "B"], keep, base_id + "#B"
            ) == _transport(
                [
                    build.records,
                    build.counts,
                    build.rendering_warnings,
                    first_export[:2],
                    sorted(first_export[2]),
                    first_export[3],
                    list(build.text.values()) if keep else [],
                    [page.identity for page in inventory.pages["gems"]] if keep else [],
                ]
            )


@pytest.mark.parametrize("retain", [True, False])
@pytest.mark.parametrize(
    ("keys", "error"), [(["A"], "Missing variants"), (["A", "A"], "Duplicate export")]
)
@pytest.mark.shared_native
def test_failed_gem_keeps_no_partial_sibling_text(
    native: Native | None,
    shared_gem_audit: _AuditCase,
    keys: list[str],
    error: str,
    *,
    retain: bool,
) -> None:
    _, _, rendered_variants, context = shared_gem_audit
    rendered_variants[:] = keys

    def reject_export(*_args: object) -> None:
        pytest.fail("A failed base must not enter the export cache")

    rejected = projection.project_gems(context, on_export=reject_export, retain_text=retain)
    assert rejected.counts == {"error": 1}
    assert error in str(rejected.records[0]["findings"][0]["message"])
    assert rejected.text == {}
    if native is not None:
        from tests._native import _transport
        from tests.unit.wiki._builders import _copy

        assert native(
            "audit.project", _copy(shared_gem_audit[0].rr, {}), keys, retain, None
        ) == _transport([rejected.records, rejected.counts, [], []])


@pytest.mark.shared_native("gem.check_progression")
@pytest.mark.usefixtures("check_native_calls")
def test_audit_catches_level_floor_and_a_mismatch_not_a_format_difference() -> None:
    fields = {
        "gem_min_level": "1",
        "gem_levels": "level; level_requirement; cost_amounts\n1; 0; 11\n2; 3; 29",
        "gem_static": "field; value\ncost_types; Mana\nspirit_reservation_flat; 100",
    }
    findings = check_progression(
        fields,
        primary={1: row(BaseMultiplier=0), 2: row(BaseMultiplier=0)},
        timing={
            1: row(AttackSpeedMultiplier=0, Reservation=100, CostAmounts=[11]),
            2: row(AttackSpeedMultiplier=0, Reservation=100, CostAmounts=[13]),
        },
        experience={1: row(Level=0), 2: row(Level=3)},
        cost_types=["Mana"],
        attributes={},
        tier=2,
        support=False,
    )
    assert findings == [
        {"severity": "error", "check": "wrong_display_start", "expected": 2, "actual": "1"},
        {
            "severity": "error",
            "check": "wrong_progression_value",
            "field": "cost_amounts",
            "rows": [{"level": 2, "expected": [13], "actual": "29"}],
        },
    ]


@pytest.mark.shared_native("gem.check_progression")
@pytest.mark.usefixtures("check_native_calls")
def test_audit_reports_sparse_source_without_fabricating_levels() -> None:
    assert check_progression(
        {},
        primary={8: row(BaseMultiplier=0)},
        timing={8: row(Reservation=0)},
        experience={},
        cost_types=[],
        attributes={},
        tier=8,
        support=False,
    ) == [
        {"severity": "review", "check": "unprojected_primary_levels", "levels": [8]},
        {"severity": "review", "check": "engraving_tier_outside_projection", "tier": 8},
    ]


@pytest.mark.shared_native("gem.missing_fields")
@pytest.mark.usefixtures("check_native_calls")
def test_audit_round_trips_aligned_rows_and_retains_zero() -> None:
    record = {
        "name": "Gem",
        "gem_levels": "\nlevel; cost_amounts\n1; 0\n2; ",
        "skill_section1_text": "[[Attack|Attacks]]\nwith a Weapon",
        "gem_description": "Prototype [Attack|Attacks]",
    }
    fields = article_fields(format_item_infobox(record))
    assert missing_fields(record, fields) == []
    fields["skill_section1_text"] = "  [[Attack{{!}}Attacks]]\r\n    with a Weapon  "
    assert missing_fields(record, fields) == []
    assert projection_fields(fields) == projection_fields(record)
    fields["gem_levels"] = fields["gem_levels"].replace("0", "")
    assert missing_fields(record, fields) == ["gem_levels"]
    assert "gem_levels[1].cost_amounts" not in projection_fields(fields)


@pytest.mark.shared_native("gem.check_stats")
@pytest.mark.usefixtures("check_native_calls")
def test_audit_checks_mixed_static_level_and_standard_quality_in_both_directions() -> None:
    owner = row(
        ImplicitStats=[row(Id="flag")], ConstantStats=[row(Id="bonus")], ConstantStatsValues=[-2]
    )
    primary = {
        1: row(
            FloatStats=[row(Id="bonus"), row(Id="unused")],
            BaseResolvedValues=[5, 0],
            AdditionalStats=[],
            AdditionalStatsValues=[],
        )
    }
    quality = [
        row(
            Stats=[row(Id="chance")],
            StatsValuesPermille=[-250],
            AltStats=[row(Id="alt")],
            AltStatValuesPermille=[500],
        )
    ]
    fields = {
        "gem_stats": "level; slot; stat; value\n0; 1; flag; 1\n1; 1; bonus; 3",
        "gem_quality_stats": "type; slot; stat; value\n1; 1; chance; -250",
    }
    assert check_stats(fields, owner, primary, quality) == []
    fields["gem_stats"] = "level; slot; stat; value\n0; 1; flag; 0\n1; 1; bogus; 0"
    fields["gem_quality_stats"] += "\n1; 2; alt; 500"
    findings = check_stats(fields, owner, primary, quality)
    assert {(f["stat"], f["expected"], f["actual"]) for f in findings} == {
        ("flag", 1, "0"),
        ("bonus", 3, None),
        ("bogus", None, "0"),
        ("alt", None, "500"),
    }
    assert all(f["severity"] == "error" for f in findings)
    assert {f["stat"] for f in check_stats({}, owner, primary, quality)} == {
        "chance",
        "flag",
        "bonus",
    }


@pytest.mark.parametrize(
    ("count", "visible"), [(1, 1), (3, 1), (10, 1), (19, 1), (20, 20), (40, 20)]
)
@pytest.mark.shared_native("gem.check_progression", "gem.check_stats")
@pytest.mark.usefixtures("check_native_calls")
def test_support_audit_checks_only_the_playable_rows(count: int, visible: int) -> None:
    owner = row(ImplicitStats=[], ConstantStats=[], ConstantStatsValues=[])
    primary = {
        level: row(FloatStats=[row(Id="power")], BaseResolvedValues=[level], BaseMultiplier=0)
        for level in range(1, count + 1)
    }
    timing = dict.fromkeys(primary, row(CostMultiplier=100, CostAmounts=[]))
    fields = {
        "gem_static": "field; value\ncost_multiplier; 100",
        "gem_levels": "level" + "".join(f"\n{level}" for level in range(1, visible + 1)),
        "gem_stats": "level; slot; stat; value"
        + "".join(f"\n{level}; 1; power; {level}" for level in range(1, visible + 1)),
    }

    def check() -> list[dict[str, object]]:
        return check_progression(
            fields,
            primary=primary,
            timing=timing,
            experience={},
            cost_types=[],
            attributes={},
            tier=0,
            support=True,
        )

    assert check() == []
    assert check_stats(fields, owner, primary, [], support=True) == []
    fields["gem_levels"] += f"\n{visible + 1}"
    assert check()[0]["check"] == "wrong_level_keys"
    fields["gem_stats"] += f"\n{visible + 1}; 1; power; {visible + 1}"
    assert (
        check_stats(fields, owner, primary, [], support=True)[0]["check"]
        == "stats_outside_projection"
    )
    fields["gem_stats"] = fields["gem_stats"].rsplit("\n", 2)[0]
    assert check_stats(fields, owner, primary, [], support=True) == [
        {
            "severity": "error",
            "check": "wrong_stat_value",
            "table": "gem_stats",
            "group": visible,
            "stat": "power",
            "expected": visible,
            "actual": None,
        }
    ]


@pytest.mark.shared_native("gem.check_progression")
@pytest.mark.usefixtures("check_native_calls")
def test_support_cap_does_not_conceal_a_gap_in_the_source() -> None:
    assert check_progression(
        {"gem_levels": "level\n1", "gem_static": "field; value\ncost_multiplier; 100"},
        primary=dict.fromkeys((1, 2, 4), row(BaseMultiplier=0)),
        timing={1: row(CostMultiplier=100, CostAmounts=[])},
        experience={},
        cost_types=[],
        attributes={},
        tier=0,
        support=True,
    ) == [{"severity": "review", "check": "unprojected_primary_levels", "levels": [4]}]


@pytest.mark.shared_native("gem.check_progression")
@pytest.mark.usefixtures("check_native_calls")
def test_audit_checks_support_multiplier_and_timing_units() -> None:
    args = {
        "reservation_multiplier": "110",
        "gem_levels": "level\n1",
        "gem_static": "field; value\ncost_multiplier; 130\ncooldown; 0.2\nstored_uses; 8\ncritical_strike_chance; 5.5",
    }
    timing = row(
        CostMultiplier=130,
        ReservationMultiplier=110,
        Cooldown=200,
        StoredUses=8,
        AttackSpeedMultiplier=0,
        Reservation=0,
        CostAmounts=[],
    )

    def check() -> list[dict[str, object]]:
        return check_progression(
            args,
            primary={1: row(BaseMultiplier=0, SpellCritChance=550, AttackCritChance=0)},
            timing={1: timing},
            experience={},
            cost_types=[],
            attributes={},
            tier=3,
            support=True,
        )

    assert check() == []
    args["reservation_multiplier"] = "120"
    assert check() == [
        {
            "severity": "error",
            "check": "wrong_reservation_multiplier",
            "expected": 110,
            "actual": "120",
        }
    ]
    args["reservation_multiplier"] = "110"
    args["gem_static"] = "field; value\ncooldown; 200\ncritical_strike_chance; 550"
    assert {item["field"] for item in check()} == {
        "cooldown",
        "cost_multiplier",
        "critical_strike_chance",
        "stored_uses",
    }


@pytest.mark.shared_native("gem.check_stats")
@pytest.mark.usefixtures("check_native_calls")
def test_implicit_flag_is_presence_only_even_if_repeated_in_the_source() -> None:
    owner = row(
        ImplicitStats=[row(Id="never_freeze"), row(Id="never_freeze")],
        ConstantStats=[],
        ConstantStatsValues=[],
    )
    level = row(FloatStats=[], BaseResolvedValues=[], AdditionalStats=[], AdditionalStatsValues=[])
    fields = {"gem_stats": "level; slot; stat; value\n0; 1; never_freeze; 1"}
    assert check_stats(fields, owner, {1: level}, []) == [
        {"severity": "review", "check": "repeated_implicit_flags", "stats": ["never_freeze"]}
    ]


@pytest.mark.shared_native
def test_audit_can_pipe_json_and_still_signal_errors(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import json
    from collections import Counter

    from pypoe.cli.frontend import main_cli

    def fake_pin(*_args: object) -> str:
        return "a" * 64

    build = projection.GemBuild([], {}, Counter(error=1), 0)

    def fake_project(*_args: object, **options: object) -> projection.GemBuild:
        assert options["retain_text"] is False
        return build

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(gem_audit, "pinned_index_sha256", fake_pin)
    monkeypatch.setattr(gem_audit, "project_gems", fake_project)
    assert (
        main_cli(
            ["gem", "check", "--data-dir", ".", "--patch", "1.0.0.1", "--format", "json", "-o", "-"]
        )
        == 1
    )
    out, err = capsys.readouterr()
    assert json.loads(out)["counts"] == {"error": 1}
    assert "Checking PoE 2 gems" in err
    assert not (tmp_path / "-").exists()
    if native is not None:
        assert native("audit.report", "1.0.0.1", [], {"error": 1}, "-") == [
            1,
            json.loads(out),
            err,
            False,
        ]


@pytest.mark.shared_native
def test_internal_status_uses_client_identity_and_primary_text_only(native: Native | None) -> None:
    def variant(effect: str = "Normal", description: str = "", support_text: str = "") -> DatRecord:
        active = row(Description=description) if description else None
        return row(
            GrantedEffect=row(Id=effect, ActiveSkill=active),
            SupportText=support_text,
            AdditionalGrantedEffects=[row(ActiveSkill=row(Description="[DNT-UNUSED]"))],
        )

    assert checks.internal_reason(variant("DoLiterallyNothingPlayer")) == "Placeholder effect"
    assert checks.internal_reason(variant("UnusablePlayer")) == "Removed skill"
    assert checks.internal_reason(variant("PlaytestSpell")) == "Playtest skill"
    assert checks.internal_reason(variant(description="[DNT-UNUSED] Internal"))
    assert checks.internal_reason(variant(support_text="[DNT] Description"))
    assert checks.internal_reason(variant(description="Trigger a spell")) is None
    if native is not None:
        for item in [
            variant("DoLiterallyNothingPlayer"),
            variant("UnusablePlayer"),
            variant("PlaytestSpell"),
            variant(description="[DNT-UNUSED] Internal"),
            variant(support_text="[DNT] Description"),
            variant(description="Trigger a spell"),
        ]:
            assert native("audit.internal", item) == checks.internal_reason(item)


@pytest.mark.parametrize("tier", [0, 2, 14, 16])
@pytest.mark.shared_native("gem.check_progression")
@pytest.mark.usefixtures("check_native_calls")
def test_fixed_projection_keeps_real_requirement_keys_and_checks_their_values(tier: int) -> None:
    fields = {
        "gem_fixed_level": "14",
        "gem_levels": "level; level_requirement\n14; 58",
        "gem_static": "field; value\nspirit_reservation_flat; 100",
    }

    primary = {14: row(BaseMultiplier=0)}

    def check() -> list[dict[str, object]]:
        return check_progression(
            fields,
            primary=primary,
            timing={14: row(AttackSpeedMultiplier=0, Reservation=100, CostAmounts=[])},
            experience={14: row(Level=58)},
            cost_types=[],
            attributes={},
            tier=tier,
            support=False,
            fixed_level=14,
        )

    assert check() == []
    fields["gem_levels"] = "level; level_requirement\n14; 57"
    assert check()[0]["field"] == "level_requirement"
    fields["gem_fixed_level"] = "1"
    assert check()[0]["check"] == "wrong_fixed_level"
    primary.clear()
    fields["gem_fixed_level"] = "14"
    assert check()[0] == {"severity": "error", "check": "missing_fixed_level", "level": 14}


@pytest.mark.shared_native
def test_single_level_item_can_use_an_empty_static_row_but_never_borrow_scaling_stats(
    native: Native | None,
) -> None:
    from pypoe.wiki.poe2.skill_stats import single_gem_level

    static = row(
        FloatStats=[],
        AdditionalStats=[],
        AdditionalFlags=[],
        BaseMultiplier=0,
        SpellCritChance=0,
        AttackCritChance=0,
    )
    xp, effect = row(Level=26), row(Reservation=60)
    owner = row(Id="FixedLevel8")
    level = single_gem_level(owner, {8: xp}, {8: effect}, {1: static})
    assert level
    assert (level.number, level.effect, level.stats) == (8, effect, static)
    assert single_gem_level(owner, {8: xp}, {1: effect}, {1: static}) is None
    assert single_gem_level(row(Id="Normal"), {8: xp}, {8: effect}, {8: static}) is None
    if native is not None:
        assert native("skills.fixed", owner, {8: xp}, {8: effect}, {1: static}) == [
            8,
            effect,
            static,
        ]
        assert native("skills.fixed", owner, {8: xp}, {1: effect}, {1: static}) is None
        assert native("skills.fixed", row(Id="Normal"), {8: xp}, {8: effect}, {8: static}) is None
    static = row(FloatStats=[row(Id="scaling")])
    if native is not None:
        assert native("skills.fixed", owner, {8: xp}, {8: effect}, {1: static}) is None
        assert native(
            "skills.fixed",
            row(Id="GemProgressionSingleLevel"),
            {1: xp},
            {1: effect, 2: effect},
            {1: static, 2: static},
        ) == [1, effect, static]
    assert single_gem_level(owner, {8: xp}, {8: effect}, {1: static}) is None
    level = single_gem_level(
        row(Id="GemProgressionSingleLevel"), {1: xp}, {1: effect, 2: effect}, {1: static, 2: static}
    )
    assert level
    assert level.number == 1


@pytest.mark.shared_native("audit.checks.check_description")
@pytest.mark.usefixtures("check_native_calls")
def test_stat_only_gem_needs_text_and_cannot_lose_supplied_prose() -> None:
    fields = {"skill_section1_text": "Supported Skills have 10% chance to Freeze"}
    assert checks.check_description(fields, "") == []
    assert checks.check_description({"skill_section1_name": "Support"}, "") == [
        {"severity": "review", "check": "no_description"}
    ]
    (error,) = checks.check_description(fields, "Supports any Skill.")
    assert error["severity"] == "error"
    assert error["check"] == "wrong_description"
    fields["gem_description"] = "One<br>Two"
    assert checks.check_description(fields, "One\r\nTwo") == []
