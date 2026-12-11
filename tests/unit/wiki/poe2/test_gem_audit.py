from typing import cast

from PyPoE.cli.gem_audit import _missing_fields, check_progression
from PyPoE.game.formats.dat import DatRecord
from PyPoE.wiki.poe2.gem_infobox import format_gem_infobox
from PyPoE.wiki.poe2.gem_review import article_fields


def row(**fields: object) -> DatRecord:
    return cast(DatRecord, fields)


def test_audit_catches_level_floor_and_a_mismatch_not_a_format_difference():
    fields = {
        "gem_min_level": "1",
        "gem_levels": "level; level_requirement; cost_amounts\n1; 0; 11\n2; 3; 29",
        "static_cost_types": "Mana",
        "static_spirit_reservation_flat": "100",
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


def test_audit_reports_sparse_source_without_fabricating_levels():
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


def test_audit_round_trips_aligned_rows_and_retains_zero():
    record = {
        "name": "Gem",
        "gem_levels": "\nlevel; cost_amounts\n1; 0\n2; ",
        "skill_section1_text": "[[Attack|Attacks]]\nwith a Weapon",
        "gem_description": "Prototype [Attack|Attacks]",
    }
    fields = article_fields(format_gem_infobox(record))
    assert _missing_fields(record, fields) == []
    fields["gem_levels"] = fields["gem_levels"].replace("0", "")
    assert _missing_fields(record, fields) == ["gem_levels"]
